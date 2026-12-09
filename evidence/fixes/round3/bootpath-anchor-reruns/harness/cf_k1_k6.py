from pathlib import Path
B = Path("/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/r3anchor")
p = B / "cf/src/tgos/policy/checks.py"
s = p.read_text(encoding="utf-8")
i = s.index("        #\n        # Round 3 (prover residual \"IMA never extended PCR 10\"): both anchors below")
j = s.index("    # The measured command line is read exactly as the kernel reads it")
s = s[:i] + (B / "k1_orig.txt").read_text(encoding="utf-8") + "\n" + s[j:]
k6_new = ("        # Round 3: parameters that keep IMA from extending PCR 10 at boot or weaken its boot_aggregate seal\n"
          "        # (measured.ima_seal_params, checked against Linux v7.3.5); the protected entry needs none of them.\n"
          "        from .measured import ima_seal_params\n"
          "        k6_seal = ima_seal_params(cmd)\n"
          "        bad += [f for f in k6_seal.disables + k6_seal.weakens + (k6_seal.protected_only if cmd.protected else [])\n"
          "                if f not in bad]\n")
assert k6_new in s
s = s.replace(k6_new, "")
assert "Round 3" not in s and "k1_path" not in s and "ima_seal_params" not in s
p.write_text(s, encoding="utf-8", newline="\n")
print("counterfactual checks.py written")
