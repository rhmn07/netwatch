from netwatch import db
from netwatch.checks import CheckResult
from netwatch.config import Device
from netwatch.web import create_app


def test_api_status_and_incidents(engine):
    ids = db.sync_devices(engine, [Device("Router", "10.0.0.1", "ping")])
    with engine.begin() as conn:
        db.record_check(conn, ids["Router"], CheckResult("Router", False, None, "no reply"), db.now())
        db.open_incident(conn, ids["Router"], db.now(), "no reply")
    client = create_app(engine).test_client()

    status = client.get("/api/status?hours=1").get_json()
    assert status["window_hours"] == 1
    assert status["devices"][0]["up"] is False
    assert status["devices"][0]["uptime_pct"] == 0.0

    inc = client.get("/api/incidents").get_json()["incidents"]
    assert inc[0]["name"] == "Router" and inc[0]["ongoing"]

    assert client.get("/").status_code == 200
    assert client.get("/api/status?hours=bad").get_json()["window_hours"] == 24
