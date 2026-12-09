#!/usr/bin/bash
# Why representative round-4 regression tests fail on the pre-round-4 src (one line per failure: the assertion).
set -uo pipefail
cd /srv/tgos-lab/repo
SEL=(
 "tests/test_verdict_r4.py::test_f1_measured_weakening_or_unit_control_parameter_is_not_met[init=/bin/sh]"
 "tests/test_verdict_r4.py::test_f1_measured_weakening_or_unit_control_parameter_is_not_met[systemd.mask=tgos-protected-hardening.service]"
 "tests/test_verdict_r4.py::test_img1_unit_control_and_debug_words_count_on_a_protected_line[systemd.unit=emergency.target]"
 "tests/test_verdict_r4.py::test_img1_unit_control_and_debug_words_count_on_a_protected_line[SYSTEMD_SULOGIN_FORCE=1]"
 "tests/test_verdict_r4.py::test_img3_sysctl_path_is_relative_and_below_proc_sys[sysctl..run.example.target-run/example/target]"
 "tests/test_verdict_r4.py::test_img3_odd_sysctl_word_is_a_clean_line_problem_on_a_protected_line[sysctl..run.example.target=1]"
 "tests/test_verdict_r4.py::test_ff3_2_trust_store_gap_is_not_told_to_enable_the_tpm"
 "tests/test_verdict_r4.py::test_ff3_5_firmware_dma_protection_event_gets_a_firmware_remediation[remote]"
 "tests/test_verdict_r4.py::test_ff3_9_no_remediation_recommends_systemd_boot"
 "tests/test_verdict_r4.py::test_verdict_counts_epics_twelve_plus_k6_and_pm2"
 "tests/test_verdict_r4.py::test_genuine_protected_vector_stays_met_on_virtual_tpm"
 "tests/test_verdict_r4.py::test_pm2_remote_reported_failing_fails[changes0-is masked]"
 "tests/test_verdict_r4.py::test_k6_review_advisory_entries_are_reported_but_not_counted[vfio_pci.ids=10de:2484-VFIO user mapped]"
 "tests/test_verdict_r4.py::test_honest_but_weakening_parameters_now_fail_the_verdict[mitigations=off]"
 "tests/test_cmdline_semantics.py::test_amd_iommu_on_is_a_no_op_also_on_a_protected_boot[remote]"
)
echo "# src=/srv/tgos-lab/snap/pre-r4-20261203/src (pre-round-4)"
PYTHONPATH=/srv/tgos-lab/snap/pre-r4-20261203/src timeout 600 python3 -m pytest -q -p no:cacheprovider --tb=line "${SEL[@]}" 2>&1 \
  | grep -E '^/srv|^E |^tests/|passed|failed' | cut -c1-400
