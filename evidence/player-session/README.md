# A clean PC that answers for another, and a proof that is tied to the player's connection

Experiment E-680, decision [D-350](../../docs/decisions.md#d-350), open point KI-390 in [known-issues.md](../../docs/known-issues.md). What a maker of games does with it is in
[one-pc-one-player.md](../../docs/one-pc-one-player.md), the example of both sides in [examples/player-session](../../examples/player-session/README.md).

**Level: UNIT.** Each PC is simulated: a genuine TPM in software (`swtpm`), the real `tgos` programs, and the measurements of a real start of a lab VM ([tests/softpc.py](../../tests/softpc.py)). No physical TPM, no game,
no network between two houses.

## 1. The gap, before the change

[gap.py](gap.py), run on the development line without the change ([gap.txt](gap.txt)):

| Who | What came back |
|---|---|
| The other PC, in General mode, proves itself | `not_met`: K-2, K-3, K-4 and IO-1 fail |
| The clean PC answers the challenge that the game gave the other PC | `met_on_virtual_tpm`, the best that a virtual TPM can get; nothing fails |
| `tgos verify-result --challenge`, given the clean PC's answer | exit 0: "challenge as expected" |

The challenge does its work: it shows that the answer is new. It does not show who answered.

## 2. The same with a proof that is tied to the connection

The example's two programs over real TLS 1.3, `tgos session` on each PC, one `tgos verifier` ([server-log.txt](server-log.txt), the tests in [test_player_session.py](../../tests/test_player_session.py)):

| Case | What the game server did |
|---|---|
| A player on the clean PC | lets it play, asks again during play, lets it play on |
| The same without the switch for trying this out in VMs (`--lab`) | ends the game: a virtual TPM proves nothing |
| A player on a PC in General mode | ends the game before the first move |
| The clean PC's player visits another server, which passes the real server's question on and hands the answer in | "the proof was made for another connection, account or question" |
| The clean PC helps, and is then turned off | "no answer within 5 s" |
| The clean PC is restarted while the player stays connected | "restarted or slept"; after a start in General mode: `not_met` |
| The clean PC proves itself for a second account | the first one's game ends |
| **The clean PC answers for a player elsewhere during the whole match** | **lets that player play. This stays possible.** |
| `tgos attest --challenge` with the value of a binding | the result has it as a challenge, not as a binding, so it counts for no connection |

OpenSSL's exporter, which the example calls, was compared with the value that RFC 9846's formula gives for the secrets of `openssl s_client -keylogfile`: the same.

## 3. Planted faults

The code broken in one place at a time, 44 times: in the binding, the judge's part, the agent, the verifier and the example. The tests notice 43. Six of these were missed at first: the TPM's label for a binding, the binding left out of the signed
nonce, a request with a challenge and a binding, a binding of another length, session tickets, and a move before the proof in the example. Four tests were added, and the six were planted again. One is not noticed and does no harm: when the example's server
forgets a player who has left, the table ends that connection by itself after the time for an answer. After the repairs below, 33 more were planted in what they added, and all 77 were run again: the tests notice 76 ([planted-faults.txt](planted-faults.txt)).

## 4. Three reviews of the finished change, and what was repaired (E-682)

The first one read and ran the game server's part and looked at the repairs once more. The second compared every sentence with the code and the tests. The third tried the programs in everyday use and with errors. Another reader checked the findings of the second and the third. The way the proof is tied held, and so
did the order in which an answer is refused; the first review also let 12 threads work on one table with slow and failing rules for 12 seconds, and two accounts were never on one TPM. Repaired before the change was merged:

| Found | Now |
|---|---|
| A game server that is started without the verifier's public key took a result with any key of its own | `PlayerSessions` refuses to start without 32 bytes in base64 |
| When the loop that asks the questions died, everybody played on for ever | `may_play` turns false by itself once a question, or its answer, is overdue |
| Rules of the maker that fail with an error left the connection open, and rules that gave no list let the player in | Both end the game, with the reason |
| Slow rules, as for a look into a list of banned TPMs, held up all players | An answer is judged beside the others; meanwhile the same connection can neither be asked again nor answer twice |
| A server could be started with rules that no PC can meet, or, in the example, with a name that writes a false line into the log | Both are refused |
| There was no way to ask before a short match | `ask_now` |
| `tgos session` ended with an error of Python, and the game got no line, when the verifier broke off its answer | Every question gets a line, and the program goes on |
| A verifier that hung for some seconds ended games, because one request could wait as long as an answer may take | A silent verifier is given up after 20 seconds, so there is time to try again |
| Every failed question made the TPM's keys anew: during an outage every few seconds, while somebody plays | The keys stay while the verifier is away, and after a question that is wrong |
| `tgos session` left its work folder, with files of the keys, when it was stopped from outside | It removes the folder |
| In the example: about 1,000 silent connections ended the server; a program with more than 1,023 files open could not connect; a line sent byte by byte held a thread; the player's program ended with an error of Python when the verifier hung; the player was told what is meant for the log | Repaired; the server takes 500 connections unless told otherwise |
| The documents said too much or too little in 19 places: that a helper who does not know is always stopped, that the strictest rules are the default, that one PC costs a cheater one account; and they did not say how long one answer is good for, that `tgos session` needs root, or which of two keys several verifiers must share | Corrected where they stood |

57 tests came with the repairs. All but two fail on the code before; those two show that a refusal by the verifier is still told from its absence.

## 5. What was not shown

A physical TPM; a real game or anti-cheat; a program without administrator rights that tries to get a proof; a PC that slept behind a living connection; game traffic over UDP; a load balancer; several verifiers; more than two players; whether a proof during play makes a game stutter. Before the code was written, two readings of
the design were done, one of how a game's operator would use it and one of claims that go too far, and both changed the design (D-350). A third, of the protocol alone, was planned and not done.
