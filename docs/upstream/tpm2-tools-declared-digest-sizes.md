# tpm2-tools: `tpm2_eventlog` and the digest sizes that a log declares

**Status: a private report.** The project asks for security faults in a private report ([its policy](https://github.com/tpm2-software/tpm2-tools/blob/master/docs/SECURITY.md)), so the text and the patch go there first and are no longer kept here. They are added when the project has answered. TGOS's own checker refuses such a log since 2026-12-22 ([D-218](../decisions.md#d-218)).

What was seen with the patch (E-556, in a cloud container): 19 genuine logs, 11 of the project's own and 8 of TGOS's, give the same output to the last byte, and the project's unit tests for the log pass. The project's integration tests were not run.
