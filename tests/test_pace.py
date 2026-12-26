"""Wikipedia allows 10 requests a minute from programs that give no contact address."""
import pytest

from app import discover, jobs, providers


class Clock:
    """Time that only passes while something waits."""
    def __init__(self, env):
        self.now, self.closing = 1000.0, False
        env.setattr(providers.time, "monotonic", lambda: self.now)
        env.setattr(providers, "stopping", self)

    def is_set(self):
        return self.closing

    def wait(self, seconds):
        assert 0 < seconds <= 61
        self.now += seconds


def busiest_minute(times):
    return max(sum(t <= x < t + 60 for x in times) for t in times)


def test_never_more_than_the_limit(env):
    clock, pace, times = Clock(env), providers.Pace(most=9, for_updates=6), []
    for _ in range(9):
        pace.wait()
    assert clock.now == 1000  # a few searches in a row do not wait
    for _ in range(40):
        pace.wait()
        times.append(clock.now)
        clock.now += 0.3
    assert busiest_minute(times) <= 9


def test_updates_leave_room_for_you(env):
    clock, pace = Clock(env), providers.Pace(most=9, for_updates=6)
    pace.updating.on = True
    for _ in range(6):
        pace.wait()
    pace.updating.on = False
    pace.wait()
    assert clock.now == 1000
    pace.updating.on = True
    pace.wait()
    assert clock.now > 1000


def test_closing_ends_the_wait(env):
    clock, pace = Clock(env), providers.Pace(most=1, for_updates=1)
    pace.wait()
    clock.closing = True
    with pytest.raises(providers.Unavailable):
        pace.wait()


def test_shipped_limits_and_every_request_counted(env):
    assert discover.Wikipedia.pace.for_updates < discover.Wikipedia.pace.most < 10
    env.setattr(providers, "http_json", lambda url, **k: {"query": {"search": [], "pages": []}})
    before = len(discover.WIKIPEDIA.pace.asked)
    discover.WIKIPEDIA.call("search", "Claymore")
    discover.WIKIPEDIA.call("pages", ["Claymore"])
    assert len(discover.WIKIPEDIA.pace.asked) == before + 2


def test_only_the_update_is_held_back(api, env):
    seen, pace = [], discover.WIKIPEDIA.pace
    env.setattr(jobs, "_sync_all", lambda: (seen.append(pace.updating.on), (0, [], ""))[1])
    jobs.update_all()
    assert seen == [True] and pace.updating.on is False
