"""Test harness (E-290), run inside the unpacked base with its own setools: does the base's SELinux policy let TuneD (tuned_t) do what tgos-sound-awake's script does?"""
import setools

NEEDS = {("sysfs_t", "file"): {"open", "read", "write"}, ("sysfs_t", "lnk_file"): {"read"}, ("tuned_var_run_t", "dir"): {"add_name", "remove_name", "search", "write"},
         ("tuned_var_run_t", "file"): {"create", "open", "append", "read", "unlink"}, ("bin_t", "file"): {"open", "read", "execute", "execute_no_trans"}}
policy = setools.SELinuxPolicy("/etc/selinux/targeted/policy/policy.35")
print("== the base's SELinux policy (made-up /sys and /run are not labelled here, so this is read from the policy, not seen)")
for (target, kind), wanted in NEEDS.items():
    given = set()
    for rule in setools.TERuleQuery(policy, ruletype=["allow"], source="tuned_t", target=target, tclass=[kind], source_indirect=True, target_indirect=True).results():
        try:
            rule.conditional                                # a rule that depends on a boolean does not count
        except setools.exception.RuleNotConditional:
            given |= set(map(str, rule.perms))
    print(f"   tuned_t on {target} ({kind}): {', '.join(sorted(wanted))}: {'allowed' if wanted <= given else 'NOT ALLOWED: ' + ', '.join(sorted(wanted - given))}")
