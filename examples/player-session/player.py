#!/usr/bin/env python3
"""The player's side of the example: a "game" that connects to the server, hands the server's questions to `tgos session` together with the
exported value of its own connection, and plays on while the PC answers. See README.md in this folder."""
from __future__ import annotations

import argparse
import base64
import contextlib
import json
import queue
import shlex
import socket
import subprocess
import threading
import time

import tls


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server", required=True, metavar="HOST:PORT")
    p.add_argument("--trust", required=True, help="the certificate, or its issuer's, that the server must show (PEM)")
    p.add_argument("--name", help="the name in the server's certificate, when it is not HOST")
    p.add_argument("--account", required=True)
    p.add_argument("--answer-with", required=True, metavar="COMMAND",
                   help="as 'sudo tgos session --verifier https://verifier.example --verifier-key KEY'")
    p.add_argument("--moves", type=int, default=0, help="leave after that many moves (default: play on)")
    args = p.parse_args()
    host, port = args.server.rsplit(":", 1)
    connection = tls.Connection(socket.create_connection((host, int(port)), timeout=tls.PATIENCE), trust=args.trust, host=args.name or host)
    tgos = subprocess.Popen(shlex.split(args.answer_with), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    answers: queue.SimpleQueue = queue.SimpleQueue()
    threading.Thread(target=lambda: [answers.put(json.loads(line)) for line in tgos.stdout], daemon=True).start()
    question, playing, moves, again = None, False, 0, None

    def ask() -> None:
        nonce = base64.b64decode(question["nonce"])
        tgos.stdin.write(json.dumps({"nonce": question["nonce"], "sequence": question["sequence"], "account": args.account,
                                     "exported": base64.b64encode(connection.export(nonce)).decode()}) + "\n")
        tgos.stdin.flush()

    try:
        connection.send(json.dumps({"login": args.account}))
        while True:
            line = connection.receive(0.2)
            message = json.loads(line) if line else {}
            if "question" in message:
                question = message["question"]
                ask()
            elif "welcome" in message:
                playing = True
                print("the server lets us play", flush=True)
            elif "moved" in message:
                moves += 1
                if moves == args.moves:
                    print(f"played {moves} moves", flush=True)
                    return 0
            elif "end" in message:
                print(f"the server ended the game after {moves} moves: {message['end']}", flush=True)
                return 1
            while not answers.empty():
                reply = answers.get()
                if "answer" in reply:
                    connection.send(json.dumps({"answer": reply["answer"]}))
                else:                               # the verifier may be back in a moment, and the question stays open until the server ends it
                    print(f"no proof: {reply['error']}", flush=True)
                    again = time.monotonic() + 2
            if again is not None and time.monotonic() > again:
                again = None
                ask()
            if playing and not line:
                connection.send(json.dumps({"move": moves + 1}))
    except BrokenPipeError:
        print("the program that answers has ended", flush=True)
        return 1
    finally:
        connection.close()
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):       # it ends when its input ends, once its last request to the verifier is over
            tgos.stdin.close()
            tgos.wait(timeout=30)


if __name__ == "__main__":
    raise SystemExit(main())
