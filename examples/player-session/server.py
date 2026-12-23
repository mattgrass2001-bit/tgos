#!/usr/bin/env python3
"""The game server of the example: a player may play once the PC at the other end of this very connection has proved how it started, and
for as long as that PC keeps proving it. See README.md in this folder and docs/one-pc-one-player.md."""
from __future__ import annotations

import argparse
import itertools
import json
import queue
import socket
import threading

import tls
from tgos.evidence import strict_json_loads
from tgos.session import PlayerSessions, strict_rules


def lab_rules(result: dict) -> list[str]:
    """FOR TRYING THIS OUT IN VIRTUAL MACHINES ONLY. A virtual TPM proves nothing about a PC (docs/threat-model.md)."""
    state = result["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
    protected = [c["status"] for c in result["checks"] if c["id"] == "PM-1"]
    return ([] if state in ("met", "met_on_virtual_tpm") else [f"the platform requirements are {state}"]) + (
        [] if protected == ["pass"] else ["the PC did not start in Protected Gaming Mode"])


class Server:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.sessions = PlayerSessions(args.verifier_key, lab_rules if args.lab else strict_rules(args.min_release), args.answer_within,
                                       args.ask_every)
        self.outbox: dict[int, queue.SimpleQueue] = {}      # by connection: what its thread sends next

    def run(self) -> None:
        threading.Thread(target=self.watch, daemon=True).start()
        with socket.create_server((self.args.host, self.args.port), family=socket.AF_INET) as listener:
            print(f"listening on port {listener.getsockname()[1]}", flush=True)
            for number in itertools.count(1):
                sock, _ = listener.accept()
                threading.Thread(target=self.serve, args=(number, sock), daemon=True).start()

    def watch(self) -> None:
        """Once in a while: ask again, and end the connections whose answer has not come."""
        while True:
            ask, end = self.sessions.tick()
            for number, question in ask:
                self.post(number, {"question": question})
            self.end(end)
            threading.Event().wait(0.2)

    def post(self, number: int, message: dict) -> None:
        box = self.outbox.get(number)
        if box is not None:
            box.put(message)

    def end(self, connections: list[tuple[int, str]]) -> None:
        for number, why in connections:
            self.post(number, {"end": why})

    def serve(self, number: int, sock: socket.socket) -> None:
        connection = None
        box = self.outbox[number] = queue.SimpleQueue()
        try:
            connection = tls.Connection(sock, certificate=self.args.certificate, key=self.args.key)
            # A real server checks here who the player is. The example takes the name as given.
            hello = connection.receive(tls.PATIENCE)
            account = strict_json_loads(hello or b"{}")["login"]
            if not (isinstance(account, str) and account.isprintable()):
                raise ValueError("the login is no name")
            print(f"{number} {account}: connected", flush=True)
            box.put({"question": self.sessions.open(number, account, connection.export)})
            while True:
                while not box.empty():
                    message = box.get()
                    connection.send(json.dumps(message))
                    if "end" in message:
                        print(f"{number} {account}: ended: {message['end']}", flush=True)
                        return
                line = connection.receive(0.1)
                if line is None:
                    continue
                message = strict_json_loads(line)
                if "answer" in message:
                    ends = self.sessions.answer(number, message["answer"])
                    self.end(ends)
                    if number not in dict(ends):
                        print(f"{number} {account}: the PC has proved itself", flush=True)
                        box.put({"welcome": account})
                elif "move" in message:             # everything that belongs to the game goes over this connection
                    box.put({"moved": message["move"]} if self.sessions.may_play(number) else {"refused": "prove your PC first"})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"{number}: gone: {exc or type(exc).__name__}", flush=True)
        finally:
            self.sessions.close(number)
            del self.outbox[number]
            if connection is not None:
                connection.close()
            sock.close()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--certificate", required=True, help="this server's certificate (PEM)")
    p.add_argument("--key", required=True, help="its private key (PEM)")
    p.add_argument("--verifier-key", required=True, help="the public key of the verifier whose results count (base64)")
    p.add_argument("--min-release", help="the oldest TGOS release that may play, as 0.1.9")
    p.add_argument("--ask-every", type=float, default=300, help="seconds between two questions")
    p.add_argument("--answer-within", type=float, default=60, help="seconds a PC has for an answer")
    p.add_argument("--lab", action="store_true", help="accept a virtual TPM: for trying this out in virtual machines ONLY, it proves nothing")
    args = p.parse_args()
    try:
        server = Server(args)
    except ValueError as exc:
        p.error(str(exc))
    server.run()


if __name__ == "__main__":
    main()
