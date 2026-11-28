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


def test_old_database_is_upgraded(tmp_path):
    """A database created before the 'active' column existed still works."""
    import sqlite3

    from netwatch import db

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE devices (id INTEGER PRIMARY KEY, name VARCHAR(100) UNIQUE NOT NULL,"
                " host VARCHAR(255) NOT NULL, check_type VARCHAR(10) NOT NULL, port INTEGER)")
    con.execute("INSERT INTO devices (name, host, check_type) VALUES ('Router', '10.0.0.1', 'ping')")
    con.commit()
    con.close()

    con = sqlite3.connect(path)
    con.execute("CREATE TABLE incidents (id INTEGER PRIMARY KEY, device_id INTEGER NOT NULL,"
                " started_at DATETIME NOT NULL, ended_at DATETIME, last_error VARCHAR(255))")
    con.commit()
    con.close()

    engine = db.get_engine(f"sqlite:///{path}")
    assert [d["name"] for d in db.uptime_report(engine)] == ["Router"]
    assert db.recent_incidents(engine) == []
