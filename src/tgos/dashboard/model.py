"""View-model for the TGOS security dashboard (pure Python; never imports GTK).

Inputs (collected by sources.py, all optional so that every failure mode can still be rendered):

* the platform status produced by the policy engine: exactly what ``tgos status --json`` prints
  (tgos.status.collectors + tgos.policy.checks), run as ROOT by the status helper (tgos-status.service writes
  /run/tgos/status.json and adds a ``meta`` block) or by ``pkexec tgos status --json``;
* the last remote-attestation result (signed JSON); its Ed25519 signature is verified again here with
  tgos.verifier.service.verify_result_signature against the VERIFIER_PUBLIC_KEY pinned in attestation.conf. Only a
  result that verifies with that pinned key is used; an invalid, wrong-key or UNPINNED (unauthenticated) result is
  never shown as valid (review verifier-4/agent-7);
* data/games/games.yaml (schema tgos-games/1) for per-game platform readiness;
* /etc/tgos/attestation.conf, only to decide whether "Run attestation" can be offered and which verifier key is pinned.

Honesty rules implemented here (unit-tested in tests/test_dashboard_model.py):

* Every status comes from a policy-check result. Nothing is inferred from configuration files.
* Each row carries its *basis* (measured / runtime / tpm / measured+runtime, and in verifier results
  attester-reported / measured+attester-reported) and its *provenance* (LOCAL verification on this machine vs.
  attestation by a VERIFIER) so the UI can keep them visually apart.
* The checks that gate the EAC Linux v2 verdict come from tgos.policy.checks (D-009), never from a copy kept here.
* Virtual platforms (VIRT-1 WARN/FAIL, vTPM EK chained to a virtual CA) are labeled VIRTUAL everywhere they matter; a
  VIRT-1 UNKNOWN (the attester claims no hypervisor) is shown as that claim, never as proof of bare metal (review L1).
* A remote result is CURRENT only within its signed lifetime (expires_at; none = never current, review PROTO-2), for this
  boot and boot mode. The local status is labeled 'Root status helper' only when /run/tgos/status.json and its
  directory are root-owned and writable by nobody else (review PROTO-3).
* A game is never presented as playable or supported because platform checks pass: platform readiness and the
  publisher-authorization status are separate fields, and the only positive platform wording is
  "Platform requirements satisfied (locally verified)" (or "... (attested by verifier ...)").
"""
from __future__ import annotations

import hashlib
import math
import re
import time
from dataclasses import asdict, dataclass, field

from .. import games as _games
from ..evidence import strict_b64decode
from ..policy import checks as policy_checks
from ..status import accounts
from ..status.dbxlist import LIST_DATE as DBX_LIST_DATE, X64 as DBX_X64
from ..status.sbcerts import BY_ID as SB_CERT_IDS, DBX_KNOWN as SB_DBX_KNOWN, DBX_OPTIONAL_KNOWN as SB_DBX_OPTIONAL_KNOWN
from ..status.sbcerts import dbx_line as sb_dbx_line, store_line as sb_store_line
from . import plain
from .actions import attest_command, mode_command, refresh_command

MODEL_FORMAT = "tgos-dashboard-model/1"
GAMES_SCHEMA = "tgos-games/1"
RESULT_FORMAT = "tgos-attestation-result/1"
SNAPSHOT_FORMAT = "tgos-status-snapshot/1"
STALE_AFTER_SECONDS = 15 * 60
PAGE_OLD_AFTER_SECONDS = 60
ROOTS = ("helper", "pkexec")                   # sources of this PC's own status, measured by root
WHEN = " (when last measured)"                 # behind what an old snapshot says: never green, never written as if it were so now (KI-205)


def look_again(active: bool, busy: bool, built_at: float | None, now: float) -> bool:
    """Read the snapshot again when somebody comes back to a window that was open for a while? Ages and lifetimes are computed when the page is
    built, so an old page would call a result of this morning '20 s ago' (honest-machines review TLO-2). Not at every change of focus: building
    the page loses the scroll position. A clock that was set back counts as 'for a while'."""
    return bool(active and not busy and built_at is not None and not 0 <= now - built_at < PAGE_OLD_AFTER_SECONDS)


def next_change(m: DashboardModel) -> float | None:
    """When the page that shows `m` stops being true by itself, by this machine's clock: the attestation expires, or the snapshot becomes
    stale (KI-205). None if nothing on it does."""
    due = []
    if m.attestation.lifetime == "valid" and m.attestation.expires_at is not None:
        due.append(m.attestation.expires_at)
    if m.source.kind in ROOTS and not m.source.stale and m.source.generated_at is not None:
        due.append(m.source.generated_at + STALE_AFTER_SECONDS)
    return min(due, default=None)


def outdated(m: DashboardModel, built_at: float, now: float, files_changed: bool) -> bool:
    """Does an open window that was built at `built_at` have to be built again? When one of root's files changed (a check after sleep, an
    attestation started in a terminal), when something on it has expired, or when the clock was set back: then no age on it holds."""
    due = next_change(m)
    return files_changed or now < built_at or (due is not None and now > due)


def source_text(s: SourceView, now: float) -> str:
    """The line under the verdict that says where the values come from, and how old they are at `now`."""
    text = f"Source: {s.label}"
    if s.generated_at_text:
        text += f" - measured {s.generated_at_text}" + (f" ({fmt_age(now - s.generated_at)} ago)" if s.generated_at is not None else "")
    host = ", ".join(f"{k}: {v}" for k, v in s.host.items() if k != "boot_id")
    return text + "".join(f" - {part}" for part in (s.path, host) if part)


def lifetime_now(a: AttestationView, now: float) -> str:
    """The signed lifetime of the shown result, counted from `now` and not from the moment when the page was built."""
    from ..verifier.service import result_lifetime
    if a.lifetime not in ("valid", "expired"):
        return a.lifetime_text
    return result_lifetime({"issued_at": a.issued_at, "expires_at": a.expires_at}, now)[1]


def verdict_check_ids(present=()) -> tuple[str, ...]:
    """D-009: the checks that gate the 'EAC Linux v2 platform requirements' verdict - Epic's published list plus the
    measured command-line integrity (K-6) and, on TGOS protected boots, the runtime enforcement (PM-2) and the published
    kernel and initrd (K-10, D-106). ONE definition,
    in tgos.policy.checks; the dashboard keeps no copy. It uses tgos.policy.checks.VERDICT_CHECKS when the policy names
    the set so; otherwise it asks the policy's own verdict function which checks it counts: every id in `present` (the
    rows on screen) and EAC_V2_CHECKS is offered as FAILING, and the verdict's failing + not_evaluated lists are exactly
    the ids it counts (a missing gating check is not_evaluated: D-009's 'missing means not met')."""
    named = getattr(policy_checks, "VERDICT_CHECKS", None)
    if isinstance(named, (tuple, list)) and named:
        return tuple(str(i) for i in named)
    ids = list(dict.fromkeys([str(i) for i in present] + list(policy_checks.EAC_V2_CHECKS)))
    try:
        probe = [policy_checks.Check(id=i, title=i, status=policy_checks.FAIL, basis="measured", detail="") for i in ids]
        v = policy_checks.eac_v2_verdict(probe)
        gating = {str(i) for i in (v.get("failing") or [])} | {str(i) for i in (v.get("not_evaluated") or [])}
    except Exception:  # noqa: BLE001 - a policy API change must not take the dashboard down; Epic's list at least
        return tuple(policy_checks.EAC_V2_CHECKS)
    return tuple(i for i in ids if i in gating) + tuple(sorted(gating - set(ids)))


# Import-time value (rows on screen may add ids the probe then includes: see build_model).
VERDICT_CHECKS = verdict_check_ids()
EAC_V2_CHECKS = VERDICT_CHECKS   # former name; now the verdict's whole check list, not only Epic's published one

STATUS_LABEL = {"pass": "PASS", "fail": "FAIL", "warn": "WARNING", "unknown": "UNKNOWN", "n/a": "N/A"}
SEVERITY = {"fail": 0, "unknown": 1, "warn": 2, "pass": 3, "n/a": 4}

BASIS = {
    # raw basis -> (kind used for styling, badge label, explanation); explanations follow tgos.policy.checks
    "measured": ("measured", "MEASURED",
                 "Derived from the measurement logs of this start (the firmware's, and the one of TGOS's first stage) after "
                 "they were bound to the TPM's PCR values (local PCR read, or a TPM-signed quote during remote attestation)."),
    "tpm": ("tpm", "TPM",
            "Derived from TPM credentials: EK certificate chain, AK credential activation and the quote signature. "
            "Only remote attestation produces this basis."),
    "runtime": ("runtime", "RUNTIME",
                "Reported by the running kernel (sysfs/procfs). Only as trustworthy as the measured boot that "
                "established kernel integrity; never sufficient alone for an 'at boot' requirement."),
    "measured+runtime": ("mixed", "MEASURED + RUNTIME",
                         "Combines a measured boot fact with a value reported by the running kernel."),
    # Remote attestation (review L2): what the attesting machine's own software sent is not bound to the TPM quote.
    # KI-41: PM-2 is the one check that passes on this basis (INV-04's documented exception); say what that pass is worth.
    "attester-reported": ("attester", "ATTESTER-REPORTED",
                          "Sent by the attesting machine's own software (the TGOS agent), NOT bound to the TPM quote, "
                          "so a dishonest attester can hide a problem here. Such a value can add a failure. One check "
                          "passes on it, PM-2 (Protected Gaming Mode's runtime enforcement): that PASS says only that the "
                          "attester reported nothing wrong, never that the running state is proven, and the verdict "
                          "counts it the same as no report (n/a, which the verdict accepts too). Platform facts with this "
                          "basis are shown only."),
    "measured+attester-reported": ("mixed-attester", "MEASURED + ATTESTER-REPORTED",
                                   "A pass rests on a measured, TPM-bound boot parameter (what the boot requested). The "
                                   "running state it requested is only attester-reported: not bound to the TPM quote, "
                                   "and able only to add failures, never to make the check pass."),
    "reference": ("reference", "REFERENCE",
                  "Derived from known properties of a measured component (for example the distribution kernel's "
                  "build configuration)."),
}

PROVENANCE = {
    "local": ("LOCAL", "Local verification",
              "Evaluated on this machine by the TGOS policy engine running as root: the firmware event log is "
              "replayed against this machine's own TPM PCRs and the running kernel is inspected. Nothing is "
              "signed by the TPM and no third party checked it; TPM genuineness is not established locally."),
    "verifier": ("VERIFIER", "Attested by verifier",
                 "Evaluated by a remote verifier from a TPM-signed quote over a fresh nonce, the event log and the "
                 "EK certificate chain. The verifier signs its result (Ed25519); the dashboard re-checks that "
                 "signature before showing anything."),
}

GROUPS = (
    ("boot", "Secure Boot and boot chain", ("SB-1", "SB-2", "SB-3", "SB-4", "SB-5")),
    ("tpm", "TPM and measured boot", ("TPM-1", "TPM-2", "MB-1", "MB-2", "MB-3")),
    ("kernel", "Kernel integrity", ("K-1", "K-2", "K-3", "K-4", "K-5", "K-6", "K-10")),
    ("dma", "DMA protection (IOMMU)", ("IO-1", "IO-2")),
    ("hardening", "System hardening", ("K-7", "K-8", "K-9", "CPU-1", "K-11", "K-12", "K-13", "K-14", "K-15")),
    ("mode", "Boot mode, Protected Gaming Mode enforcement and disclosure", ("PM-1", "PM-2", "VIRT-1")),
)

# Overview tiles: (key, title, check ids, per-status one-liners). The one-liners restate what the check's
# result means; the check's own detail text is always shown next to them.
TILES = (
    ("secure_boot", "Secure Boot", ("SB-1",),
     {"pass": "Enabled", "fail": "Disabled, in Setup Mode, or not measured",
      "warn": "Enabled, but the platform key is a known test key (PKfail)"}),
    ("tpm", "TPM 2.0", ("TPM-1",),
     {"pass": "TPM 2.0 present", "fail": "No usable TPM 2.0 found",
      "warn": "Virtual or unverified TPM"}),
    ("measured_boot", "Measured boot", ("MB-1", "MB-2"),
     {"pass": "Event log bound to TPM PCRs; boot chain measured",
      "fail": "Event log missing, not bound to the TPM, or inconsistent"}),
    ("kernel_signature", "Kernel signature", ("K-1",),
     {"pass": "Kernel verified by well-known keys under Secure Boot",
      "fail": "Kernel not verified by well-known keys"}),
    ("module_integrity", "Kernel module integrity", ("K-2",),
     {"pass": "Module signatures enforced", "fail": "Unsigned modules can load (or one is loaded)"}),
    ("lockdown", "Kernel lockdown", ("K-3",),
     {"pass": "Integrity lockdown explicitly enabled at boot", "fail": "Not explicitly enabled at boot"}),
    ("kexec", "kexec", ("K-4",),
     {"pass": "Disabled from boot", "fail": "Not disabled at boot"}),
    ("bpf_lsm", "BPF LSM", ("K-5",),
     {"pass": "BPF LSM active", "fail": "BPF LSM not active", "unknown": "Active LSMs could not be determined"}),
    ("iommu", "IOMMU (DMA protection)", ("IO-1",),
     {"pass": "DMA remapping on, passthrough off", "fail": "IOMMU off or passthrough allowed",
      "n/a": "Not required for this device class"}),
    # D-009: these count in the verdict as well (CheckRow.eac_v2 / "COUNTS IN VERDICT")
    ("cmdline_integrity", "Boot parameters (K-6)", ("K-6",),
     {"pass": "No integrity-weakening or boot-control parameter measured",
      "fail": "An integrity-weakening or boot-control parameter was measured"}),
    ("enforcement", "Protected mode enforcement (PM-2)", ("PM-2",),
     {"pass": "Runtime enforcement of the protected boot in force",
      "fail": "Runtime enforcement missing, masked, failed or drifted",
      "n/a": "Not a TGOS Protected Gaming Mode boot",
      "unknown": "Could not be determined"}),
    ("boot_files", "Kernel and initrd (K-10)", ("K-10",),
     {"pass": "The kernel and initrd of a published TGOS release",
      "fail": "Not shown to be the kernel and initrd of a TGOS release that is accepted; the details say why",
      "unknown": "Not compared: not a TGOS Protected Gaming Mode boot, or the lists could not be used"}),
)
HARDWARE_TILES = {"secure_boot", "tpm", "measured_boot", "iommu"}
GENERIC_TEXT = {"pass": "Requirement met", "fail": "Requirement not met", "warn": "Warning - see details",
                "unknown": "Could not be determined", "n/a": "Not applicable"}

MODE_LABEL = {
    "protected": "Protected Gaming Mode",
    "general": "General (developer) mode",
    "unmarked": "Unmarked boot entry (not Protected Gaming Mode)",
    "unknown": "Unknown (no measured kernel command line)",
}
MODE_EXPLANATION = {
    "protected": "The measured kernel command line carries tgos.mode=protected: this boot used the Protected Gaming "
                 "Mode entry (lockdown, kexec off, IOMMU strict, module signatures enforced).",
    "protected, not whole": "The measured kernel command line carries tgos.mode=protected: this boot used the Protected Gaming "
                            "Mode entry, but the entry has lost some of the kernel parameters of its version, so it is not fully protected.",
    "general": "The measured kernel command line carries tgos.mode=general: developer boot without the protected "
               "kernel parameters. Protected games will refuse this configuration.",
    "unmarked": "The measured kernel command line has no tgos.mode marker: this is not a TGOS Protected Gaming Mode boot.",
    "unknown": "No measured kernel command line is available (event log missing or unreadable), so the boot mode "
               "cannot be determined from measurements.",
}

PUBLISHER_STATUS = {
    # games.yaml status -> (kind, label). Wording never claims that a game is playable or supported.
    "fully_verified": ("verified", "Fully verified: run end-to-end by TGOS with evidence"),
    "platform_requirements_satisfied": ("platform", "Platform requirements satisfied per review; not run end-to-end"),
    "pending_publisher_authorization": ("pending", "Pending publisher authorization: Linux not enabled by the publisher"),
    "blocked_proprietary_os_dependency": ("blocked", "Blocked: depends on a proprietary OS component"),
    "not_tested": ("untested", "Unresolved: the sources are missing or disagree"),
}
PENDING_STEAMOS_ONLY = "Pending publisher authorization: on Linux it runs only on Valve's SteamOS"      # field steamos_only (D-150)

ANTI_CHEAT_NAMES = _games.ANTI_CHEAT_NAMES      # one table for the dashboard and `tgos games`

PLATFORM_LOCAL_OK = "Platform requirements satisfied (locally verified)"
NOT_A_GAME_DECISION = ("Platform readiness is not game availability. Whether a game runs on Linux is decided by its "
                       "publisher and anti-cheat vendor (server-side); TGOS shows whether this machine meets "
                       "the published platform requirements.")
TPM_NOTE = ("Read by tgos status (the TPM's maker and firmware version, the processor's family and model, and on an Infineon "
            "TPM the endorsement certificate, which is tested and never shown or kept) and shown for information: no check and no "
            "verdict depends on it. The lists of faulty TPM firmware come from AMD, Intel, Nuvoton, ST, Activision and the Linux kernel.")
BOARD_NOTE = ("Read from the firmware by tgos status (the board's maker and model, the BIOS's version and date) and shown for "
              "information: no check and no verdict depends on it. A note about the pre-boot DMA "
              "flaw goes by the makers' lists of chipsets and the BIOS's date.")
GUARDS_NOTE = "Asked of systemd by `tgos status` and shown for information: no check and no verdict depends on it."
SB_CERTS_NOTE = ("Read from the firmware's KEK, db and dbx by tgos status and shown for information: no check and no verdict depends on "
                 "it. A certificate counts when its bytes are exactly Microsoft's, a revocation in dbx when its hash is on Microsoft's list "
                 "(the ones that Microsoft's list marks optional are counted apart and never warned about); other entries are counted, never "
                 "named.")


# --------------------------------------------------------------------------------------------------------------
# data classes (rendered 1:1 by app.py; asdict() gives the --dump-model JSON)
# --------------------------------------------------------------------------------------------------------------
@dataclass
class Badge:
    kind: str
    label: str
    tooltip: str = ""


@dataclass
class CheckRow:
    id: str
    title: str
    status: str
    status_label: str
    status_raw: str
    basis: str
    basis_kind: str
    basis_label: str
    provenance: str
    provenance_label: str
    detail: str
    remediation: str
    requirement: str
    eac_v2: bool                  # counts in the 'EAC Linux v2 platform requirements' verdict (D-009: incl. K-6, PM-2, K-10)
    evidence: dict = field(default_factory=dict)
    # Only the look and the words of a check that does not count (tgos.dashboard.plain, D-258); `status` stays the policy engine's.
    shown: str = ""
    shown_label: str = ""
    plain_title: str = ""
    plain: str = ""


@dataclass
class Group:
    id: str
    title: str
    status: str
    rows: list[CheckRow] = field(default_factory=list)


@dataclass
class Tile:
    key: str
    title: str
    status: str
    status_label: str
    text: str
    detail: str
    check_ids: list[str]
    bases: list[Badge]
    provenance: str
    virtual: bool = False


@dataclass
class VerdictView:
    available: bool
    state: str
    label: str
    status: str
    failing: list[dict] = field(default_factory=list)
    not_evaluated: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    note: str = ""
    scope: str = ""
    virtual: bool = False
    gating: list[str] = field(default_factory=list)     # what this verdict counts (D-009, from tgos.policy.checks)
    untrusted_source: bool = False                       # PROTO-3: test data, not the root helper's snapshot


@dataclass
class ModeView:
    current: str
    label: str
    status: str
    detail: str
    explanation: str
    basis_label: str = "MEASURED"
    source_check: str = "PM-1"
    not_recorded: bool = False          # General mode, because a chip that is there did not record the last try of Protected Gaming Mode (D-460)


@dataclass
class PlatformView:
    is_virtual: bool | None
    virtualization: str
    banner: str
    note: str = ""                # VIRT-1 UNKNOWN: what the attester claims, and that this proves nothing (review L1)
    by_signs: bool = False        # D-355: systemd names no virtual machine, TGOS sees signs of one (VIRT-1 lists them)


@dataclass
class SourceView:
    kind: str                     # helper | pkexec | file | testing | none
    label: str
    path: str
    generated_at: float | None
    generated_at_text: str
    age_seconds: float | None
    stale: bool
    stale_reason: str
    error: str
    host: dict = field(default_factory=dict)


@dataclass
class AttestationView:
    present: bool
    usable: bool                  # verified with the PINNED verifier key, format understood
    status: str
    headline: str
    signature: str                # valid (pinned key) | unauthenticated (no pin) | wrong-key | invalid | not-checked
    signature_text: str
    signature_status: str = "unknown"   # pass ONLY when the pinned key verified the signature
    key_fingerprint: str = ""
    key_pinned: bool | None = None
    key_text: str = ""
    verifier_name: str = ""
    verifier_version: str = ""
    verifier_mode: str = ""
    disclaimer: str = ""
    tpm_trust: str = ""
    tpm_label: str = ""
    tpm_virtual: bool = False
    state: str = ""
    state_label: str = ""
    failing: list[str] = field(default_factory=list)
    unproven: list[str] = field(default_factory=list)      # the verdict's checks without an answer: they count as not met too (D-009)
    note: str = ""
    issued_at: float | None = None
    issued_at_text: str = ""
    expires_at: float | None = None
    expires_at_text: str = ""
    lifetime: str = ""            # valid | expired | invalid (PROTO-2: invalid = no valid expires_at: never current)
    lifetime_text: str = ""
    lifetime_status: str = "unknown"
    current: bool = False         # usable, within its signed lifetime, not of another boot or boot mode
    boot_mode: str = ""
    same_boot: bool | None = None
    freshness_text: str = ""
    mode_matches: bool | None = None
    platform: dict = field(default_factory=dict)
    platform_text: str = ""       # platform fields, attester-reported ones labeled as such
    not_set_up: bool = False      # no verifier is configured and nothing is wrong with that (tgos.dashboard.plain, D-258)
    explanation: str = ""         # plain words below the headline
    platform_virtual: bool | None = None   # from the result's VIRT-1: True only for WARN/FAIL (review L1)
    virtualization_text: str = ""
    checks: list[CheckRow] = field(default_factory=list)
    path: str = ""
    notes: list[str] = field(default_factory=list)
    last_run: dict | None = None

    @property
    def reasons(self) -> str:
        """Which checks keep the verdict from being met, to stand behind it."""
        parts = [f"{word} {', '.join(ids)}" for word, ids in (("failing", self.failing), ("not proven", self.unproven)) if ids]
        return " - " + "; ".join(parts) if parts else ""


@dataclass
class Readiness:
    state: str                    # satisfied | not_satisfied | not_evaluated | no_profile | unknown_profile
    label: str
    status: str                   # pass | fail | unknown | n/a (for icons)
    basis: str                    # local | verifier
    required: list[str] = field(default_factory=list)
    failing: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    undetermined: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    not_applicable: list[str] = field(default_factory=list)


@dataclass
class TrustView:
    """What a publisher said about Secure Boot, a TPM or attestation (tgos.games.trust_statements), next to what `tgos status`
    measured about the same on this PC (decision D-096). The publisher's side comes from the game list only; the PC's side from the
    status snapshot only; neither changes the other or the game's status."""
    kind: str
    label: str
    signals: list[str]
    signal_names: list[str]
    said: str
    by: str
    date: str
    source: str
    meaning: str
    this_pc: str                  # the checks of `tgos status` for these signals, and for attestation whether this boot is attested
    this_pc_status: str           # pass | warn | fail | unknown: the worst of those checks
    this_pc_checks: list[str] = field(default_factory=list)


@dataclass
class GameView:
    id: str
    title: str
    publisher: str
    anti_cheat: list[str]
    anti_cheat_names: list[str]
    profile: str | None
    profile_title: str
    platform: Readiness
    attested: Readiness | None
    publisher_status: str
    publisher_status_kind: str
    publisher_status_label: str
    blocker: str
    sources: list[str]
    last_reviewed: str
    virtual_platform: bool = False
    by_signs: bool = False        # PlatformView's
    on_this_pc: bool = False      # found in this user's game libraries (tgos.games); installed games come first
    installed_as: str = ""        # on_this_pc: the launcher it is from, unless that is Steam's own library (tgos.games.installed_as)
    whole: bool = True            # on_this_pc: fully installed, and its folder is there
    played_through: str = ""      # on_this_pc only through another game of the library (played_via_steam_appid): that game's name
    advice_kind: str = ""         # tgos.games.advice: verified | open | pending | windows | unknown
    advice_headline: str = ""
    advice: str = ""
    trust: list[TrustView] = field(default_factory=list)   # the game list's trust_signals, each next to this PC's measurements


@dataclass
class LibraryView:
    read: bool = False            # the user's game libraries (Steam and the other launchers) were looked for
    steam_found: bool = False
    message: str = ""
    installed: list[str] = field(default_factory=list)      # ids of listed games (and ways of playing them) found on this PC, in the order of tgos.games.match
    games_listed: int = 0                                   # how many installed games those are (a game in two launchers once)
    not_listed: list[str] = field(default_factory=list)     # names of installed games that the list does not know
    unsure: list[str] = field(default_factory=list)         # names that a listed game has too, but that do not say enough (tgos.games.name_index)
    problems: list[str] = field(default_factory=list)
    note: str = _games.NOT_A_PROMISE      # with a game list: games.promise_note(), which adds NO_MATCH_YET while no entry is fully_verified


@dataclass
class GamesView:
    available: bool
    path: str
    message: str
    disclaimer: str = NOT_A_GAME_DECISION
    profiles: dict = field(default_factory=dict)
    items: list[GameView] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    library: LibraryView = field(default_factory=LibraryView)
    untrusted: str = ""           # KI-106: the option or variable that chose a list other than the image's


@dataclass
class ActionState:
    id: str
    label: str
    enabled: bool
    reason: str
    command: list[str] = field(default_factory=list)


@dataclass
class Notice:
    level: str                    # info | warning | error
    text: str
    kind: str = ""                # no_status | stale | refused | unreadable | broken | account: the simple view says these in its own words (tgos.dashboard.simple)


@dataclass
class TpmView:
    """This PC's TPM as `tgos status` read it (tgos.status.tpminfo, D-047). Shown only: no check and no verdict depends on it."""
    read: bool = False
    status: str = "unknown"        # info | warn | unknown
    text: str = "No status yet."
    firmware: str = ""
    notes: list[dict] = field(default_factory=list)      # {"id", "level": warn | info, "text", "sources": [url, ...]}
    note: str = TPM_NOTE


@dataclass
class BoardView:
    """This PC's board and BIOS as `tgos status` read them (tgos.status.boardinfo, D-048). Shown only: no check and no verdict depends on
    them."""
    read: bool = False
    status: str = "unknown"        # info | warn | unknown
    text: str = "No status yet."
    dma_protection: str = ""
    notes: list[dict] = field(default_factory=list)      # {"id", "level": warn | info, "text", "sources": [url, ...]}
    note: str = BOARD_NOTE


@dataclass
class SbCertsView:
    """Microsoft's Secure Boot certificates in the firmware, as `tgos status` read them (tgos.status.sbcerts, D-080). Shown only: no check
    and no verdict depends on them."""
    read: bool = False
    status: str = "unknown"        # info | warn | unknown
    text: str = "No status yet."
    lines: list[str] = field(default_factory=list)       # "KEK: ...", "db: ...", "dbx: ..."
    notes: list[dict] = field(default_factory=list)      # {"id", "level": warn | info, "text", "sources": [url, ...]}
    note: str = SB_CERTS_NOTE


@dataclass
class DashboardModel:
    format: str
    generated_at: float
    source: SourceView
    platform: PlatformView
    verdict: VerdictView
    mode: ModeView
    summary: list[Tile]
    groups: list[Group]
    problems: list[CheckRow]
    attestation: AttestationView
    games: GamesView
    actions: list[ActionState]
    notices: list[Notice]
    legend: dict
    tpm: TpmView = field(default_factory=TpmView)
    board: BoardView = field(default_factory=BoardView)
    secure_boot_certs: SbCertsView = field(default_factory=SbCertsView)
    guards: list[dict] = field(default_factory=list)       # the notes of tgos.status.guards (D-473): only about what may be off

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------------------------------------------
# inputs
# --------------------------------------------------------------------------------------------------------------
@dataclass
class AttestationConfig:
    path: str = "/etc/tgos/attestation.conf"
    present: bool = False
    verifier_url: str | None = None
    verifier_public_key: str | None = None
    allow_insecure_http: bool = False
    problems: list[str] = field(default_factory=list)


@dataclass
class Inputs:
    status: dict | None = None
    status_source: str = "none"   # helper | pkexec | file | testing | none
    status_path: str = ""
    status_error: str = ""
    status_refused: str = ""      # PROTO-3: why /run/tgos/status.json was not used (not root-owned / writable by others)
    source_notes: list[str] = field(default_factory=list)   # e.g. an ignored TGOS_RUN_DIR
    without_password: object = None   # one of the words in accounts.ADVICE, only for an administrator
    attestation: dict | None = None
    attestation_path: str = ""
    attestation_error: str = ""
    games_untrusted: str = ""         # KI-106 (RD-4): "--games" or "$TGOS_GAMES_FILE" when a game list the user chose is read
    attestation_untrusted: str = ""   # KI-98: the options that named the result or key file ("--attestation-file", ...)
    attest_run: dict | None = None
    games: dict | None = None
    games_path: str = ""
    games_error: str = ""
    library: object = None        # tgos.games.Library of the user who runs the dashboard; None: not read
    config: AttestationConfig = field(default_factory=AttestationConfig)
    now: float | None = None
    local_boot_id: str | None = None
    slept: float | None = None    # sources.slept(), for a snapshot from before a sleep
    tgos_command: str = "/usr/bin/tgos"
    mode_helper: str | None = None
    status_unit: bool = False     # tgos-status.service and the trigger that starts it installed (actions.unit_startable)
    attest_unit: bool = False     # tgos-attest.service and the trigger installed


# --------------------------------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------------------------------
def norm_status(value) -> str:
    s = str(value or "").strip().lower()
    return s if s in STATUS_LABEL else "unknown"


def worst(statuses) -> str:
    """Worst-of: fail < unknown < warn < pass; n/a only if everything is n/a; no input -> unknown."""
    sts = [norm_status(s) for s in statuses]
    if not sts:
        return "unknown"
    applicable = [s for s in sts if s != "n/a"]
    if not applicable:
        return "n/a"
    return min(applicable, key=lambda s: SEVERITY[s])


def basis_info(raw: str) -> tuple[str, str, str]:
    raw = str(raw or "").strip().lower()
    if raw in BASIS:
        return BASIS[raw]
    return ("other", raw.upper() or "UNSPECIFIED", "Basis not documented by this dashboard version.")


def fmt_time(ts: float | None) -> str:
    if ts is None:
        return ""
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(float(ts)))
    except (OverflowError, ValueError, OSError):
        return str(ts)


def fmt_age(seconds: float | None) -> str:
    if seconds is None:
        return ""
    s = int(max(0, seconds))
    if s < 90:
        return f"{s} s"
    if s < 90 * 60:
        return f"{s // 60} min"
    if s < 48 * 3600:
        return f"{s // 3600} h {s % 3600 // 60} min"
    return f"{s // 86400} days"


def _str(v, default: str = "") -> str:
    return default if v is None else str(v)


def finite_number(v) -> float | None:
    """A JSON number as a finite float, else None: text, a bool, and an integer too large for a float (strict JSON keeps
    integers of up to 4300 digits, and float() of a larger one raises OverflowError) are not numbers here (KI-69)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except OverflowError:
        return None
    return f if math.isfinite(f) else None


def _id_list(v) -> list[str] | None:
    """A verdict's list of check ids: [] when absent, None when it is not a list of texts (KI-69)."""
    if v is None:
        return []
    if isinstance(v, list) and all(isinstance(i, str) for i in v):
        return list(v)
    return None


def check_rows(checks, provenance: str, notices: list[Notice] | None = None,
               gating: tuple[str, ...] | None = None) -> list[CheckRow]:
    rows: list[CheckRow] = []
    if not isinstance(checks, list):
        if notices is not None:
            notices.append(Notice("error", "Status data has no list of checks."))
        return rows
    if gating is None:
        gating = verdict_check_ids(str(c["id"]) for c in checks if isinstance(c, dict) and c.get("id"))
    for i, c in enumerate(checks):
        if not isinstance(c, dict) or not c.get("id"):
            if notices is not None:
                notices.append(Notice("warning", f"Check entry #{i + 1} is malformed and was ignored."))
            continue
        status = norm_status(c.get("status"))
        kind, blabel, _ = basis_info(c.get("basis"))
        plabel = PROVENANCE[provenance][1]
        rows.append(CheckRow(
            id=str(c["id"]), title=_str(c.get("title"), str(c["id"])), status=status, status_label=STATUS_LABEL[status],
            status_raw=_str(c.get("status")), basis=_str(c.get("basis")), basis_kind=kind, basis_label=blabel,
            provenance=provenance, provenance_label=plabel, detail=_str(c.get("detail")),
            remediation=_str(c.get("remediation")), requirement=_str(c.get("requirement")),
            eac_v2=str(c["id"]) in gating,
            evidence=c.get("evidence") if isinstance(c.get("evidence"), dict) else {}, shown=status, shown_label=STATUS_LABEL[status]))
    for r in rows:
        words = plain.explain(r)
        if words is not None:
            r.plain_title, r.plain, r.shown, r.shown_label = words.title, words.text, words.shown, words.word
    return rows


def _by_id(rows: list[CheckRow]) -> dict[str, CheckRow]:
    out: dict[str, CheckRow] = {}
    for r in rows:
        out.setdefault(r.id, r)   # first occurrence wins (the policy engine emits each id once)
    return out


# --------------------------------------------------------------------------------------------------------------
# sections
# --------------------------------------------------------------------------------------------------------------
VIRT_NOT_REPORTED = "virtualization: the attester reports none (not TPM-bound, not proof of bare metal)"
VIRTUAL_BANNER = ("VIRTUAL MACHINE ({}): firmware, Secure Boot and TPM results describe VIRTUAL hardware (e.g. OVMF, "
                  "swtpm). They validate the software path only and do not establish physical platform trust.")

SIGNS = "signs of a virtual machine"
SIGNS_BANNER = ("SIGNS OF A VIRTUAL MACHINE (VIRT-1 names them): in one, firmware, Secure Boot and TPM results describe virtual hardware, or a chip "
                "that the machine only borrows, and do not establish physical platform trust.")


def build_platform(by: dict[str, CheckRow], meta: dict) -> PlatformView:
    """Virtual only when VIRT-1 says so (WARN/FAIL: a virtual TPM, or a hypervisor the system reports) or the root
    helper detected one (meta). The verifier always emits VIRT-1; UNKNOWN there means the attester claims no hypervisor,
    which is not TPM-bound and proves nothing either way (review L1)."""
    virt = by.get("VIRT-1")
    what = _str(meta.get("virtualization"))
    if virt is not None and virt.status in ("warn", "fail"):
        claimed = virt.evidence.get("attester_virtualization")
        claimed = claimed if isinstance(claimed, str) and claimed not in ("", "none", "unknown") else None
        m = re.search(r"Running under (\S+?)[.\s(]", virt.detail + " ")
        by_signs = not claimed and m is None and bool(virt.evidence.get("signs")) and what in ("", "unknown", "none")
        if by_signs and virt.evidence.get("virtual_tpm") is not True:
            return PlatformView(True, SIGNS, SIGNS_BANNER, by_signs=True)
        if virt.evidence.get("virtual_tpm") is True:
            what = "virtual TPM" + (f"; the attester reports {claimed}" if claimed else "")
        else:
            what = claimed or (m.group(1) if m else None) or (what if what not in ("", "unknown", "none") else
                                                              "a hypervisor")
        return PlatformView(True, what, VIRTUAL_BANNER.format(what))
    if virt is not None:              # UNKNOWN (or pass/n-a): the attester's unbound claim, never "bare metal"
        claimed = virt.evidence.get("attester_virtualization")
        note = (VIRT_NOT_REPORTED if claimed in (None, "", "none", "unknown") else
                f"virtualization: the attester reports {claimed} (not TPM-bound)")
        if what not in ("", "unknown", "none"):          # the local root helper saw a hypervisor: that decides locally
            return PlatformView(True, what, f"VIRTUAL MACHINE ({what}): results describe virtual hardware only.", note)
        return PlatformView(None, str(claimed) if claimed else "not reported", "", note)
    if what in ("", "unknown") or not by:
        return PlatformView(None, what or "unknown", "")
    if what != "none":
        return PlatformView(True, what, f"VIRTUAL MACHINE ({what}): results describe virtual hardware only.")
    return PlatformView(False, "none", "")


def build_verdict(status: dict | None, by: dict[str, CheckRow], platform: PlatformView,
                  gating: tuple[str, ...] = VERDICT_CHECKS, untrusted_source: bool = False, stale: bool = False) -> VerdictView:
    scope = ("Local verification on this machine: the measured boot log is checked against this machine's TPM PCRs "
             "and the running kernel is inspected. This is not remote attestation and does not prove the TPM is genuine.")
    v, meta = (status.get("verdict"), status.get("meta")) if isinstance(status, dict) else (None, None)
    if not isinstance(v, dict):
        return VerdictView(False, "unknown", "NO DATA", "unknown", scope=scope,
                           note="The last check broke off." if isinstance(meta, dict) and meta.get("error") else "No platform status available yet.", gating=list(gating),
                           untrusted_source=untrusted_source)
    lists = {key: _id_list(v.get(key)) for key in ("failing", "not_evaluated", "unverified")}
    if any(ids is None for ids in lists.values()):   # KI-69: a verdict of an unexpected shape is not shown at all
        bad = ", ".join(key for key, ids in lists.items() if ids is None)
        return VerdictView(False, "unknown", "UNREADABLE", "unknown", scope=scope,
                           note=f"The status's verdict is not readable ({bad} is not a list of check ids), so it is "
                                "not shown. Use Refresh to measure this machine again.", gating=list(gating),
                           untrusted_source=untrusted_source)
    state = _str(v.get("state"), "unknown")
    failing = [{"id": i, "title": by[i].title if i in by else i} for i in lists["failing"]]
    # A gating check absent from the rows was not evaluated (e.g. a status of an older tgos that did not count it):
    # never presented as satisfied (D-009: UNKNOWN or missing in a gating check means not met).
    not_eval = list(dict.fromkeys(lists["not_evaluated"] + [i for i in gating if i not in by]))
    undetermined = list(dict.fromkeys([i for i in gating if i in by and by[i].status == "unknown"]
                                      + [i for i in lists["unverified"] if i not in not_eval]))
    label = {"met": "MET", "met_on_virtual_tpm": "MET ON VIRTUAL TPM", "not_met": "NOT MET"}.get(state, state.upper() or "UNKNOWN")
    st = {"met": "pass", "met_on_virtual_tpm": "warn", "not_met": "fail"}.get(state, "unknown")
    if st == "pass" and (undetermined or not_eval):
        st = "warn"
    virtual = bool(platform.is_virtual)
    if virtual and state.startswith("met"):
        label += " (VIRTUAL MACHINE)"
        st = "warn" if st == "pass" else st
    if stale:
        label += WHEN
        st = not_green(st, stale)
    if untrusted_source:              # PROTO-3: never shown as this machine's state
        label = f"UNTRUSTED TEST DATA: {label}"
        st = "unknown"
    return VerdictView(True, state, label, st, failing, not_eval, undetermined, _str(v.get("note")), scope, virtual,
                       list(gating), untrusted_source)


def not_green(status: str, stale: bool) -> str:
    return "warn" if stale and status == "pass" else status


def build_mode(by: dict[str, CheckRow]) -> ModeView:
    pm = by.get("PM-1")
    if pm is None:
        return ModeView("unknown", MODE_LABEL["unknown"], "unknown", "No PM-1 check in the status data.",
                        MODE_EXPLANATION["unknown"])
    raw = pm.evidence.get("mode") if isinstance(pm.evidence, dict) else None
    if raw is None:
        m = re.search(r"tgos\.mode=(\S*?)\.?\s*$", pm.detail)
        raw = m.group(1) if m else None
    if pm.status == "warn" and raw == "protected" and pm.evidence.get("missing"):              # on, without all of its parameters (KI-552)
        return ModeView("protected", MODE_LABEL["protected"], pm.status, pm.detail, MODE_EXPLANATION["protected, not whole"])
    if pm.status == "pass":
        current = "protected"
    elif raw in (None, "", "None"):
        current = "unmarked"
    elif raw == "general":
        current = "general"
    elif raw == "protected":          # marker present but the check did not pass: trust the check, not the text
        current = "unmarked"
    else:
        current = "unmarked"
    return ModeView(current, MODE_LABEL[current], pm.status, pm.detail, MODE_EXPLANATION[current])


def build_tiles(by: dict[str, CheckRow], platform: PlatformView, stale: bool = False) -> list[Tile]:
    tiles = []
    for key, title, ids, texts in TILES:
        rows = [by[i] for i in ids if i in by]
        if not rows:
            tiles.append(Tile(key, title, "unknown", "NOT EVALUATED", "Not evaluated (no data for " + ", ".join(ids) + ")",
                              "", list(ids), [], "local", bool(platform.is_virtual and key in HARDWARE_TILES)))
            continue
        st = worst(r.status for r in rows)
        text = texts.get(st) or GENERIC_TEXT[st]
        missing = [i for i in ids if i not in by]
        if missing:
            text += f" (not evaluated: {', '.join(missing)})"
            st = worst([st, "unknown"])
        seen, bases = set(), []
        for r in rows:
            if r.basis_kind not in seen:
                seen.add(r.basis_kind)
                bases.append(Badge(r.basis_kind, r.basis_label, basis_info(r.basis)[2]))
        detail = "\n".join(f"{r.id}: {r.detail}" for r in rows)
        tiles.append(Tile(key, title, not_green(st, stale), STATUS_LABEL[st], text + (WHEN if stale else ""), detail, list(ids), bases, rows[0].provenance,
                          bool(platform.is_virtual and key in HARDWARE_TILES)))
    return tiles


def build_groups(rows: list[CheckRow]) -> list[Group]:
    groups, placed = [], set()
    for gid, title, ids in GROUPS:
        members = [r for r in rows if r.id in ids]
        members.sort(key=lambda r: ids.index(r.id))
        placed.update(r.id for r in members)
        if members:
            groups.append(Group(gid, title, worst(r.shown for r in members), members))
    other = [r for r in rows if r.id not in placed]
    if other:
        groups.append(Group("other", "Other checks", worst(r.shown for r in other), other))
    return groups


def build_problems(rows: list[CheckRow]) -> list[CheckRow]:
    order = {r.id: i for i, r in enumerate(rows)}
    probs = [r for r in rows if r.status in ("fail", "unknown", "warn")]
    probs.sort(key=lambda r: (SEVERITY[r.status], not r.eac_v2, order[r.id]))
    return probs


def _b64(text) -> bytes | None:
    """A key in base64's one spelling, as the agent, `tgos status` and `verify-result` read it (evidence.strict_b64decode,
    review RV-3, KI-69); None for anything else, a value that is not text included."""
    if not isinstance(text, str):
        return None
    try:
        return strict_b64decode(text)
    except ValueError:            # binascii.Error, and non-ASCII text
        return None


def _result_shape_problem(r: dict) -> str:
    """Why a signed result cannot be read as the verifier writes one, or "" (KI-69). Every part the dashboard reads
    must have its type: a part that is there with another type makes the whole result unreadable, so nothing in it is
    shown, as `tgos status` shows a result it cannot read."""
    def obj(v, where: str, required: bool = False) -> str:
        if v is None and not required:
            return ""
        return "" if isinstance(v, dict) else f"{where} is not an object"
    verdicts = r.get("verdicts")
    eac = verdicts.get("eac_linux_v2_platform_requirements") if isinstance(verdicts, dict) else None
    quote = r.get("quote")
    for why in (obj(r.get("verifier"), "verifier"), obj(r.get("platform"), "platform"),
                obj(verdicts, "verdicts", True), obj(eac, "the EAC v2 verdict", True), obj(r.get("boot"), "boot"),
                obj(quote, "quote"), obj(quote.get("clock") if isinstance(quote, dict) else None, "the quote's clock")):
        if why:
            return why
    if "checks" in r and not isinstance(r["checks"], list):
        return "checks is not a list"
    for key in ("failing", "unverified", "not_evaluated"):
        if _id_list(eac.get(key)) is None:
            return f"the EAC v2 verdict's {key} is not a list of check ids"
    return ""


def _verify_signature(signed: dict) -> bool:
    from ..verifier.service import verify_result_signature   # Ed25519 over canonical JSON (cryptography)
    return verify_result_signature(signed)


def untrusted_attestation(inp: Inputs) -> str:
    """The command-line options that make the attestation result or its key a user's file (KI-98, RD-1): the two attestation options
    and the two status sources the user chooses (--status-file, --testing-env-run-dir). The result embedded in such a status file
    would be checked against root's pinned key, and its reset counter and mode come from that same file, so a genuine result of
    another PC of the same verifier (or of an earlier boot) would look like this machine's. Empty when nothing was chosen."""
    own = {"file": "--status-file", "testing": "--testing-env-run-dir"}.get(inp.status_source, "")
    return " and ".join(x for x in (inp.attestation_untrusted, own) if x)


def build_attestation(signed, inp: Inputs, current_mode: str, meta: dict, now: float | None = None) -> AttestationView:
    now = (time.time() if inp.now is None else inp.now) if now is None else now
    cfg = inp.config
    not_set_up = not (cfg.verifier_url or cfg.verifier_public_key or cfg.problems)
    if signed is None:
        text = "No remote attestation result on this machine yet."
        if inp.attestation_error:
            text = f"Attestation result unreadable: {inp.attestation_error}"
        elif not_set_up:
            return AttestationView(False, False, "n/a", plain.NO_VERIFIER, "not-checked", "", path=inp.attestation_path,
                                   last_run=inp.attest_run, not_set_up=True, explanation=plain.NO_VERIFIER_TEXT)
        return AttestationView(False, False, "unknown", text, "not-checked", "", path=inp.attestation_path,
                               last_run=inp.attest_run)
    untrusted = untrusted_attestation(inp)
    if untrusted:     # KI-98, RD-1: a result or key from files the user chose is never this machine's result
        return AttestationView(True, False, "warn",
                               f"UNTRUSTED TEST DATA: the result or the verifier key comes from {untrusted} "
                               "on the command line, not from root's files - not checked and not used.",
                               "not-checked", "", path=inp.attestation_path, last_run=inp.attest_run)
    if not isinstance(signed, dict) or not isinstance(signed.get("result"), dict):
        return AttestationView(True, False, "fail", "Unrecognized attestation file (no signed result) - ignored.",
                               "not-checked", "", path=inp.attestation_path, last_run=inp.attest_run)
    sig_ok = _verify_signature(signed)                # against the key EMBEDDED in the file: integrity only
    key = _b64(signed.get("verifier_public_key"))
    fp = hashlib.sha256(key).hexdigest()[:32] if key else ""
    pinned_key = _b64(cfg.verifier_public_key) if cfg.verifier_public_key else None
    if cfg.verifier_public_key and (pinned_key is None or len(pinned_key) != 32):
        pinned: bool | None = False
        key_text = (f"The VERIFIER_PUBLIC_KEY in {cfg.path} is not a base64 Ed25519 public key (32 bytes, spelled as "
                    "base64 writes it), so no result can be authenticated.")
    elif pinned_key is None:
        pinned = None
        key_text = (f"No verifier key pinned (VERIFIER_PUBLIC_KEY unset in {cfg.path}): a signature that matches the key "
                    "embedded in the result shows only that it was not modified after signing, not who signed it - "
                    "anyone able to answer for the verifier could have produced it.")
    else:
        pinned = pinned_key == key
        key_text = ("Signed by the pinned verifier key." if pinned else
                    "Signed by a key that does NOT match the pinned VERIFIER_PUBLIC_KEY.")
    if not sig_ok:
        signature, sig_text = "invalid", "Ed25519 signature INVALID"
    elif pinned is None:
        signature, sig_text = "unauthenticated", "Ed25519 signature consistent with the key embedded in the result (UNAUTHENTICATED)"
    elif pinned is False:
        signature, sig_text = "wrong-key", "Ed25519 signature does not verify with the pinned verifier key"
    else:
        signature, sig_text = "valid", "Ed25519 signature valid for the pinned verifier key"
    view = AttestationView(True, False, "fail", "", signature, sig_text,
                           signature_status={"valid": "pass", "unauthenticated": "warn"}.get(signature, "fail"),
                           key_fingerprint=fp, key_pinned=pinned, key_text=key_text, path=inp.attestation_path,
                           last_run=inp.attest_run)
    if not sig_ok:
        view.headline = "Signature INVALID - the attestation result was modified or forged and is ignored."
        return view
    if pinned is False:
        view.headline = "Signed by an untrusted key - the attestation result is ignored."
        return view
    if pinned is None and not_set_up:      # calm, and never like a pass: gray, and nothing of the result is shown (D-258)
        view.status, view.headline, view.not_set_up = "n/a", plain.NO_VERIFIER, True
        view.explanation = f"{plain.NO_VERIFIER_TEXT}\n\n{plain.OLD_RESULT}"
        return view
    if pinned is None:
        view.status = "warn"
        view.headline = ("UNAUTHENTICATED - no verifier key pinned (VERIFIER_PUBLIC_KEY), so the attestation result is "
                         "not used.")
        return view
    r = signed["result"]
    if r.get("format") != RESULT_FORMAT:
        view.headline = f"Unsupported result format {r.get('format')!r} - ignored."
        return view
    why = _result_shape_problem(r)
    if why:                           # KI-69: a signed result of an unexpected shape is ignored, never half read
        view.headline = f"The attestation result has an unexpected shape ({why}) - ignored."
        return view
    view.usable = True
    quoted, ended = finite_number(signed.get("quoted_at")), finite_number((inp.attest_run or {}).get("finished_uptime"))
    if signed.get("boot_id") == inp.local_boot_id and None not in (quoted, ended) and quoted > ended:      # by the PC's uptime: its clock can jump
        view.last_run = None          # `tgos attest` in a terminal leaves no record, so the recorded run was not the last one
    ver = r.get("verifier") or {}
    view.verifier_name, view.verifier_version = _str(ver.get("name")), _str(ver.get("version"))
    view.verifier_mode = _str(ver.get("mode"))
    view.disclaimer = _str(r.get("disclaimer"))
    plat = r.get("platform") or {}
    verdicts = r.get("verdicts") or {}
    trust = _str(plat.get("tpm_trust") or verdicts.get("hardware_trust"), "unknown")
    view.tpm_trust = trust
    view.tpm_virtual = trust == "virtual"
    view.tpm_label = {
        "virtual": "VIRTUAL TPM: the EK certificate chains to a virtual/lab CA. Validates the software path only; "
                   "does not establish physical platform trust.",
        "physical": "Physical TPM: the EK certificate chains to a TPM manufacturer CA.",
    }.get(trust, f"TPM provenance not established (trust: {trust}).")
    view.platform = {k: plat.get(k) for k in ("tpm_manufacturer", "tpm_model", "virtualization", "kernel", "os")}
    view.checks = check_rows(r.get("checks"), "verifier")
    # L1: the result's VIRT-1 decides, and only WARN/FAIL means virtual; UNKNOWN is the attester's unbound claim.
    att_platform = build_platform(_by_id(view.checks), {})
    view.platform_virtual = att_platform.is_virtual
    view.virtualization_text = att_platform.note or (f"virtualization: {att_platform.virtualization}"
                                                     if att_platform.is_virtual else "")
    if att_platform.by_signs:
        view.virtualization_text = f"{SIGNS} (VIRT-1)"
    # virtualization/kernel/os always came from the agent's software (results of older verifiers carry no basis map)
    basis = plat.get("basis") if isinstance(plat.get("basis"), dict) else {}
    reported = {"virtualization", "kernel", "os"} | {k for k, b in basis.items() if b == "attester-reported"}
    view.platform_text = ", ".join(
        att_platform.note if k == "virtualization" and att_platform.note else
        f"{k}: {v}" + (" (attester-reported)" if k in reported else "")
        for k, v in view.platform.items() if v)
    eac = verdicts.get("eac_linux_v2_platform_requirements") or {}
    view.state = _str(eac.get("state"), "unknown")
    view.state_label = {"met": "MET", "met_on_virtual_tpm": "MET ON VIRTUAL TPM",
                        "not_met": "NOT MET"}.get(view.state, view.state.upper())
    view.failing = list(_id_list(eac.get("failing")) or [])
    view.unproven = list(dict.fromkeys([*(_id_list(eac.get("unverified")) or []), *(_id_list(eac.get("not_evaluated")) or [])]))
    view.note = _str(eac.get("note"))
    view.issued_at = finite_number(r.get("issued_at"))
    view.issued_at_text = fmt_time(view.issued_at)
    # PROTO-2: the signed lifetime. No valid expires_at (older TGOS verifiers did not set it, or malformed) = never current.
    from ..verifier.service import clock_note, result_lifetime
    view.lifetime, view.lifetime_text = result_lifetime(r, now)
    clocks = clock_note(signed) if view.lifetime in ("early", "expired") else ""
    view.expires_at = float(r["expires_at"]) if view.lifetime != "invalid" else None
    view.expires_at_text = fmt_time(view.expires_at)
    view.lifetime_status = {"valid": "pass", "expired": "warn", "early": "warn"}.get(view.lifetime, "fail")
    boot = r.get("boot") or {}
    view.boot_mode = _str(boot.get("mode"), "unknown")

    # Does this result describe the CURRENT boot? Prefer the TPM reset counter (signed into the quote, increments
    # on every TPM reset = every boot) over wall-clock comparisons, which depend on synchronized clocks. Results of a
    # verifier since E-382 carry no counter (it named the TPM at every verifier, D-184): the agent's boot_id decides.
    tpm_clock = meta.get("tpm_clock") if isinstance(meta.get("tpm_clock"), dict) else {}
    q_clock = (r.get("quote") or {}).get("clock") or {}
    cur_reset, att_reset = tpm_clock.get("reset_count"), q_clock.get("reset_count")
    cur_boot = inp.local_boot_id or meta.get("boot_id")      # also while there is no snapshot. A file on the command line does not get here
    att_boot = signed.get("boot_id") if isinstance(signed.get("boot_id"), str) else None
    if isinstance(cur_reset, int) and isinstance(att_reset, int):
        view.same_boot = cur_reset == att_reset
        view.freshness_text = (f"Current boot: the TPM reset counter in the signed quote ({att_reset}) equals this boot's ({cur_reset})."
                               if view.same_boot else
                               f"PREVIOUS BOOT: the TPM reset counter in the signed quote ({att_reset}) differs from this "
                               f"boot's ({cur_reset}); the result does not describe the current boot.")
    elif cur_boot and att_boot:          # agent-10: boot_id the agent recorded when it saved the result
        view.same_boot = cur_boot == att_boot
        view.freshness_text = ("Current boot: the agent saved this result during this boot (boot_id)." if view.same_boot
                               else "PREVIOUS BOOT: the agent saved this result during another boot (boot_id differs).")
    elif finite_number(meta.get("boot_time")) is not None and view.issued_at is not None:
        view.same_boot = view.issued_at >= finite_number(meta["boot_time"])
        view.freshness_text = (("Issued after this boot started" if view.same_boot else
                                "PREVIOUS BOOT: issued before this boot started") +
                               " (by timestamps; assumes the verifier's and this machine's clocks agree).")
    else:
        view.same_boot = None
        view.freshness_text = "Cannot tell whether this result describes the current boot (no boot reference in the status data)."
    if current_mode in ("protected", "general", "unmarked") and view.boot_mode:
        att_mode = view.boot_mode if view.boot_mode in ("protected", "general") else "unmarked"
        view.mode_matches = att_mode == current_mode
        if not view.mode_matches:
            view.notes.append(f"The attested boot was {MODE_LABEL[att_mode]}; the current boot is {MODE_LABEL[current_mode]}.")
    if view.same_boot is False:
        view.notes.append("This attestation describes an earlier boot. Run attestation again to attest the current boot.")

    stale = view.same_boot is False or view.mode_matches is False
    # KI-204: this status check (made in this boot, by root) heard nothing from the TPM whose quote the result stands on
    checked = inp.status.get("last_attestation_check") if isinstance(inp.status, dict) else None
    silent = inp.status_source in ROOTS and isinstance(checked, dict) and checked.get("tpm_answers") is False
    view.current = view.lifetime == "valid" and not stale and not silent
    if view.state == "not_met":
        view.status = "fail"
        view.headline = "NOT MET" + view.reasons
    elif view.state == "met_on_virtual_tpm" or (view.state == "met" and view.tpm_virtual):
        view.status = "warn"
        view.headline = "MET ON VIRTUAL TPM - validates the software path only"
        if trust == "physical":                          # D-355
            view.state_label = "MET IN A VIRTUAL MACHINE ONLY"
            view.headline = (f"{view.state_label} - a physical TPM, but the attested platform {'shows' if att_platform.by_signs else 'reports'} "
                             f"{view.virtualization_text or 'a virtual machine'}")
    elif view.state == "met" and trust == "physical" and view.platform_virtual is not True:
        view.status = "pass"
        view.headline = "MET - physical TPM"
    elif view.state == "met" and trust == "physical":     # L1: a physical TPM, but the platform reports a hypervisor
        view.status = "warn"
        view.headline = f"MET - physical TPM, but the attested platform reports {view.virtualization_text}"
    else:
        view.status = "unknown"
        view.headline = f"Verdict: {view.state_label or 'unknown'}"
    if stale:
        view.headline += " (describes another boot)"
        view.status = worst([view.status, "warn"])
    if silent:
        view.headline += " (NOT CURRENT - the TPM does not answer now)"
        view.status = worst([view.status, "warn"])
        view.notes.append("The last status check could read nothing from this PC's TPM, so this result no longer says anything about "
                          "the PC as it is now. Restart the PC; if that does not help, look at the TPM's setting in the firmware.")
    if view.lifetime == "invalid":       # PROTO-2: a failure - never shown as current
        view.headline += " - NOT CURRENT: the signed result has no valid expiry; run attestation again"
        view.status = "fail"
        view.notes.append(f"This result cannot be current: {view.lifetime_text}.")
    elif view.lifetime == "expired":
        view.headline += " (EXPIRED - run attestation again)"
        view.status = worst([view.status, "warn"])
        view.notes.append(f"The signed result {view.lifetime_text}; it is shown as history, not as the current state.")
    elif view.lifetime == "early":       # D-175: the age of the result is not known, so it is not current
        view.headline += " (NOT CURRENT - the clocks disagree)"
        view.status = worst([view.status, "warn"])
        view.notes.append(f"The signed result was {view.lifetime_text}. Check this PC's date and time, then run attestation again.")
    if clocks:
        view.notes.append(f"{clocks[0].upper()}{clocks[1:]}.")
    if view.verifier_mode.upper() == "DEVELOPMENT":
        view.notes.append("Issued by a DEVELOPMENT verifier: not an anti-cheat vendor decision.")
    return view


def evaluate_requirements(required: list[str], by: dict[str, CheckRow]) -> dict[str, list[str]]:
    res = {"failing": [], "missing": [], "undetermined": [], "warnings": [], "not_applicable": []}
    for cid in required:
        row = by.get(cid)
        if row is None:
            res["missing"].append(cid)
        elif row.status == "fail":
            res["failing"].append(cid)
        elif row.status == "unknown":
            res["undetermined"].append(cid)
        elif row.status == "warn":
            res["warnings"].append(cid)
        elif row.status == "n/a":
            res["not_applicable"].append(cid)
    return res


def readiness(required: list[str], by: dict[str, CheckRow], basis: str, attested_label: str = "") -> Readiness:
    if not by:
        return Readiness("not_evaluated", "Platform requirements not evaluated (no status data)", "unknown", basis,
                         list(required), missing=list(required))
    ev = evaluate_requirements(required, by)
    if ev["failing"]:
        state, status = "not_satisfied", "fail"
        label = "Platform requirements NOT satisfied: " + ", ".join(ev["failing"])
    elif ev["missing"] or ev["undetermined"]:
        state, status = "not_evaluated", "unknown"
        label = "Platform requirements not fully evaluated: " + ", ".join(ev["missing"] + ev["undetermined"])
    else:
        state, status = "satisfied", "pass"
        label = PLATFORM_LOCAL_OK if basis == "local" else f"Platform requirements satisfied ({attested_label})"
        if ev["warnings"]:
            status = "warn"
    return Readiness(state, label, status, basis, list(required), **ev)


# Which checks of `tgos status` say something about each signal a publisher names (titles in tgos.policy.checks).
TRUST_CHECKS = {"secure_boot": ("SB-1",), "tpm": ("TPM-1",), "attestation": ("MB-1", "MB-2")}


def trust_on_this_pc(signals: list[str], by: dict[str, CheckRow], att: AttestationView, platform: PlatformView,
                     untrusted_source: bool, stale: bool = False) -> tuple[str, str, list[str]]:
    """(text, status, check ids): what `tgos status` measured on this PC for the signals a publisher names. Never more than the checks say:
    green only for a physical PC (VIRT-1 says so), measured here as root (not a status file or test data) and not stale, and for attestation only with a current
    result of the configured verifier that says met on a physical TPM."""
    ids = [c for sig in signals for c in TRUST_CHECKS.get(sig, ())]
    if not by:
        return "Not measured on this PC yet: no status data (Refresh measures it).", "unknown", ids
    parts, statuses = [], []
    for cid in ids:
        row = by.get(cid)
        if row is None:
            parts.append(f"{cid}: not in the status data")
            statuses.append("unknown")
        else:
            parts.append(f"{cid} {row.title}: {row.status_label}")
            statuses.append(row.status if row.status in ("pass", "warn", "fail") else "unknown")
    head = ("As the status file shown says (not measured on this machine by the dashboard): " if untrusted_source
            else "On this PC, as tgos status measured it here: ")
    text = head + "; ".join(parts) + "."
    if "attestation" in signals:
        if att.usable and att.current:
            text += (f" The verifier configured for TGOS ({att.verifier_name or 'unnamed'}), not one of the publisher's, checked this boot: "
                     f"{att.headline}.")
            statuses.append(att.status if att.status in ("pass", "warn", "fail") else "unknown")
        else:
            text += (" The checks above are this PC's own; this boot has no current attestation by the verifier configured for TGOS, "
                     "so nobody outside this PC has checked them.")
            statuses.append("unknown")
    if stale:
        text += " The snapshot may be out of date (see the source above); Refresh measures again."
    if platform.is_virtual:
        text += f" {'There are signs of' if platform.by_signs else 'This is'} a virtual machine: its TPM proves nothing about a physical PC."
    elif platform.is_virtual is None:
        text += " Whether this is a virtual machine is not known (VIRT-1)."
    status = min(statuses, key=lambda x: SEVERITY[x]) if statuses else "unknown"
    if status == "pass" and (platform.is_virtual is not False or untrusted_source or stale):
        status = "warn"          # green only for a known physical PC (KI-42), measured here as root, not stale
    return text, status, ids


def build_library(inp: Inputs, entries: list[dict], mode: str) -> tuple[LibraryView, dict[str, object]]:
    """The games of this user's libraries (Steam and the other launchers) that the list knows (tgos.games.match: the same rule as `tgos games`)."""
    lib = inp.library
    if lib is None:
        return LibraryView(message="Your game libraries were not read.", note=_games.promise_note(entries)), {}
    rep = _games.match(lib, entries, mode if mode in ("protected", "general", "unmarked") else None)
    n, other = rep.games_listed, len(rep.not_listed) + len(rep.unsure)
    if not rep.found and rep.unread:
        msg = "None of your game libraries could be read."
    elif not rep.found:
        msg = f"No game library was found for you. This page looks for: {_games.WHERE_IT_LOOKS}."
    elif not n + other:
        msg = "No games are installed yet." if not (rep.unread or lib.others_late) else "No games were found, but not everything could be read. A disk that isn't connected can be the reason."
    elif n:
        msg = f"{n} of the {n + other} games found on this PC " + ("is" if n == 1 else "are") + " on TGOS's list of games with an anti-cheat."
    elif rep.listed:
        msg = f"None of the {other} games found on this PC is on TGOS's list itself, but a way of playing one of them is."
    elif rep.unsure:
        msg = f"None of the {other} games found on this PC is on TGOS's list for sure; {len(rep.unsure)} of them may be."
    else:
        msg = f"None of the {other} games found on this PC is on TGOS's list of games with an anti-cheat."
    if n + other and rep.unread:
        msg += " Something couldn't be read, so games may be missing here: see below."
    view = LibraryView(True, rep.steam_found, msg, [m.id for m in rep.listed], n, list(rep.not_listed), list(rep.unsure), list(rep.problems), rep.note)
    return view, {m.id: m for m in rep.listed}


def build_games(inp: Inputs, local_by: dict[str, CheckRow], att: AttestationView, platform: PlatformView,
                mode: str = "unknown", stale: bool = False) -> GamesView:
    path = inp.games_path
    if inp.games is None:
        msg = inp.games_error or "Game list not installed."
        return GamesView(False, path, msg)
    g = inp.games
    if not isinstance(g, dict):
        return GamesView(False, path, "Game list is not a YAML mapping.")
    if g.get("schema") != GAMES_SCHEMA:
        return GamesView(False, path, f"Unsupported game list schema {g.get('schema')!r} (expected {GAMES_SCHEMA}).")
    problems: list[str] = []
    profiles: dict[str, dict] = {}
    for pid, p in (g.get("profiles") or {}).items():
        if not isinstance(p, dict) or not isinstance(p.get("checks"), list):
            problems.append(f"Profile {pid!r} has no list of checks; ignored.")
            continue
        profiles[str(pid)] = {"title": _str(p.get("title"), str(pid)), "checks": [str(c) for c in p["checks"]]}
    # only a CURRENT attestation counts here: usable, within its signed lifetime (PROTO-2), same boot and boot mode
    att_by = _by_id(att.checks) if (att.usable and att.current) else {}
    att_label = "attested by " + (att.verifier_name or "verifier") + (f", {att.verifier_mode} verifier" if att.verifier_mode else "") + \
        (", VIRTUAL TPM" if att.tpm_virtual else ", VIRTUAL MACHINE" if att.platform_virtual else "")
    items: list[GameView] = []
    games = g.get("games") or []
    if not isinstance(games, list):
        problems.append("'games' is not a list.")
        games = []
    for i, e in enumerate(games):
        if not isinstance(e, dict) or not e.get("id") or not e.get("title"):
            problems.append(f"Game entry #{i + 1} has no id/title; ignored.")
            continue
        prof = e.get("profile")
        ac = [str(a) for a in (e.get("anti_cheat") or [])] if isinstance(e.get("anti_cheat"), list) else []
        if prof in (None, "", "null"):
            plat = Readiness("no_profile", "No Linux platform requirement profile (no Linux anti-cheat path is known)",
                             "n/a", "local")
            attested = None
            ptitle = ""
        elif str(prof) not in profiles:
            plat = Readiness("unknown_profile", f"Unknown requirement profile {prof!r}", "unknown", "local")
            attested = None
            ptitle = str(prof)
        else:
            req = profiles[str(prof)]["checks"]
            ptitle = profiles[str(prof)]["title"]
            plat = readiness(req, local_by, "local")
            if stale:
                plat.label, plat.status = plat.label + WHEN, not_green(plat.status, stale)
            attested = readiness(req, att_by, "verifier", att_label) if att_by else None
        raw_status = _str(e.get("status"), "not_tested")
        kind, plabel = PUBLISHER_STATUS.get(raw_status, ("unknown", f"Unrecognized status {raw_status!r}"))
        if raw_status == "pending_publisher_authorization" and isinstance(e.get("steamos_only"), dict):
            plabel = PENDING_STEAMOS_ONLY
        srcs = [str(s) for s in e.get("sources") or []] if isinstance(e.get("sources"), list) else []
        items.append(GameView(
            id=str(e["id"]), title=str(e["title"]), publisher=_str(e.get("publisher")), anti_cheat=ac,
            anti_cheat_names=[ANTI_CHEAT_NAMES.get(a.lower(), a) for a in ac], profile=None if prof in (None, "", "null") else str(prof),
            profile_title=ptitle, platform=plat, attested=attested, publisher_status=raw_status,
            publisher_status_kind=kind, publisher_status_label=plabel, blocker=_str(e.get("blocker")),
            sources=srcs, last_reviewed=_str(e.get("last_reviewed")), virtual_platform=bool(platform.is_virtual), by_signs=platform.by_signs))
        a = _games.advice(e, mode if mode in ("protected", "general", "unmarked") else None)
        items[-1].advice_kind, items[-1].advice_headline, items[-1].advice = a.kind, a.headline, a.text
        for t in _games.trust_statements(e):
            text, st, ids = trust_on_this_pc(t.signals, local_by, att, platform, inp.status_source in UNTRUSTED_SOURCES, stale)
            meaning = _games.trust_meaning(t.kind, _str(e.get("publisher"))[:_games.MAX_TEXT], dashboard=True)
            items[-1].trust.append(TrustView(t.kind, t.label, t.signals, t.signal_names, t.said, t.by, t.date, t.source, meaning,
                                             text, st, ids))
    usable = [e for e in games if isinstance(e, dict) and e.get("id") and e.get("title")]
    library, found = build_library(inp, usable, mode)
    rank = {gid: i for i, gid in enumerate(library.installed)}
    for gv in items:
        gv.on_this_pc = gv.id in found
        gv.played_through = _games.in_quotes([found[gv.id].steam_name]) if gv.on_this_pc and found[gv.id].via else ""
        if gv.on_this_pc:
            m = found[gv.id]
            gv.installed_as, gv.whole, gv.advice = _games.installed_as(m), m.fully_installed, m.advice.text     # the advice knows how it was installed
    items.sort(key=lambda gv: (0, rank[gv.id]) if gv.on_this_pc else (1, 0))       # stable: the rest keep the list's order
    msg = f"{len(items)} games from {path}" if path else f"{len(items)} games"
    if inp.games_untrusted:
        msg += f" (UNTRUSTED: a list chosen with {inp.games_untrusted}, not the image's)"
    return GamesView(True, path, msg, profiles=profiles, items=items, problems=problems, library=library, untrusted=inp.games_untrusted)


UNTRUSTED_SOURCES = ("file", "testing")      # shown, but never as this machine's state; no privileged actions


def build_source(inp: Inputs, meta: dict, now: float) -> SourceView:
    labels = {
        # 'helper' only for /run/tgos/status.json owned by root and writable by nobody else (sources.read_root_json)
        "helper": "Root status helper (tgos-status.service, /run/tgos/status.json)",
        "pkexec": "pkexec tgos status --json (run as root after polkit authorization)",
        "file": "Status file given on the command line (not measured on this machine by the dashboard)",
        "testing": "UNTRUSTED test data from $TGOS_RUN_DIR (--testing-env-run-dir): not written by the root status "
                   "helper - anyone could have written it",
        "none": "No status data",
    }
    gen = meta.get("generated_at")
    gen = finite_number(gen)
    age = (now - gen) if gen is not None else None
    stale, reason = False, ""
    was = finite_number(meta.get("slept"))
    if inp.status_source in ROOTS:
        if meta.get("boot_id") and inp.local_boot_id and meta["boot_id"] != inp.local_boot_id:
            stale, reason = True, "The snapshot was taken during a different boot."
        elif was is not None and inp.slept is not None and inp.slept - was > 1:       # two readings of two clocks: a check that began before a sleep and ended after it is old too
            stale, reason = True, "The PC has slept since this measurement began."
        elif age is not None and age > STALE_AFTER_SECONDS:
            stale, reason = True, f"The snapshot is {fmt_age(age)} old; runtime values may have changed since."
        elif age is not None and age < -60:        # a wrong hardware clock was corrected after the snapshot (review ENV-2)
            stale, reason = True, "The clock was set back after the snapshot was taken, so its age is not known."
        elif gen is None and inp.status is not None:
            stale, reason = True, "The snapshot has no timestamp."
    host = {k: meta.get(k) for k in ("kernel_release", "os", "virtualization", "boot_id") if meta.get(k) is not None}
    return SourceView(inp.status_source, labels.get(inp.status_source, inp.status_source), inp.status_path, gen,
                      fmt_time(gen), age, stale, reason, inp.status_error, host)


def build_actions(inp: Inputs, mode: ModeView, silent: bool = False) -> list[ActionState]:
    cfg = inp.config
    tg = inp.tgos_command
    if inp.status_source in UNTRUSTED_SOURCES:
        why = ("Showing a status file, not this machine: privileged actions are disabled "
               "(start the dashboard without --status-file or --testing-env-run-dir).")
        return [ActionState("refresh", "Reload file", True, f"Re-read {inp.status_path}."),
                ActionState("attest", "Run attestation", False, why),
                ActionState("mode_protected", "Restart into Protected Gaming Mode", False, why),
                ActionState("mode_general", "Restart into General (developer) mode", False, why)]
    acts = [ActionState("refresh", "Refresh", True,
                        "Re-run the policy engine as root (tgos-status.service, or pkexec tgos status --json).",
                        refresh_command(tg, inp.status_unit))]
    if inp.attestation_untrusted:     # KI-98: like --status-file; Refresh only has root measure this machine again
        why = (f"Showing attestation data from {inp.attestation_untrusted} on the command line: attestation and the mode "
               "switches are disabled (start the dashboard without these options).")
        return acts + [ActionState("attest", "Run attestation", False, why),
                       ActionState("mode_protected", "Restart into Protected Gaming Mode", False, why),
                       ActionState("mode_general", "Restart into General (developer) mode", False, why)]
    from ..evidence import verifier_url_problem   # stdlib-only module (no GTK, no TPM tooling)
    transport = verifier_url_problem(cfg.verifier_url, cfg.allow_insecure_http) if cfg.verifier_url else None
    if not cfg.verifier_url:
        why = "; ".join(cfg.problems) if cfg.problems else f"No VERIFIER_URL configured in {cfg.path}."
        acts.append(ActionState("attest", "Run attestation", False, why))
    elif not cfg.verifier_public_key:
        acts.append(ActionState("attest", "Run attestation", False,
                                f"No VERIFIER_PUBLIC_KEY configured in {cfg.path}: results could not be authenticated "
                                "(they would never be shown as valid), so attestation is not offered."))
    elif transport:
        acts.append(ActionState("attest", "Run attestation", False, f"{transport} (configured in {cfg.path})."))
    else:
        acts.append(ActionState("attest", "Run attestation", True,
                                f"Attest this machine to {cfg.verifier_url} (configured in {cfg.path}; results "
                                "authenticated with the pinned verifier key).",
                                attest_command(tg, inp.attest_unit, cfg.verifier_url) or []))
    for target in ("protected", "general"):
        label = "Restart into Protected Gaming Mode" if target == "protected" else "Restart into General (developer) mode"
        enabled = mode.current != target
        reason = (f"Already running in {MODE_LABEL[target]} (measured)." if not enabled else
                  "Boots the General (developer) entry and restarts now; later boots do the same until the security chip (TPM) answers."
                  if target == "general" and silent else                            # KI-535
                  "Boots the General (developer) entry ONCE and restarts now; later boots return to Protected Gaming Mode."
                  if target == "general" else
                  "Clears any one-shot selection so the default entry (Protected Gaming Mode) boots, and restarts now.")
        acts.append(ActionState(f"mode_{target}", label, enabled, reason, mode_command(tg, target, inp.mode_helper)))
    return acts


GATING_TEXT = ("Counts in the 'EAC Linux v2 platform requirements' verdict (D-009): Epic's published list, plus the "
               "measured kernel command-line integrity (K-6) and, on TGOS Protected Gaming Mode boots, the runtime "
               "enforcement (PM-2) and the published kernel and initrd (K-10). A FAIL, UNKNOWN or missing result in "
               "any of them means NOT MET.")


def legend(gating: tuple[str, ...] = VERDICT_CHECKS) -> dict:
    return {
        "basis": [{"kind": k, "label": lbl, "text": txt} for (k, lbl, txt) in
                  (BASIS["measured"], BASIS["runtime"], BASIS["tpm"], BASIS["measured+runtime"],
                   BASIS["attester-reported"], BASIS["measured+attester-reported"])],
        "provenance": [{"kind": k, "label": v[0], "title": v[1], "text": v[2]} for k, v in PROVENANCE.items()],
        "gating": {"label": "COUNTS IN VERDICT", "checks": list(gating), "text": GATING_TEXT},
    }


def build_tpm(status: dict | None) -> TpmView:
    """The `tpm` block of `tgos status --json`. Every field is checked: a missing or odd block shows as not reported."""
    if not isinstance(status, dict):
        return TpmView()
    raw = status.get("tpm")
    if not isinstance(raw, dict):
        return TpmView(text="Not reported: this status was measured by a tgos that does not read the TPM's type.")
    if raw.get("read") is not True:
        err = raw.get("error") if isinstance(raw.get("error"), str) else ""
        return TpmView(text=_short_text("Not read" + (f": {err}" if err else ".")))
    notes = _notes(raw)
    text = raw.get("text") if isinstance(raw.get("text"), str) else ""
    fw = raw.get("firmware") if isinstance(raw.get("firmware"), str) else ""
    return TpmView(True, "warn" if any(n["level"] == "warn" for n in notes) else "info", _short_text(text or "a TPM 2.0"),
                   _short_text(fw, 40), notes)


def _notes(raw: dict) -> list[dict]:
    """The notes of a `tpm`, `board`, `secure_boot_certs` or `guards` block, each field checked."""
    notes = []
    for n in raw.get("notes") if isinstance(raw.get("notes"), list) else []:
        if isinstance(n, dict) and n.get("level") in ("warn", "info") and isinstance(n.get("text"), str):
            srcs = n.get("sources") if isinstance(n.get("sources"), list) else []
            srcs = [u for u in srcs if isinstance(u, str) and u.startswith("https://")][:4]
            # 1000: a note ends with "have the recovery key or passphrase ready first", which the longest must not lose (tests/test_passphrase_advice.py)
            notes.append({"id": _short_text(str(n.get("id") or ""), 40), "level": n["level"], "text": _short_text(n["text"], 1000),
                          "sources": srcs})
    return notes


def build_board(status: dict | None) -> BoardView:
    """The `board` block of `tgos status --json`. Every field is checked: a missing or odd block shows as not reported."""
    if not isinstance(status, dict):
        return BoardView()
    raw = status.get("board")
    if not isinstance(raw, dict):
        return BoardView(text="Not reported: this status was measured by a tgos that does not read the board.")
    if raw.get("read") is not True:
        err = raw.get("error") if isinstance(raw.get("error"), str) else ""
        return BoardView(text=_short_text("Not read" + (f": {err}" if err else ".")))
    notes = _notes(raw)
    text = raw.get("text") if isinstance(raw.get("text"), str) else ""
    dma = raw.get("dma_protection_text") if isinstance(raw.get("dma_protection_text"), str) else ""
    return BoardView(True, "warn" if any(n["level"] == "warn" for n in notes) else "info", _short_text(text or "a board"),
                     _short_text(dma), notes)


def build_secure_boot_certs(status: dict | None) -> SbCertsView:
    """The `secure_boot_certs` block of `tgos status --json`. Every field is checked: a missing or odd block shows as not reported. The
    lines are rebuilt from the certificates' ids and counts; of the block's own text they show only an error text, shortened."""
    if not isinstance(status, dict):
        return SbCertsView()
    raw = status.get("secure_boot_certs")
    if not isinstance(raw, dict):
        return SbCertsView(text="Not reported: this status was measured by a tgos that does not read the Secure Boot certificates.")
    if raw.get("read") is not True:
        err = raw.get("error") if isinstance(raw.get("error"), str) else ""
        return SbCertsView(text=_short_text("Not read" + (f": {err}" if err else ".")))
    lines = []
    for store in ("kek", "db"):
        ids = raw.get(store) if isinstance(raw.get(store), list) else []
        other = raw.get(f"{store}_other")
        error = raw.get(f"{store}_error") if isinstance(raw.get(f"{store}_error"), str) else ""
        lines.append(f"{store.upper() if store == 'kek' else store}: " + _short_text(sb_store_line(
            [i for i in SB_CERT_IDS if i in ids], other if type(other) is int and 0 <= other < 100000 else 0, error)))
    if raw.get("dbx_checked") is True:
        lines.append("dbx: " + _short_text(_sb_dbx_line(raw)))
    notes = _notes(raw)
    text = raw.get("text") if isinstance(raw.get("text"), str) else ""
    return SbCertsView(True, "warn" if any(n["level"] == "warn" for n in notes) else "info",
                       _short_text(text or "Secure Boot certificates"), lines, notes)


def build_guards(status: dict | None) -> list[dict]:
    """The notes of the `guards` block of `tgos status --json`; a missing or odd block has none."""
    raw = status.get("guards") if isinstance(status, dict) else None
    return _notes(raw) if isinstance(raw, dict) else []


def _sb_dbx_line(raw: dict) -> str:
    """The dbx line of a `secure_boot_certs` block, rebuilt from its fields: the missing counts only for dates and up to the counts of
    Microsoft's list (tgos.status.dbxlist), the certificates only by id. A status compared with another list than this dashboard's, or a
    count that does not fit, makes the line say so."""
    error = raw.get("dbx_error") if isinstance(raw.get("dbx_error"), str) else ""
    if error:
        return sb_dbx_line({}, 0, [], 0, error)
    if raw.get("dbx_list_date") != DBX_LIST_DATE or raw.get("dbx_known") != SB_DBX_KNOWN:
        return "not shown: the status was compared with another list of Microsoft's than this dashboard has"
    missing, optional = raw.get("dbx_missing"), raw.get("dbx_optional")
    if not isinstance(missing, dict) or not all(
            isinstance(d, str) and d in DBX_X64 and type(n) is int and 0 < n <= len(DBX_X64[d]) for d, n in missing.items()) \
            or type(optional) is not int or not 0 <= optional <= SB_DBX_OPTIONAL_KNOWN:
        return "not shown: the status has odd counts of revocations"
    revoked = raw.get("dbx_revoked") if isinstance(raw.get("dbx_revoked"), list) else []
    other = raw.get("dbx_other")
    return sb_dbx_line(missing, optional, [i for i in SB_CERT_IDS if i in revoked],
                       other if type(other) is int and 0 <= other < 100000 else 0, "")


def _short_text(text: str, limit: int = 300) -> str:
    text = "".join(ch for ch in text if ch.isprintable())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def build_model(inp: Inputs) -> DashboardModel:
    now = time.time() if inp.now is None else inp.now
    notices: list[Notice] = []
    status = inp.status if isinstance(inp.status, dict) else None
    if inp.status is not None and status is None:
        notices.append(Notice("error", "Status data is not a JSON object; ignored."))
    meta = status.get("meta") if status and isinstance(status.get("meta"), dict) else {}
    present = [str(c["id"]) for c in (status.get("checks") if status and isinstance(status.get("checks"), list) else [])
               if isinstance(c, dict) and c.get("id")]
    gating = verdict_check_ids(present)            # D-009: the policy's own verdict set (tgos.policy.checks)
    rows = check_rows(status.get("checks"), "local", notices, gating) if status else []
    by = _by_id(rows)
    if inp.status_refused:                         # PROTO-3: a status file root did not write is never shown
        notices.append(Notice("error", inp.status_refused, "refused"))
    if status is None:
        notices.append(Notice("warning", inp.status_error or "No platform status yet. Use Refresh to measure this machine "
                                                            "(the policy engine runs as root via tgos-status.service or pkexec).",
                              "unreadable" if inp.status_error else "no_status"))
    elif inp.status_error:
        notices.append(Notice("warning", inp.status_error))
    notices.extend(Notice("warning", n) for n in inp.source_notes)
    if inp.status_source == "testing" and status is not None:
        notices.append(Notice("error", "UNTRUSTED TEST DATA: this status was read from $TGOS_RUN_DIR "
                                       "(--testing-env-run-dir), not from the root status helper. It is not this "
                                       "machine's verified state."))
    if inp.games_untrusted and inp.games is not None:
        notices.append(Notice("error", f"UNTRUSTED TEST DATA: the game list comes from {inp.games_untrusted}, not from the image. "
                                       "Its requirement profiles say which checks a game needs, so a list that names none "
                                       "would show every game as satisfied. Do not rely on the Games page."))
    if untrusted_attestation(inp):
        notices.append(Notice("error", f"UNTRUSTED TEST DATA: the attestation result or verifier key was named with "
                                       f"{untrusted_attestation(inp)}. Files that the user chose are never used as this "
                                       "machine's attestation."))
    if meta.get("error"):
        notices.append(Notice("error", f"The last check broke off: {meta['error']}", "broken"))
    if status and inp.without_password in (accounts.ADMIN, accounts.ROOT):
        title, do = accounts.ADVICE[inp.without_password]
        notices.append(Notice("warning", f"{title}. {accounts.MEANS} {do} Then use Refresh.".replace("`", ""), f"account {inp.without_password}"))
    platform = build_platform(by, meta)
    mode = build_mode(by) if status else ModeView("unknown", MODE_LABEL["unknown"], "unknown", "No status data.",
                                                  MODE_EXPLANATION["unknown"])
    mode.not_recorded = mode.current == "general" and meta.get("last_protected_start_not_recorded") is True
    source = build_source(inp, meta, now)
    verdict = build_verdict(status, by, platform, gating, untrusted_source=inp.status_source == "testing", stale=source.stale)
    if source.stale:
        notices.append(Notice("warning", f"Status snapshot may be out of date: {source.stale_reason} Use Refresh.", "stale"))
        mode.status = not_green(mode.status, True)
    att = build_attestation(inp.attestation, inp, mode.current, meta, now)
    if not att.not_set_up:
        plain.with_a_remote_check(rows)
        plain.with_a_remote_check(att.checks)
    att_tile = Tile("attestation", "Remote attestation", att.status, "NOT SET UP" if att.not_set_up else STATUS_LABEL[att.status], att.headline,
                    att.freshness_text, [], [Badge("tpm", "TPM", BASIS["tpm"][2])] if att.usable else [], "verifier",
                    att.tpm_virtual or att.platform_virtual is True)
    mode_tile = Tile("boot_mode", "Boot mode", mode.status if status else "unknown",
                     STATUS_LABEL[mode.status if status else "unknown"], mode.label, mode.detail, ["PM-1"],
                     [Badge("measured", "MEASURED", BASIS["measured"][2])] if "PM-1" in by else [], "local")
    tiles = build_tiles(by, platform, source.stale) if status else []
    summary = ([mode_tile] + tiles + [att_tile]) if status else [att_tile]
    if inp.config.problems:
        notices.extend(Notice("warning", p) for p in inp.config.problems)
    games = build_games(inp, by, att, platform, mode.current, source.stale)
    return DashboardModel(
        format=MODEL_FORMAT, generated_at=now, source=source, platform=platform, verdict=verdict, mode=mode,
        summary=summary, groups=build_groups(rows), problems=build_problems(rows), attestation=att, games=games,
        actions=build_actions(inp, mode, "TPM-1" in by and policy_checks.REMEDIATION["tpm_silent"] in by["TPM-1"].remediation), notices=notices, legend=legend(gating), tpm=build_tpm(status),
        board=build_board(status), secure_boot_certs=build_secure_boot_certs(status), guards=build_guards(status))
