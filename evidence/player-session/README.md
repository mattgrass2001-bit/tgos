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

The code broken in one place at a time, 44 times ([planted-faults.txt](planted-faults.txt)): in the binding, the judge's part, the agent, the verifier and the example. The tests notice 43. Six of these were missed at first: the TPM's label for a binding, the binding left out of the signed
nonce, a request with a challenge and a binding, a binding of another length, session tickets, and a move before the proof in the example. Four tests were added, and the six were planted again. One is not noticed and does no harm: when the example's server
forgets a player who has left, the table ends that connection by itself after the time for an answer.

## 4. What was not shown

A physical TPM; a real game or anti-cheat; game traffic over UDP; a load balancer; more than two players; whether a proof during play makes a game stutter. A planned reading of the protocol by a second reviewer was not done; two other readings were, of how a game's operator would use it and of claims that go
too far, and changed the design (D-350).
