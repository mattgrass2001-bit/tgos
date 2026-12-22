"""Run every test in a process of its own, forked from a pytest that has only collected: state that one test leaves for another is not there."""
import json, os, sys, tempfile
import pytest
from _pytest.runner import runtestprotocol

@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    h = item.config.hook
    h.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
    fd, path = tempfile.mkstemp(); os.close(fd)
    sys.stdout.flush(); sys.stderr.flush()
    pid = os.fork()
    if not pid:
        rc = 0
        try:
            reps = runtestprotocol(item, log=False, nextitem=None)
            with open(path, "w") as f:
                json.dump([h.pytest_report_to_serializable(config=item.config, report=r) for r in reps], f, default=str)
        except BaseException as e:
            import traceback; open(path + ".err", "w").write(traceback.format_exc()); rc = 9
        os._exit(rc)
    _, st = os.waitpid(pid, 0)
    try:
        data = json.load(open(path))
    except ValueError:
        data = None
    os.unlink(path)
    if data is None:
        err = open(path + ".err").read() if os.path.exists(path + ".err") else ""
        rep = pytest.TestReport(item.nodeid, item.location, {}, "failed", f"child ended with {st}\n{err}", "call")
        h.pytest_runtest_logreport(report=rep)
    else:
        for d in data:
            h.pytest_runtest_logreport(report=h.pytest_report_from_serializable(config=item.config, data=d))
    h.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)
    return True
