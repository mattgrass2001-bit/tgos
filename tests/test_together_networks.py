"""The PC in another network: a second Wi-Fi with the same name, a sign-in page in the verifier's place, and a network that is away when an attestation is asked for (cases 15 and 22 of evidence/together/README.md).

- The Wi-Fi: NetworkManager's real script (`90-tgos-open-wifi`, D-262, KI-310) with stand-ins for `nmcli` and `busctl` that keep a state, as NetworkManager and firewalld keep theirs (E-389): saved networks, what each
  network card is connected to, and the firewall's zones. tests/test_open_wifi.py shows what the script decides for one network; here the PC goes from one to the other, and what is asserted is what another computer
  reaches through each card.
- The sign-in page and the late request: the real agent and verifier as processes, a software TPM (tests/softpc.py), and what arrived is read at the network, not from the agent's words. INV-19: the TPM's certificate
  and the firmware's log cross the network only over TLS, to the verifier.
"""
from __future__ import annotations

import datetime as dt
import http.server
import json
import re
import shutil
import signal
import ssl
import subprocess
import threading
import time
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

import softpc
from test_edge_attestation import VIRTUAL, Network, maker, net, pc, pcs, state, verifier  # noqa: F401  (fixtures)

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "image/files/usr/lib/NetworkManager/dispatcher.d/pre-up.d/90-tgos-open-wifi"
needs_the_tpm_tools = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"not installed: {', '.join(softpc.missing_programs())}")

# --- case 15: two Wi-Fi networks with one name, "Home": one at home with a password, and one that anybody can join ---------------------------------------------------------

MODEL = r'''
import json, os, sys


class PC:
    """NetworkManager's and firewalld's state in one file, so that the test and the two stand-ins see the same PC."""

    def __init__(self, path):
        self.path = path
        with open(path) as f:
            self.s = json.load(f)

    def save(self):
        with open(self.path, "w") as f:
            json.dump(self.s, f, indent=1)

    def network(self, uuid):
        """The saved network as NetworkManager has it: its file, and over that what was changed in memory alone."""
        return self.s["saved"][uuid] | self.s["in memory"].get(uuid, {})

    # --- the firewall ---
    def give_out(self, card):
        """NetworkManager tells the firewall the zone of the card's connection; one without a zone gets the usual one."""
        if self.s["firewall runs"]:
            self.s["zones"][card] = self.s["cards"][card]["zone"] or self.s["usual zone"]

    def firewall_loads_again(self):
        """firewalld asks for each card's zone in the saved network, not in the connection as it is now, and lets the traffic in. Only then NetworkManager gives the zones out (firewalld 2.5.2, `reload` in fw.py; E-742)."""
        self.s["zones"] = {card: self.network(now["uuid"])["connection.zone"] or self.s["usual zone"] for card, now in self.s["cards"].items()}
        self.s["zones while loading"].append(dict(self.s["zones"]))
        for card in self.s["cards"]:
            self.give_out(card)

    def firewall_ends(self):
        self.s["firewall runs"], self.s["zones"] = False, {}

    def firewall_starts(self):
        self.s["firewall runs"] = True
        self.firewall_loads_again()

    # --- the networks ---
    def leaves(self, card):
        self.s["cards"].pop(card, None)
        self.s["zones"].pop(card, None)

    def joins(self, card, uuid):
        """Up to the address; the script for "pre-up" comes after it."""
        self.leaves(card)
        self.s["cards"][card] = {"uuid": uuid, "zone": self.network(uuid)["connection.zone"]}
        self.give_out(card)

    def starts_again(self):
        """The whole PC: what was only in memory is gone."""
        self.s |= {"cards": {}, "zones": {}, "in memory": {}}

    def meanwhile(self, moment):
        """What the test wants to happen just before this question is answered. Once."""
        for name, *words in self.s["meanwhile"].pop(moment, []):
            getattr(self, name)(*words)


def fails(text, code=1):
    print(text, file=sys.stderr)
    sys.exit(code)


def nmcli(pc, *words):
    if words[0] == "-g" and words[2:5] == ("connection", "show", "uuid"):
        pc.meanwhile("nmcli " + words[1])
        if words[5] not in pc.s["saved"]:
            fails(f"Error: {words[5]} - no such connection profile.", 10)
        print(pc.network(words[5])[words[1]])
    elif words[0] == "-g" and words[2:5] == ("connection", "show", "id"):                                # a name is not one network: the real one prints all that have it
        print("\n".join(pc.network(uuid)[words[1]] for uuid, one in pc.s["saved"].items() if one["connection.id"] == words[5]))
    elif words[:2] == ("connection", "modify") and words[-2] == "connection.zone" and words[2:-3] in (("uuid",), ("--temporary", "uuid")):
        pc.meanwhile("nmcli connection modify")
        if "--temporary" in words:
            pc.s["in memory"][words[-3]] = {"connection.zone": words[-1]}
        else:
            pc.s["saved"][words[-3]]["connection.zone"] = words[-1]
            pc.s["in memory"].pop(words[-3], None)
        for card, now in pc.s["cards"].items():                         # a zone counts at once, also for a connection that is there (nm_device_reapply_settings_immediately)
            if now["uuid"] == words[-3]:
                now["zone"] = words[-1]
                pc.give_out(card)
    elif words[:4] == ("-g", "GENERAL.CON-UUID", "device", "show"):
        print(pc.s["cards"].get(words[4], {}).get("uuid", ""))
    else:
        fails(f"nmcli: {words}", 2)


def busctl(pc, *words):
    if words[:6] != ("--system", "--auto-start=no", "--timeout=10", "call", "org.fedoraproject.FirewallD1", "/org/fedoraproject/FirewallD1"):
        fails(f"busctl: {words}", 2)
    pc.meanwhile(words[7])
    if not pc.s["firewall runs"]:
        fails("Call failed: The name is not activatable")
    if words[6:] == ("org.fedoraproject.FirewallD1", "getDefaultZone"):
        print(f's "{pc.s["usual zone"]}"')
    elif words[6:9] == ("org.fedoraproject.FirewallD1.zone", "changeZoneOfInterface", "ss") and len(words) == 11:
        pc.s["zones"][words[10]] = words[9]
        print(f's "{words[9]}"')
    else:
        fails(f"busctl: {words}", 2)
'''
exec(MODEL)                                                             # PC, for the test's own side

HOME, OPEN, CABLE = "uuid-of-home", "uuid-of-the-open-one", "uuid-of-the-cable"
GAME, PHONE, STEAM, SHARE, LOGIN = 25565, 1716, 27040, 445, 22            # a game that the PC hosts, KDE Connect, Steam's downloads from another PC of the house, a shared folder, sshd
# What the zones of Fedora's firewalld let in: `FedoraWorkstation` everything from port 1025 up and sshd, `public` sshd (and names of devices, DHCPv6). Shared folders were added at home, to the zone
# in use there. `home` stands for a zone that somebody has set up.
LETS_IN = {"FedoraWorkstation": lambda port: port >= 1025 or port in (LOGIN, SHARE), "public": lambda port: port == LOGIN, "home": lambda port: port in (LOGIN, SHARE, PHONE)}
AT_HOME, IN_PUBLIC = [GAME, PHONE, STEAM, SHARE, LOGIN], [LOGIN]


def wifi(key: str, zone: str = "") -> dict:
    return {"connection.id": "Home", "connection.type": "802-11-wireless", "connection.zone": zone, "802-11-wireless.ssid": "Home", "802-11-wireless.mode": "infrastructure", "802-11-wireless-security.key-mgmt": key}


class Laptop:
    def __init__(self, folder: Path, key="", home_zone="", runs=True):
        self.folder = folder
        saved = {HOME: wifi("wpa-psk", home_zone), OPEN: wifi(key),
                 CABLE: {"connection.id": "Wired connection 1", "connection.type": "802-3-ethernet", "connection.zone": "", "802-11-wireless.mode": "", "802-11-wireless-security.key-mgmt": ""}}
        (folder / "pc.json").write_text(json.dumps({"saved": saved, "in memory": {}, "cards": {}, "zones": {}, "zones while loading": [], "usual zone": "FedoraWorkstation", "firewall runs": runs, "meanwhile": {}}))
        for name in ("nmcli", "busctl"):
            (folder / name).write_text(f"#!/usr/bin/python3 -IS\n{MODEL}\npc = PC({str(folder / 'pc.json')!r})\ntry:\n    {name}(pc, *sys.argv[1:])\nfinally:\n    pc.save()\n")
            (folder / name).chmod(0o755)
        self.saved_before = saved
        self.said = []

    def now(self) -> dict:
        return PC(self.folder / "pc.json").s

    def do(self, *what) -> None:
        pc = PC(self.folder / "pc.json")
        getattr(pc, what[0])(*what[1:])
        pc.save()

    def meanwhile(self, moment: str, *what) -> None:
        pc = PC(self.folder / "pc.json")
        pc.s["meanwhile"][moment] = [list(w) for w in what]
        pc.save()

    def script(self, card: str, uuid: str) -> subprocess.CompletedProcess:
        """As NetworkManager's dispatcher runs it, and waits for it."""
        env = {"PATH": f"{self.folder}:/usr/bin:/bin", "CONNECTION_UUID": uuid, "CONNECTION_ID": self.now()["saved"][uuid]["connection.id"], "DEVICE_IFACE": card}
        self.said.append(subprocess.run([SCRIPT, card, "pre-up"], env=env, capture_output=True, text=True, timeout=60))
        return self.said[-1]

    def connect(self, card: str, uuid: str) -> list[int]:
        """The card joins the network, the script runs, and NetworkManager calls the network ready: what another computer there reaches at that moment."""
        self.do("joins", card, uuid)
        self.script(card, uuid)
        assert not self.now()["meanwhile"], "what should have happened in between did not"
        return self.reached(card)

    def reached(self, card: str) -> list[int]:
        now = self.now()
        zone = now["zones"].get(card, now["usual zone"])
        return [port for port in AT_HOME if not now["firewall runs"] or LETS_IN[zone](port)]


@pytest.mark.parametrize("sleeps, key", [(True, ""), (False, "owe")], ids=["over a sleep", "awake, encrypted without a password"])
def test_what_is_shared_at_home_stays_at_home(tmp_path, sleeps, key):
    """Home, the open network with the same name and home again, twice. At the open one another computer reaches nothing but sshd from the first moment, at home everything as before. The cable and the saved networks
    are not touched by either."""
    pc = Laptop(tmp_path, key)
    assert pc.connect("enp3s0", CABLE) == AT_HOME
    for uuid, wanted in ((HOME, AT_HOME), (OPEN, IN_PUBLIC), (HOME, AT_HOME), (OPEN, IN_PUBLIC), (HOME, AT_HOME)):
        if sleeps:
            pc.do("leaves", "wlan0")                                    # NetworkManager lets go of a Wi-Fi before the PC sleeps
        assert pc.connect("wlan0", uuid) == wanted, uuid
        assert pc.reached("enp3s0") == AT_HOME
    assert all(done.returncode == 0 and not done.stderr for done in pc.said)
    assert ["no password" in done.stdout for done in pc.said] == [False, False, True, False, False, False]      # it says so in the journal for the open one alone, once: the next time NetworkManager knows the zone
    assert pc.now()["saved"] == pc.saved_before


def test_a_zone_chosen_for_the_network_at_home_is_not_the_open_ones(tmp_path):
    """The network at home was given a zone of its own. The name is all that the open network shares with it."""
    pc = Laptop(tmp_path, home_zone="home")
    at_home = [PHONE, SHARE, LOGIN]
    for uuid, wanted in ((HOME, at_home), (OPEN, IN_PUBLIC), (HOME, at_home)):
        assert pc.connect("wlan0", uuid) == wanted
    assert pc.now()["saved"] == pc.saved_before


def test_the_next_time_the_open_one_is_public_before_the_script_runs_and_after_a_restart_of_the_pc_nothing_is_left_of_it(tmp_path):
    """A PC that wakes up joins the open network by itself. The usual zone would hold until it has an address and the script has run (E-742)."""
    pc = Laptop(tmp_path)
    pc.do("joins", "wlan0", OPEN)
    assert pc.reached("wlan0") == AT_HOME                               # the first time that moment stays: nobody has asked the script yet
    pc.script("wlan0", OPEN)
    for uuid, wanted in ((OPEN, IN_PUBLIC), (HOME, AT_HOME), (OPEN, IN_PUBLIC)):
        pc.do("leaves", "wlan0")
        pc.do("joins", "wlan0", uuid)
        assert pc.reached("wlan0") == wanted, uuid
        pc.script("wlan0", uuid)
        assert pc.reached("wlan0") == wanted, uuid
    pc.do("starts_again")
    assert pc.now()["saved"] == pc.saved_before
    pc.do("joins", "wlan0", OPEN)
    assert pc.reached("wlan0") == AT_HOME and pc.connect("wlan0", OPEN) == IN_PUBLIC


def test_the_zone_that_somebody_chooses_for_the_open_one_counts_at_once_and_from_then_on(tmp_path):
    """System Settings, Wi-Fi, "Firewall zone", while the PC is in that network: the way in docs/when-something-goes-wrong.md."""
    pc = Laptop(tmp_path)
    assert pc.connect("wlan0", OPEN) == IN_PUBLIC
    subprocess.run([tmp_path / "nmcli", "connection", "modify", "uuid", OPEN, "connection.zone", "FedoraWorkstation"], check=True, timeout=60)
    assert pc.reached("wlan0") == AT_HOME
    pc.do("firewall_loads_again")
    assert pc.reached("wlan0") == AT_HOME and pc.connect("wlan0", OPEN) == AT_HOME
    pc.do("starts_again")
    assert pc.connect("wlan0", OPEN) == AT_HOME


@pytest.mark.parametrize("moment", ["getDefaultZone", "nmcli connection modify", "afterwards"], ids=["before", "between", "after"])
def test_a_firewall_that_loads_its_settings_again_at_any_moment_keeps_the_open_one_public(tmp_path, moment):
    """`firewall-cmd --reload` before, between and after the script's two changes (at the firewall, and at NetworkManager): NetworkManager gives the zones out again each time.
    A restart of firewalld after the network is ready does the same. Once the network is ready there is no moment in between either in which the usual zone holds (E-742)."""
    pc = Laptop(tmp_path)
    if moment != "afterwards":
        pc.meanwhile(moment, ["firewall_loads_again"])
    assert pc.connect("wlan0", OPEN) == IN_PUBLIC
    pc.do("firewall_loads_again")
    assert pc.reached("wlan0") == IN_PUBLIC and pc.now()["zones while loading"][-1] == {"wlan0": "public"}
    pc.do("firewall_ends")
    pc.do("firewall_starts")
    assert pc.reached("wlan0") == IN_PUBLIC and pc.now()["zones"] == {"wlan0": "public"}
    assert pc.connect("wlan0", HOME) == AT_HOME


# --- a hotel's sign-in page answers for every address: over https with a certificate of its own, over http with its page -----------------------------------------------------------

PAGE = b"<!DOCTYPE html><html><title>Welcome</title><form action=/login>Room number</form></html>"


def certificate(folder, name, host, signer=None):
    """A certificate for `host` and its key in one file; by itself, or by the `signer` that this returned before."""
    key, now = ec.generate_private_key(ec.SECP256R1()), dt.datetime.now(dt.timezone.utc)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    made = (x509.CertificateBuilder().subject_name(subject).issuer_name(signer[1].subject if signer else subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=2)).add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), False)
            .add_extension(x509.BasicConstraints(not signer, None), True)
            .add_extension(x509.KeyUsage(True, False, False, False, False, not signer, False, False, False), True).add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key((signer[2] if signer else key).public_key()), False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False).sign(signer[2] if signer else key, hashes.SHA256()))
    path = folder / f"{name}.pem"
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()) + made.public_bytes(serialization.Encoding.PEM))
    return path, made, key


class Place:
    """What answers at the verifier's address where the PC is now. `portal`: None at home, else the certificate that the sign-in page shows. `html(path)`: at which requests the page stands in
    the way although the certificate is right, as with a verifier over plain http. What the page was sent is in `got`."""

    def __init__(self, target, own):
        place, self.target, self.own, self.portal, self.html, self.got = self, target, own, None, lambda path: False, []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if place.portal or place.html(self.path):
                    place.got.append((self.path, body))
                    code, answer = 200, PAGE
                else:
                    code, answer = Network.send(place, self.path, body)
                self.send_response(code)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, *a):
                pass

        class Server(http.server.ThreadingHTTPServer):
            def get_request(self):
                sock, where = super().get_request()
                shows = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                shows.load_cert_chain(place.portal or place.own)
                return shows.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), where

            def handle_error(self, *a):                   # the PC hung up, as it should
                pass

        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"https://localhost:{self.server.server_port}"


@pytest.fixture
def place(tmp_path, verifier, monkeypatch):  # noqa: F811
    root = certificate(tmp_path, "the-tests-ca", "ca.invalid")
    p = Place(verifier.url, certificate(tmp_path, "the-verifier", "localhost", root)[0])
    monkeypatch.setenv("SSL_CERT_FILE", str(root[0]))
    monkeypatch.setenv("no_proxy", "localhost")
    monkeypatch.setenv("NO_PROXY", "localhost")
    p.root = root
    yield p
    p.server.shutdown()
    p.server.server_close()


@needs_the_tpm_tools
def test_a_sign_in_page_over_https_gets_nothing(tmp_path, pc, verifier, place):  # noqa: F811
    """With another name in its certificate, and with the right name but by nobody that the PC knows. The result from before stays, and at home it works again."""
    home = pc.attest(place.url, verifier.key)
    assert state(home) == VIRTUAL, home.stderr                                # the control: the same call, the same address, the right certificate
    before = pc.latest()
    for page, why in ((certificate(tmp_path, "hotel", "login.hotel.invalid", place.root)[0], "Hostname mismatch"), (certificate(tmp_path, "stranger", "localhost")[0], "self-signed certificate")):
        place.portal = page
        done = pc.attest(place.url, verifier.key)
        assert place.got == []
        assert done.returncode == 2 and "certificate verify failed" in done.stderr and why in done.stderr and pc.latest() == before, done.stderr
    place.portal = None
    assert state(pc.attest(place.url, verifier.key)) == VIRTUAL and pc.latest() != before


@needs_the_tpm_tools
@pytest.mark.parametrize("path", ["/v1/sessions", "/evidence"], ids=["before the session", "in the middle of it"])
def test_the_page_in_place_of_an_answer_is_no_answer(pc, verifier, place, path):  # noqa: F811
    """The same where the page can answer in the verifier's name (plain http that was allowed; here behind the right certificate): it is named, nothing is saved, and the next try works."""
    assert state(pc.attest(place.url, verifier.key)) == VIRTUAL
    before = pc.latest()
    place.html = lambda asked: asked.endswith(path)
    done = pc.attest(place.url, verifier.key)
    assert done.returncode == 2 and "verifier answer is not usable JSON" in done.stderr and "Traceback" not in done.stderr and pc.latest() == before
    assert [p.endswith(path) for p, _ in place.got] == [True] and json.loads(place.got[0][1])           # it was asked once, and nothing after it
    place.html = lambda asked: False
    assert state(pc.attest(place.url, verifier.key)) == VIRTUAL and pc.latest() != before


# --- case 22: asked for without a network, or withdrawn while it ran ------------------------------------------------------------------------------------------------------------

def take_away(net) -> None:  # noqa: F811
    net.server.shutdown()
    net.server.server_close()
    net.place = softpc.hold_port(net.server.server_port)


def bring_back(net) -> None:  # noqa: F811
    net.server = http.server.ThreadingHTTPServer(("127.0.0.1", net.server.server_port), net.server.RequestHandlerClass)
    net.place.close()
    threading.Thread(target=net.server.serve_forever, daemon=True).start()


def kept(pc) -> set[str]:  # noqa: F811
    """The files on this PC's disk, and in the folder for temporary files, that the agent could send later."""
    return {str(p.relative_to(pc.base)) for top in ("disk", "temp") for p in (pc.base / top).rglob("*") if p.is_file()}


@needs_the_tpm_tools
def test_a_request_that_was_withdrawn_or_found_no_network_is_never_sent_later(pc, verifier, net, monkeypatch):  # noqa: F811
    """TGOS keeps no list of reports to send: what leaves the PC with facts about it is an attestation that somebody asked for, once, when it was asked for. A start that systemd itself keeps until the network is there is
    not shown here."""
    (pc.base / "temp").mkdir()
    monkeypatch.setenv("TMPDIR", str(pc.base / "temp"))
    other = Network(verifier.url)                                       # another place in the network, which nobody chose
    pc.config(net.url, verifier.key)
    kinds = lambda: ["evidence" if path.endswith("/evidence") else "session" for path, _ in net.seen]  # noqa: E731

    # the control: one request, one session, one piece of evidence, one result
    assert pc.helper("attest").returncode == 0 and kinds() == ["session", "evidence"]
    first, files, log = pc.latest(), kept(pc), len(verifier.audit())
    assert log and first["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == VIRTUAL

    def nothing_comes(arrived: list[str]) -> None:
        time.sleep(0.5)                                                 # with the network there again: nobody wakes up and sends it
        assert kinds() == arrived and pc.latest() == first
        assert kept(pc) - files == set(), "something is kept that could be sent later"

    # asked for without a network
    net.seen.clear()
    take_away(net)
    done = pc.helper("attest")
    assert done.returncode != 0 and "unreachable" in done.stdout + done.stderr
    bring_back(net)
    nothing_comes([])
    assert len(verifier.audit()) == log                                 # the verifier has not heard of it

    # withdrawn (`systemctl stop`) while it waits: for the answer to its first question, and with the answer on its way, before the evidence
    for hold, arrived in (("before", ["session"]), ("after", ["session"])):
        net.seen.clear()
        here, go_on = threading.Event(), threading.Event()

        def wait(_path, _body, here=here, go_on=go_on):
            here.set()
            go_on.wait(60)
            return "cut"
        setattr(net, hold, wait)
        asked = subprocess.Popen(pc.command("helper", "attest"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            assert here.wait(60), "the agent did not ask"
        finally:
            asked.send_signal(signal.SIGTERM)
            asked.communicate(timeout=30)
        assert asked.returncode == -signal.SIGTERM
        go_on.set()
        setattr(net, hold, lambda p, b: None)
        for left in (pc.base / "temp").iterdir():                       # PrivateTmp=yes: systemd removes the unit's folder with the unit
            assert left.name.startswith("tgos-attest-") and left.stat().st_mode & 0o077 == 0
            shutil.rmtree(left)
        nothing_comes(arrived)
        assert not any("/evidence" in path for path, _ in net.seen)

    # a second request, wanted: it reaches the chosen verifier, once
    net.seen.clear()
    before = len(verifier.audit())
    assert pc.helper("attest").returncode == 0 and kinds() == ["session", "evidence"]
    assert pc.latest()["result"]["session_id"] == net.seen[1][0].split("/")[3] != first["result"]["session_id"]
    assert len(verifier.audit()) > before
    assert kinds() == ["session", "evidence"] and other.seen == []
    take_away(other)


def test_nothing_in_the_image_asks_for_an_attestation_by_itself():
    """No timer, no path unit, no other unit and no repetition: only the button of the dashboard and the command."""
    units = {p: "\n".join(x for x in p.read_text().splitlines() if not x.lstrip().startswith("#")) for top in ("image/files", "packaging") for p in (REPO / top).rglob("*")
             if p.is_file() and p.suffix in (".service", ".timer", ".path", ".socket", ".target", ".preset", ".conf", ".rules", ".desktop")}
    unit = next(text for p, text in units.items() if p.name == "tgos-attest.service")
    assert "\nType=oneshot\n" in unit and "[Install]" not in unit and "Restart=" not in unit and not re.search(r"\bdaemon|--retry", unit)
    assert [p.name for p, text in units.items() if p.name != "tgos-attest.service" and re.search(r"tgos-attest|\battest\b", text)] == []
    timers = {p.name for p in units if p.suffix == ".timer"}
    assert timers == {"tgos-update-retry.timer", "tgos-verity-migrate.timer"}, "a new timer: does it send something?"
    online = re.compile(r"urlopen|build_opener|http\.client|create_connection|HTTPSConnection|(?m:^\s*(curl|wget)\s)")
    assert {str(p.relative_to(REPO)) for top in ("src", "image/files", "packaging") for p in (REPO / top).rglob("*") if p.is_file() and not p.is_symlink() and p.suffix != ".pyc"
            and online.search(p.read_text("utf-8", "replace"))} == {"src/tgos/agent/agent.py", "image/files/usr/share/ublue-os/just/60-custom.just"}      # the second only downloads, and only when asked
