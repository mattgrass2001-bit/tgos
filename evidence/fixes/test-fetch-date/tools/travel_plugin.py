# Test-only helper for evidence/fixes/test-fetch-date: runs pytest as if it were TRAVEL_TO (UTC), with the clock ticking.
import os, datetime as dt, time_machine
_t = None
def pytest_configure(config):
    global _t
    when = dt.datetime.fromisoformat(os.environ["TRAVEL_TO"]).replace(tzinfo=dt.timezone.utc)
    _t = time_machine.travel(when, tick=True); _t.start()
