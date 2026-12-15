import os, subprocess, sys
try:
    import pytest
except ImportError:
    class pytest:
        class mark:
            parametrize = staticmethod(lambda *a, **k: (lambda f: f))

@pytest.mark.parametrize("script", ["old.py", "new.py"])
def test_an_answer_from_a_pipe_is_written_before_pkexec_runs(script):
    """Over ssh or into a log, stdout is a pipe; pkexec (and back-now as root) write to the same stream: the echoed answer must come first."""
    path = os.path.join(os.path.dirname(__file__), script)
    code = ("import importlib.machinery as m, importlib.util as u, subprocess, sys\n"
            f"s = u.spec_from_loader('fu', m.SourceFileLoader('fu', {path!r})); fu = u.module_from_spec(s); s.loader.exec_module(fu)\n"
            "fu.reply('Keep 0.1.8 and skip 0.1.9?')\n"
            "subprocess.run(['sh', '-c', 'echo pkexec-said >&2'])\n")
    out = subprocess.run([sys.executable, "-I", "-c", code], input="y\n", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    assert out == "Keep 0.1.8 and skip 0.1.9? [y/N] y\npkexec-said\n"
