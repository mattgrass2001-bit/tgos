# Example: a game server that knows which PC answered

Two small programs that show both sides of [one PC, one player](../../docs/one-pc-one-player.md): [server.py](server.py) is a game server, [player.py](player.py) a "game" that sends moves.
A player may play once the PC at the other end of that very connection has proved how it started, and only for as long as it keeps proving it.
The rules are in [`tgos.session`](../../src/tgos/session.py); [tls.py](tls.py) is the connection, with OpenSSL's exporter.

It is an example, not a product: the server believes the player's name, and one thread serves one player.

## Try it on one PC

You need this repository, Python 3.13 with `cryptography` and `PyYAML`, OpenSSL 3, and TGOS on the PC that plays. **[UNTESTED]** on a real PC so far; with simulated PCs the tests run exactly these programs
([tests/test_player_session.py](../../tests/test_player_session.py)). The name of the server's certificate is `127.0.0.1` here.

```sh
export PYTHONPATH=src
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 -subj /CN=game -addext subjectAltName=IP:127.0.0.1 -keyout key.pem -out cert.pem

# 1. The verifier, as root (see docs/build-and-test.md for the lists of TPM makers' certificates it needs)
sudo tgos verifier --trust-physical-dir data/tpm-roots/physical --physical-intermediates-dir data/tpm-roots/intermediates
KEY=$(curl -s http://127.0.0.1:8080/v1/verifier | jq -r .public_key)

# 2. The game server
python3 examples/player-session/server.py --port 7777 --certificate cert.pem --key key.pem --verifier-key "$KEY" --ask-every 20

# 3. The player
python3 examples/player-session/player.py --server 127.0.0.1:7777 --trust cert.pem --account anna \
    --answer-with "sudo tgos session --verifier http://127.0.0.1:8080 --verifier-key $KEY"
```

In a virtual machine the server ends the game, because a virtual TPM proves nothing about a PC. `--lab` accepts one, for trying this out only.

## What goes over the connection

One line of JSON for each message.

| From | Message | |
|---|---|---|
| player | `{"login": "anna"}` | a real server checks who this is |
| server | `{"question": {"nonce": base64, "sequence": 1}}` | at the start and again during play |
| player | `{"answer": the signed result}` | from `tgos session` |
| server | `{"welcome": "anna"}` | from now on moves count |
| player, server | `{"move": 1}`, `{"moved": 1}` | the game |
| server | `{"end": "why"}` | and the server closes the connection |
