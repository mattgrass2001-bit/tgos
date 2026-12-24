"""`python3 -m tgos.dashboard` - TGOS security dashboard (GTK4 + libadwaita; runs unprivileged).

--dump-model prints the view-model as JSON without importing GTK (headless testing / evidence).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

SIMPLE_PAGES = ("overview", "games", "updates", "problems")      # tgos.dashboard.simple.PAGES, without loading the policy engine for --help


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="tgos-dashboard", description="TGOS platform security dashboard")
    p.add_argument("--status-file", help="show this `tgos status --json` file instead of /run/tgos/status.json "
                                         "(development/testing; actions are disabled)")
    p.add_argument("--testing-env-run-dir", action="store_true",
                   help="development/testing only: read status.json and attest-last.json from $TGOS_RUN_DIR instead of "
                        "/run/tgos. Shown as UNTRUSTED test data; privileged actions are disabled. Without this flag "
                        "TGOS_RUN_DIR is ignored")
    p.add_argument("--games", help="game list (default: packaged data/games/games.yaml)")
    p.add_argument("--library-home", help="show the game libraries (Steam and the other launchers) below this home directory on the Games page (default: your own)")
    p.add_argument("--no-library", action="store_true", help="do not read any game library (for screenshots of test data)")
    p.add_argument("--attestation-file", help="development/testing only: show this signed attestation result (default: from "
                                              "the status snapshot or /var/lib/tgos/attestation/latest.json). Shown as "
                                              "UNTRUSTED test data and never used; attestation and mode switches are disabled")
    p.add_argument("--attestation-conf", help="development/testing only: read the verifier key from this file (default "
                                              "/etc/tgos/attestation.conf). Shown as UNTRUSTED test data and never used; "
                                              "attestation and mode switches are disabled")
    p.add_argument("--now", type=float, help=argparse.SUPPRESS)      # tests only; see the check at the end of parse_args (RD-2)
    p.add_argument("--dump-model", action="store_true", help="print the view-model as JSON and exit (no GTK)")
    p.add_argument("--no-auto-refresh", action="store_true",
                   help="do not re-measure automatically when the snapshot is missing or stale")
    p.add_argument("--refresh", action="store_true",
                   help="re-measure at startup without asking for a password (works where polkit allows it)")
    p.add_argument("--screenshot", metavar="DIR", help="render each page to PNG files in DIR, then exit")
    # Without "updates" and "problems": the release run counts the pictures (lab/release-all.sh), the first asks rpm-ostree, not the files of the others,
    # and the second shows what this person played.
    p.add_argument("--pages", default="overview,checks,games,attestation", help="pages for --screenshot (also: updates, problems)")
    p.add_argument("--page", choices=("overview", "checks", "games", "updates", "problems", "attestation"), help="open the window on this page")
    p.add_argument("--view", choices=("simple", "advanced"), help="open in this view and leave the saved choice as it is (default: the choice made with the switch in the window, simple at "
                                                                  "first; advanced with --screenshot)")
    p.add_argument("--size", default="1280x900", help="window size WxH")
    p.add_argument("--dark", action="store_true", help="force the dark colour scheme")
    p.add_argument("--login-notice", action="store_true",
                   help="show one desktop notice if this start does not meet the anti-cheat requirements, then exit "
                        "(run at the login by org.tgos.LoginNotice.desktop)")
    p.add_argument("--update-notice", action="store_true",
                   help="show one desktop notice if this is the first start of a newer TGOS version, if greenboot took an update back "
                        "at this start, or if GRUB started the previous version instead of it, then exit (run at the login by "
                        "org.tgos.UpdateNotice.desktop)")
    p.add_argument("--crash-notice", action="store_true",
                   help="show one desktop notice if the whole PC crashed and this user has not been told yet, then exit "
                        "(run at the login by tgos-crash-notice.service)")
    p.add_argument("--no-sleep-notice", action="store_true",
                   help="show one desktop notice about the newest report that the PC could not go to sleep, then exit "
                        "(run by tgos-no-sleep-notice.path when there is one)")
    args = p.parse_args(argv)
    # RD-2: --now moves the clock the model measures ages and lifetimes against. With root's own files that would make an
    # expired result "current" and a three-day-old snapshot "fresh", labelled "Root status helper", and a ~/.local/share/applications
    # override can add any option. So it is accepted only where the data is already shown as untrusted test data and the actions
    # are off (--status-file, --testing-env-run-dir). --screenshot is not enough: it renders root's own files.
    if args.now is not None and not (args.status_file or args.testing_env_run_dir):
        p.error("--now (a fixed clock for tests) needs --status-file or --testing-env-run-dir: it would make root's "
                "own results look current")
    if args.screenshot and not args.view:
        args.view = "advanced"
    if args.view == "simple":
        asked = [x for x in ((args.pages.split(",") if args.screenshot else []) + [args.page]) if x and x not in SIMPLE_PAGES]
        if asked:
            p.error(f"the simple view has no page {asked[0]}: use --view advanced")
    return args


def dump_model(args: argparse.Namespace) -> int:
    from .model import build_model
    from .sources import gather

    inp = gather(args.status_file, args.games, args.attestation_file, args.attestation_conf,
                 env_run_dir=args.testing_env_run_dir, library_home=args.library_home, read_library=not args.no_library)
    if args.now is not None:
        inp.now = args.now
    print(json.dumps(build_model(inp).to_dict(), indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.login_notice:
        from .notice import main as login_notice
        return login_notice()
    if args.update_notice:
        from .notice import update_main as update_notice
        return update_notice()
    if args.crash_notice:
        from .notice import crash_main as crash_notice
        return crash_notice()
    if args.no_sleep_notice:
        from .notice import no_sleep_main as no_sleep_notice
        return no_sleep_notice()
    if args.dump_model:
        return dump_model(args)
    if os.geteuid() == 0:
        print("warning: the TGOS dashboard is meant to run unprivileged; privileged work is done by "
              "tgos-status.service / pkexec.", file=sys.stderr)
    from .app import run
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
