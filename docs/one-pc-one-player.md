# One PC, one player: tying a proof to a player's connection

This page is for makers of games and anti-cheats. It says how a game server can tell that the PC which proved its state is the one at the
other end of the player's connection, what a maker has to do for it, and what no such proof can show.
The decision is [D-350](decisions.md#d-350), a working example of both sides is in [examples/player-session](../examples/player-session/README.md).

**State:** for the version after 0.1.10. **[IMPLEMENTED]**, and shown at the levels UNIT and VIRTUAL ([what the levels mean](status.md#verification-levels)): with whole simulated PCs ([E-680](../evidence/player-session/README.md)) and with two virtual
PCs (E-681), each with a TPM in software. Never with a physical TPM. No game and no anti-cheat uses it.

## Who runs what

| Part | Where | |
|---|---|---|
| `tgos session` | on the player's PC, started by a program of the anti-cheat's maker | Answers a question with a proof. **It needs root**, because it reads the TPM and the logs of the start. A game from Steam, and an anti-cheat inside it, run without root, so the maker needs a small part of its own that is installed with root's rights and starts it. TGOS has no service for this on purpose (below). |
| The verifier | at the maker | Judges the proof and signs the result. TGOS has a development verifier, `tgos verifier`, and its results call it that. It serves 16 connections and judges 2 proofs at once unless told otherwise ([its limits](attestation-protocol.md#21-limits)): enough to try this out, not for a game's players. |
| The game server | at the maker | Asks the questions, compares the answers and decides who plays. TGOS has the rules for it as a class in Python, and an example. |

## The gap

A signed result says: *a* PC with this TPM started in this way. It does not say *which* PC the player sits at. A cheater with two PCs can use that.
One is clean. The other has its protections off, and the game and the cheat run there. The game server asks the second PC for a proof, the second PC
hands the question to the clean one, and the clean one answers truthfully. We tried it with two simulated PCs: the answer passed
`tgos verify-result --challenge`, which is what TGOS offered a game server until now ([E-680](../evidence/player-session/README.md)).
The case is known since 2008 as the cuckoo attack ([Parno](https://www.usenix.org/legacy/event/hotsec08/tech/full_papers/parno/parno_html/)), and every
proof by a TPM has it, on Windows too.

## What a game server does

1. **Take the proof over the player's own TLS 1.3 connection**, after the login and before the first move.
2. **Send a question:** 32 new random bytes (the nonce) and the number of the question.
3. **Compute, at the server's end of this connection, what the answer must be tied to** (below), and let the player play only when the signed
   result carries exactly that and meets your rules.
4. **Ask again during play**, every few minutes and with a new nonce. End the game when no good answer comes in time.
5. **Let one TPM carry one account at a time.** When it proves itself for another account, end the first one's connections.
6. **Count nothing of a player whose connection has not proved itself or has ended**, whichever way it comes in. If the game's own traffic does not
   run over this connection (UDP as a rule), take its keys from this connection, with an exporter label of their own, and stop them with it.

[`tgos.session.PlayerSessions`](../src/tgos/session.py) does 2 to 5 in some 150 lines of Python, and is meant to be read as much as to be used.

**How often to ask decides how long a helper has to stay.** `PlayerSessions` asks again after 240 to 360 seconds and waits 60 seconds for the answer, unless you say otherwise (`ask_every`, `answer_within`). So one good answer
is worth up to 420 seconds of play (and the time that your own rules take, up to `answer_within` more), and a match shorter than seven minutes may need no second one. For short matches ask before each (`ask_now`), and start it when the new answer has been
accepted: until then `may_play` still speaks of the older one. Or ask more often. If you ask only between rounds, a helper may be away
during the rounds.

## How the proof is tied

Both ends of a TLS 1.3 connection can export the same secret value ([RFC 9846 section 7.5](https://www.rfc-editor.org/rfc/rfc9846.html#section-7.5)), and no other
connection has it. Each side takes it from its own end. It is never sent.

```
exported = TLS-Exporter("EXPERIMENTAL-tgos-session-v1", context = nonce, 32 bytes)
binding  = SHA-256("tgos-session-binding-v1" || 00 || LV(nonce) || LV(exported) || LV(account) || sequence)
```

`LV(x)` is `x` behind its length as two bytes. `account` is the player's number or name at the game, as UTF-8, 1 to 256 bytes. Both sides must use the very same bytes, so a number is better than a name that can be
written in two ways. `sequence` is the number of the question as four bytes, starting with 1. All numbers are big-endian.

| Test vector | |
|---|---|
| `nonce` | bytes `00` to `1f` |
| `exported` | bytes `20` to `3f` |
| `account` | `Zoë` (4 bytes: `5a 6f c3 ab`) |
| `sequence` | 7 |
| `binding` | `153d798df3a5073bbacbeb7a66b6b9fbdcddb5c29538b8286daed81f8cbe3ecd` |

On the PC, the maker's part starts `tgos session` as root once, and writes one line of JSON of at most 4,096 bytes for each question. The nonce and the exported value are in base64. It gets one line back for each. With the values above:

```
tgos session --verifier https://verifier.example --verifier-key <the verifier's public key, base64>
{"nonce": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=", "exported": "ICEiIyQlJicoKSorLC0uLzAxMjM0NTY3ODk6Ozw9Pj8=", "account": "Zoë", "sequence": 7}
{"sequence": 7, "answer": {"result": {"session_binding": "FT15jfOlBzu6y+t6Zra5+9zdtcKVOLgoba7YH4y+Ps0=", ...}, "signature": "...", "verifier_public_key": "..."}}
```

`answer` is the signed result, which the player's PC sends to the game server as it is; how its signature is checked is in [attestation-protocol.md §5.2](attestation-protocol.md#52-response--the-signed-attestation-result). If there is none, the line has
`error` with the reason in its place. The agent gives the binding to the verifier in a field of its own (`session_binding`), and the TPM signs it under a label of its own
([attestation-protocol.md §7c](attestation-protocol.md#7c-tied-to-a-players-connection)). So an answer to `tgos attest --challenge` never counts for
a connection, whatever version of TGOS gave it. The verifier learns neither the account nor anything about the connection.

Each answer is a whole new proof: a new quote, new logs, a new judgment. The keys stay prepared between two questions, also while the verifier is away, so the TPM makes no new attestation key during play (it takes in three small keys of the verifier for each answer, and keeps none) unless the TPM or a tool for it failed, or the verifier refused the certificate of the TPM's maker.
`tgos session` gives up a verifier that is silent for 20 seconds, so within 60 seconds there is time to try the same question again.

## What this stops, and what it does not

| Who does what | |
|---|---|
| A saved result, or another player's, is handed in | **Stopped.** It carries another nonce. |
| A clean PC is asked over the network: its player visits a server that passes the real server's question on | **Stopped.** The clean PC answers for its own connection, which is another one. |
| A web page or a program without administrator rights on a clean PC asks for a proof | **Stopped**, as long as the maker's own part with root's rights does not answer it: nothing else on the PC does. |
| The owner of a clean PC helps at the login only, and then turns it off or restarts it, or plays your game on it with an account of their own | **Ends** at the next question, which is up to 420 seconds later (above). A restart shows even when the PC comes back clean. |
| One clean PC helps many players at once | **One at a time**, for each maker with one table and one verifier's keys (below). |
| The owner of a clean PC helps one other player for the whole match | **Not stopped.** An administrator can let that PC's TPM answer for any connection. Nothing TGOS measures today tells this from a game, and a list of the programs that ran could not either: passing a line of text on takes no special program. |
| A program with administrator rights does the same on a PC whose owner does not know it | **Not stopped**, and the owner's TPM is the one you see. |
| The game and the anti-cheat run on the clean PC, but the connection's keys are copied to another PC | **Not stopped by the proof.** The anti-cheat has to protect the memory with these keys from the PC's administrator, as it protects the game's. |
| The game runs on the clean PC, a second PC watches the picture and moves the mouse through a small USB device | **Not stopped, and every proof is true.** The same holds for Windows and for consoles. Makers answer it by judging how somebody plays. |
| A loose TPM chip is fed with the measurements of a clean start | **Not stopped here**: such a chip counts as one more clean PC ([threat-model.md §4.2](threat-model.md#42-tpm--the-ekak-identity)). A rule that takes only the TPMs inside processors makes it harder (below). |

In short: this ends the helper whose player only visits another server, the helper who has left, and the one clean PC for many players at once. What is left costs a cheater one more genuine PC or TPM that can be reached for as long as the
game lasts and carries one account at a time with you, and it can be banned together with the account. Its owner can go on using it: a proof takes a moment every few minutes.

**The answer's time is no test.** A PC in the same network that passes a question on added 1.5 ms in a test of [MITRE](https://www.mitre.org/sites/default/files/pdf/11_4921.pdf), while the same
signature takes one TPM 48 ms and another 680 ms ([ten TPMs compared](https://stiankri.substack.com/p/tpm-performance)). A time limit shows that the answer is new, never that the TPM is near.

## What else a maker has to do

- **Where TLS ends.** If a load balancer ends TLS, the server behind it does not see the player's connection. Pass TCP through (layer 4), or let the balancer compute the
  exported value and send it in a header, as [RFC 9729 section 6.2](https://www.rfc-editor.org/rfc/rfc9729.html#section-6.2) does. Then the balancer must delete that header from what
  players send, and the server must take it from the balancer only.
- **No resumption and no early data.** Every connection is new and proves itself. Do not send session tickets.
- **The part on the PC that asks is yours**, and it has root's rights: look at it as closely as at a driver. It takes the exported value and the account from the game's own connection and login, never from the question, and answers no other
  program. TGOS opens no service that any program could ask for a proof: a harmful one could then lend an honest player's PC to somebody else.
- **One verifier, or several with the same two keys**, both in its state directory. A TPM's name in a result (`subject.ek_pseudonym`) and the mark of its start (`quote.counters_tag`) are made with `ek-pseudonym.key`. Two verifiers with two such keys
  give one PC two names: it can then carry two players, and a ban at one does not count at the other. `verifier-ed25519.pem` signs the results, and `PlayerSessions` takes the results of one such key. Give all of them the same two files
  before the first start, and keep a copy: with `ek-pseudonym.key` you lose every ban.
- **One table for all servers of the game**, written only by your own service. `PlayerSessions` is the table of one process and is gone when that ends. With one table in each of two servers, one PC carries a player on each: put the class, or your own
  form of it with a database, into one service that all your servers ask. A server that somebody else runs gets a yes or a no. Otherwise its operator could end your players' games.
- **Connections that have not proved themselves yet** cost you memory and time. Limit how many there are, in all and for each address, as for any login. `PlayerSessions` ends each after the time for an answer, but does not count them.
- **Bans.** Keep the TPM's name with the account and ban both. Let a ban end some day and let people object: a PC gets sold, a family shares one, and a program may have used it without its owner's knowledge.
  Never ban for a result that was made for another connection: it may be the proof of somebody who was used. `PlayerSessions` shows such a result to no rule.
- **Count over time.** One TPM with fifty accounts in a month is a helper for hire, although never two of them play at once.
- **An outage of the verifier.** Find out by asking the verifier yourself, never by believing a player's PC, or everybody will say so. Give those who have already proved themselves more time
  (`give_time`), up to a limit, and let nobody new in. A PC may try the same question again until its time is up.
- **Sleep.** A PC that slept behind a living connection looks like one that restarted. A new connection and a new proof mend it.
- **The reasons** that `PlayerSessions` gives are for your log. None of them is a proof of cheating, and they can hold the text of an error in your own rules. A player needs other words, as the example's server has them.
- **The rules are yours.** `strict_rules()` is where to start: the verdict `met` on a physical TPM, a key that this TPM certified ([D-365](decisions.md#d-365)) and [TGOS baseline 1](attestation-protocol.md#52-response--the-signed-attestation-result), a fixed list of protections that a PC must have started with. You hand it to `PlayerSessions` yourself. It takes
  the oldest release you accept (`min_release`) and further checks (`require_pass`), which are off unless you name them. A maker who wants only TPMs inside processors
  can look at `platform.tpm_manufacturer`, which the TPM's certificate proves; that also refuses honest PCs with a separate chip. Rules that fail with an error let nobody play.

## Which libraries have the exporter

Read in their documentation or source on 2026-12-23. We tried OpenSSL only.

| Library | |
|---|---|
| OpenSSL, BoringSSL | `SSL_export_keying_material` |
| GnuTLS, rustls, Go | `gnutls_prf_rfc5705`, `export_keying_material`, `ConnectionState.ExportKeyingMaterial` |
| Windows Schannel | since Windows 10 (`SECPKG_ATTR_KEYING_MATERIAL`). **Not in Wine or Proton**, whose Schannel offers TLS 1.2 at most and no exporter (read in the source, not run): a Windows game there needs a TLS library of its own |
| MsQuic | [`ConnectionExportKeyingMaterial`](https://github.com/microsoft/msquic/blob/main/docs/api/ConnectionExportKeyingMaterial.md), a preview. A server without resumption tickets frees what it needs "shortly after the handshake completes", so a question during play is likely to get `QUIC_STATUS_INVALID_STATE` there |
| Java, Python | Java since 25; Python's `ssl` no (the example calls OpenSSL) |
| Load balancers | OpenResty can compute it; stock nginx and Envoy have nothing for it |

Not every game's traffic is TLS. Steam's sockets, for example, have no exporter. Then the login needs a TLS connection beside it, whose exporter gives the game traffic its key.

## How this compares

The IETF's working group on attested TLS ([SEAT](https://datatracker.ietf.org/wg/seat/about/)) has no finished protocol yet. Its draft on
[use cases](https://www.ietf.org/archive/id/draft-ietf-seat-use-cases-02.txt) says the same limit in other words: "Merely including the correct connection binder as a challenge value does not establish this
association." The [proposed protocol](https://www.ietf.org/archive/id/draft-fossati-seat-expat-05.txt) also ties the evidence to an exporter with a new context for each request, and forbids resumption and early data. We found no game maker who publishes
whether, or how, a proof is tied to a player's connection. That does not show that nobody does it.

## What was shown, and what was not

All on 2026-12-23.

- **With two virtual PCs** (VIRTUAL, [E-681](../evidence/player-session/two-virtual-pcs.txt)), one of them with Secure Boot off: the clean one's answer to the other's challenge passes `tgos verify-result`; the other PC does not play with its own proof, nor with one that the clean PC made for another connection; one clean PC carries one account;
  and a restart of the clean PC, or its silence, ends the other's game. The helper who answers each question for as long as the game lasts is let in, as said.
- **With whole simulated PCs** (UNIT, E-680, as all that follows), that is with the example's two programs over real TLS, `tgos session`, `tgos verifier` and a TPM in software for each PC: a clean PC plays and is asked again; a PC in General mode does not play; a virtual TPM does not
  play under `strict_rules`; the visitor of another server; the helper that is turned off or restarted; one clean PC for two accounts; and the helper who stays for the whole match, which passes, as said.
- **With the rules of the game server alone, and results made up for the test:** a saved result, another player's result, a late answer, a banned PC, more time while the verifier is down, rules that are slow or fail, several connections of one account.
- **The exported value** was compared with OpenSSL's own client and with the standard's formula.
- **How long a proof takes:** 0.7 to 1.1 seconds with a TPM in software, before the TPM had to certify its key as well ([D-365](decisions.md#d-365)). That adds about 0.6 seconds to each answer ([E-710](../evidence/tpm-reference-code/README.md)). A physical TPM is slower (above): that of the development PC took 2.2 seconds from the question to the answer, with everything ([E-848](../evidence/tpm-reference-code/README.md#on-a-real-chip-e-848)).
- **Not shown:** a physical TPM; a real game or anti-cheat; a program without administrator rights that tries to get a proof; a PC that slept; UDP; a load balancer; several verifiers; many players. We did not measure whether a proof during play makes a game stutter. On some AMD systems the
  firmware's TPM can pause the whole PC for a moment until its BIOS is updated ([AMD](https://www.amd.com/en/resources/support-articles/faqs/PA-410.html), which does not say whether a quote can cause it). A question
  while a level loads (`ask_now`) puts the next one off.
