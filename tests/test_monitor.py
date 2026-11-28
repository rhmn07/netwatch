from netwatch import db
from netwatch.checks import CheckResult
from netwatch.config import Config, Device
from netwatch.monitor import StateTracker, run_cycle


def r(up, name="POS-1"):
    return CheckResult(name, up, 5.0 if up else None, None if up else "timeout")


def test_needs_threshold_failures_before_down():
    t = StateTracker(fail_threshold=3)
    assert t.update(r(False)) is None
    assert t.update(r(False)) is None
    assert t.update(r(False)) == "down"
    assert t.update(r(False)) is None  # no repeat alerts while down


def test_single_blip_does_not_alert():
    t = StateTracker(fail_threshold=2)
    assert t.update(r(False)) is None
    assert t.update(r(True)) is None
    assert t.update(r(False)) is None  # streak was reset


def test_recovery():
    t = StateTracker(fail_threshold=1)
    assert t.update(r(False)) == "down"
    assert t.update(r(True)) == "up"


def test_resumes_known_outage_after_restart():
    t = StateTracker(fail_threshold=2, initially_down={"POS-1"})
    assert t.update(r(True)) == "up"


def test_full_cycle_records_outage_and_recovery(engine, listening_port, closed_port):
    cfg = Config(devices=[
        Device("Router", "127.0.0.1", "tcp", listening_port),
        Device("POS-1", "127.0.0.1", "tcp", closed_port),
    ], timeout_seconds=1, fail_threshold=2)
    ids = db.sync_devices(engine, cfg.devices)
    tracker = StateTracker(cfg.fail_threshold)
    alerts = []

    run_cycle(engine, cfg, ids, tracker, alerts.append)
    assert alerts == []
    run_cycle(engine, cfg, ids, tracker, alerts.append)
    assert len(alerts) == 1 and "POS-1 is DOWN" in alerts[0]
    assert db.open_incident_device_ids(engine) == {ids["POS-1"]}

    # POS-1 comes back
    cfg2 = Config(devices=[cfg.devices[0], Device("POS-1", "127.0.0.1", "tcp", listening_port)],
                  timeout_seconds=1, fail_threshold=2)
    run_cycle(engine, cfg2, ids, tracker, alerts.append)
    assert "POS-1 is back UP" in alerts[-1]
    assert db.open_incident_device_ids(engine) == set()

    report = {d["name"]: d for d in db.uptime_report(engine)}
    assert report["Router"]["uptime_pct"] == 100.0
    assert report["POS-1"]["uptime_pct"] == 33.33
    assert report["POS-1"]["up"] is True

    incidents = db.recent_incidents(engine)
    assert len(incidents) == 1 and not incidents[0]["ongoing"]


def test_router_outage_sends_one_alert_not_one_per_terminal(engine, listening_port, closed_port):
    down = closed_port
    cfg = Config(devices=[
        Device("Router", "127.0.0.1", "tcp", down),
        Device("Clover Station 1", "127.0.0.1", "tcp", down, depends_on="Router"),
        Device("Clover Mini 1", "127.0.0.1", "tcp", down, depends_on="Router"),
    ], timeout_seconds=1, fail_threshold=1)
    ids = db.sync_devices(engine, cfg.devices)
    tracker, suppressed, alerts = StateTracker(1), set(), []

    run_cycle(engine, cfg, ids, tracker, alerts.append, suppressed)
    assert len(alerts) == 1
    assert "Router is DOWN" in alerts[0]
    assert "Clover Station 1" in alerts[0] and "Clover Mini 1" in alerts[0]
    assert len(db.open_incident_device_ids(engine)) == 3  # every outage is still recorded
    rows = db.recent_incidents(engine)
    assert len(rows) == 1  # one root cause = one row
    assert rows[0]["name"] == "Router" and rows[0]["ongoing"]
    assert rows[0]["affected"] == ["Clover Mini 1", "Clover Station 1"]

    up = [Device(d.name, d.host, d.type, listening_port, d.depends_on) for d in cfg.devices]
    run_cycle(engine, Config(devices=up, timeout_seconds=1, fail_threshold=1), ids, tracker,
              alerts.append, suppressed)
    assert len(alerts) == 2 and alerts[1].startswith("🟢 Router is back UP")  # terminals stay quiet
    assert db.open_incident_device_ids(engine) == set()


def test_terminal_alone_still_alerts(engine, listening_port, closed_port):
    cfg = Config(devices=[
        Device("Router", "127.0.0.1", "tcp", listening_port),
        Device("Clover Mini 2", "127.0.0.1", "tcp", closed_port, depends_on="Router"),
    ], timeout_seconds=1, fail_threshold=1)
    ids = db.sync_devices(engine, cfg.devices)
    alerts = []
    run_cycle(engine, cfg, ids, StateTracker(1), alerts.append, set())
    assert len(alerts) == 1 and alerts[0].startswith("🔴 Clover Mini 2 is DOWN")


def test_removed_devices_hidden_but_history_kept(engine):
    db.sync_devices(engine, [Device("POS-1", "10.0.0.5")])
    ids = db.sync_devices(engine, [Device("Clover Mini 1", "10.0.0.5")])
    assert list(ids) == ["Clover Mini 1"]
    assert [d["name"] for d in db.uptime_report(engine)] == ["Clover Mini 1"]


def test_removed_device_incidents_hidden(engine):
    ids = db.sync_devices(engine, [Device("POS-3", "10.0.0.3")])
    with engine.begin() as conn:
        db.open_incident(conn, ids["POS-3"], db.now(), "Timed out")
    db.sync_devices(engine, [Device("Clover Mini 1", "10.0.0.3")])
    assert db.recent_incidents(engine) == []


def test_separate_outages_are_not_grouped(engine):
    from datetime import timedelta

    ids = db.sync_devices(engine, [Device("Router", "r"), Device("Clover Mini 1", "c", depends_on="Router")])
    t0 = db.now() - timedelta(minutes=10)
    with engine.begin() as conn:
        db.open_incident(conn, ids["Router"], t0, "Timed out")
        db.close_incident(conn, ids["Router"], t0 + timedelta(minutes=1))
        # A later outage that still names Router as cause, but Router's outage is over
        db.open_incident(conn, ids["Clover Mini 1"], t0 + timedelta(minutes=5), "Timed out", ids["Router"])
    rows = db.recent_incidents(engine)
    assert [r["name"] for r in rows] == ["Clover Mini 1", "Router"]
    assert rows[1]["affected"] == []
