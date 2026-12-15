import runpy, sys
sys.argv = ["fuzz_kargs.py", "300"]
import test_update_kargs as T  # noqa
orig = T.module
def mutated():
    m = orig(); m.kept_protected = lambda removed, want: []; return m
T.module = mutated
runpy.run_path("fuzz_kargs.py", run_name="__main__")
