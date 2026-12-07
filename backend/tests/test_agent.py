from datetime import datetime

from tahta_uykuda.agent.service import Agent
from tahta_uykuda.db import Database
from tahta_uykuda.platform.power import DryRunPower
from tahta_uykuda.schedule import standard_turkish_day
from tahta_uykuda.timeutil import get_tz

CAPS = {"summary": {"display_off": True, "suspend": True, "rtc_wake": True}}


class Clock:
    def __init__(self, dt):
        self.t = dt.timestamp()

    def __call__(self):
        return self.t

    def advance(self, minutes):
        self.t += minutes * 60


def make_agent(cfg, mode, start="12:35"):
    cfg["agent"]["mode"] = mode
    db = Database(":memory:")
    for wd in range(5):
        for s, e, k in standard_turkish_day():
            db.execute('INSERT INTO periods (classroom_id, weekday, start, "end", kind) VALUES (NULL,?,?,?,?)', (wd, s, e, k))
    h, m = map(int, start.split(":"))
    clock = Clock(datetime(2026, 12, 7, h, m, tzinfo=get_tz()))  # Monday; lunch is 12:30-13:15
    power = DryRunPower()
    agent = Agent(cfg, db=db, power=power, capabilities=CAPS, clock=clock)
    return agent, clock, power, db


def run(agent, clock, minutes, idle_from=None):
    for _ in range(int(minutes * 12)):
        clock.advance(1 / 12)
        idle = clock() - idle_from if idle_from is not None else 0
        agent.on_helper_report({"idle_s": idle, "events": 0, "media": False})
        agent.tick()


def test_observe_mode_never_sleeps(cfg):
    agent, clock, power, db = make_agent(cfg, "observe")
    run(agent, clock, 15, idle_from=clock())
    assert agent.state == "awake" and not [c for c in power.calls if c[0] in ("suspend", "wake_alarm")]
    logged = db.query("SELECT executed FROM decisions WHERE action IN ('sleep','countdown')")
    assert logged and all(r["executed"] == 0 for r in logged)
    assert db.scalar("SELECT COUNT(*) FROM samples") >= 14


def test_display_only_mode_counts_down_then_sleeps_and_wakes_for_lesson(cfg):
    agent, clock, power, db = make_agent(cfg, "display_only")
    start = clock()
    run(agent, clock, 6, idle_from=start)
    assert agent.state == "display_off"
    assert ("suspend",) not in power.calls
    assert agent.public_state()["display"] == "off"
    run(agent, clock, 34, idle_from=start)     # lesson at 13:15, wake lead 2 min -> awake by 13:13
    assert agent.state == "awake"
    ev = db.one("SELECT * FROM power_events")
    assert ev["woke_by"] == "schedule" and ev["saved_wh"] > 0


def test_touch_cancels_countdown(cfg):
    agent, clock, power, db = make_agent(cfg, "display_only")
    start = clock()
    run(agent, clock, 4.25, idle_from=start)   # 4 min idle -> countdown (30 s) has started
    assert agent.state == "awake" and agent.countdown_until is not None
    agent.on_helper_report({"idle_s": 0, "events": 2})
    assert agent.countdown_until is None
    agent.tick()
    assert agent.state == "awake"


def test_teacher_override_wins(cfg):
    agent, clock, power, db = make_agent(cfg, "full")
    agent.handle_command("pause_30")
    run(agent, clock, 20, idle_from=clock())
    assert agent.state == "awake"
    assert db.one("SELECT kind FROM overrides")["kind"] == "pause"


def test_full_mode_sets_rtc_before_suspend(cfg):
    agent, clock, power, db = make_agent(cfg, "full", start="15:40")   # after school -> long gap
    run(agent, clock, 25, idle_from=clock())
    kinds = [c[0] for c in power.calls]
    assert "suspend" in kinds and kinds.index("wake_alarm") < kinds.index("suspend")


def test_recovery_closes_open_events(cfg):
    agent, clock, power, db = make_agent(cfg, "display_only")
    db.insert("power_events", {"board_id": agent.board_id, "start_ts": clock(), "mode": "suspend"})
    Agent(cfg, db=db, power=power, capabilities=CAPS, clock=clock)
    assert db.one("SELECT woke_by FROM power_events")["woke_by"] == "recovered"


def test_display_off_requires_connected_helper(cfg):
    agent, clock, power, db = make_agent(cfg, "display_only", start="15:40")
    agent.helper_seen = 0   # helper never connected (e.g. login screen)
    for _ in range(25 * 12):
        clock.advance(1 / 12)
        agent.tick()
    assert agent.state == "awake"
    assert db.scalar("SELECT COUNT(*) FROM power_events") == 0
