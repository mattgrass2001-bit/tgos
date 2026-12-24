"""Presses buttons in Heroic's own window, as a player does: heroic-press.py TITLE...   LAB ONLY.

Heroic is made of web pages. Started with --remote-debugging-port=9333 it takes orders over a websocket (Chrome's DevTools protocol), and a button is found by the title that Heroic
gives it, for example "Play Now (My game)" or "Playing (Stop) (My game)". A game that was never in the window's visible part has no button yet, so the list is scrolled
until it is there. Waits 30 s for each, at most."""
import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.request

PRESS = "(t => { const b = [...document.querySelectorAll('button, [role=button]')].find(x => [x.title, x.ariaLabel, x.textContent.trim()].includes(t)); b?.click(); if (!b) document.querySelector('[data-invisible]')?.scrollIntoView(); return Boolean(b) })(%s)"


class Page:
    def __init__(self, port: int = 9333):
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=10) as r:
            path = next(x for x in json.load(r) if x["type"] == "page")["webSocketDebuggerUrl"].split(str(port), 1)[1]
        self.s = socket.create_connection(("127.0.0.1", port), 30)
        self.s.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                       f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\n\r\n".encode())
        self.f = self.s.makefile("rb")
        while self.f.readline().strip():
            pass

    def js(self, text: str) -> object:
        data = json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": text, "returnByValue": True}}).encode()
        size = bytes([0x80 | len(data)]) if len(data) < 126 else b"\xfe" + struct.pack(">H", len(data))
        self.s.sendall(b"\x81" + size + bytes(4) + data)                 # masked with zeros
        while True:
            n = self.f.read(2)[1]
            n = struct.unpack(">H", self.f.read(2))[0] if n == 126 else struct.unpack(">Q", self.f.read(8))[0] if n == 127 else n
            said = json.loads(self.f.read(n))
            if said.get("id") == 1:
                return said["result"]["result"].get("value")


for title in sys.argv[1:]:
    end = time.time() + 30
    while True:
        try:
            if Page().js(PRESS % json.dumps(title)):
                print("pressed:", title)
                break
        except (OSError, StopIteration):                                  # its window is not there yet
            pass
        if time.time() > end:
            sys.exit(f"no such button: {title}")
        time.sleep(0.5)
