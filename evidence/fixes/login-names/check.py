#!/usr/bin/python3
"""Asks Anaconda itself which login names it takes, before and after TGOS's folders are there (E-872, KI-510).

    podman run --rm -i --network=none -v ./image/installer/product/usr/share/anaconda/tgos-taken-names.txt:/tmp/names:ro FEDORA-WITH-ANACONDA python3 -I - < evidence/fixes/login-names/check.py
"""
import inspect
import os

from pyanaconda.core import users

names = open("/tmp/names").read().split()
takes = lambda many: [n for n in many if users.check_username(n)[0]]  # noqa: E731
print("Anaconda's check asks for the folders of /:", 'os.listdir("/")' in inspect.getsource(users.check_username))
print(f"without the folders it takes {len(takes(names))} of the {len(names)} names that the image already has: {' '.join(takes(names))}")
for name in names:
    os.makedirs(f"/{name}", exist_ok=True)
print(f"with them it takes {len(takes(names))}")
for name in ("power", "video", "anna", "matthew", "power2"):
    print(f"{name}:", users.check_username(name))
