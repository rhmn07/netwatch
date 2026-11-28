"""Storage layer. Uses SQLAlchemy so the same SQL runs on SQLite (local dev)
and PostgreSQL (Docker / production)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import event, inspect
from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, MetaData, String, Table,
    bindparam, create_engine, text,
)
from sqlalchemy.engine import Engine

metadata = MetaData()
TS = DateTime(timezone=True)


def ts_sql(sql: str, *names: str):
    """text() with timestamp params typed, so SQLite and Postgres store/compare them the same way."""
    return text(sql).bindparams(*(bindparam(n, type_=TS) for n in names))

devices = Table(
    "devices", metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(100), unique=True, nullable=False),
    Column("host", String(255), nullable=False),
    Column("check_type", String(10), nullable=False),
    Column("port", Integer),
    Column("active", Boolean, nullable=False, default=True),  # False once removed from config
)

checks = Table(
    "checks", metadata,
    Column("id", Integer, primary_key=True),
    Column("device_id", Integer, ForeignKey("devices.id"), nullable=False, index=True),
    Column("checked_at", DateTime(timezone=True), nullable=False, index=True),
    Column("up", Boolean, nullable=False),
    Column("latency_ms", Float),
    Column("error", String(255)),
)

incidents = Table(
    "incidents", metadata,
    Column("id", Integer, primary_key=True),
    Column("device_id", Integer, ForeignKey("devices.id"), nullable=False, index=True),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("ended_at", DateTime(timezone=True)),  # NULL while the outage is ongoing
    Column("last_error", String(255)),
    # Set when this device went down because a device it depends on (e.g. the router) was down
    Column("caused_by_device_id", Integer, ForeignKey("devices.id")),
)


def now() -> datetime:
    return datetime.now(timezone.utc)


def get_engine(url: str | None = None) -> Engine:
    url = url or os.environ.get("DATABASE_URL", "sqlite:///netwatch.db")
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url, future=True)
    if engine.dialect.name == "sqlite":
        # WAL lets the dashboard read while the monitor writes; wait instead of failing if busy.
        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=5000")
            cur.close()
    metadata.create_all(engine)
    upgrade_schema(engine)
    return engine


def upgrade_schema(engine: Engine) -> None:
    """Add columns introduced after a database was first created.
    create_all() only creates missing tables, never missing columns."""
    insp = inspect(engine)
    added = {
        ("devices", "active"): "BOOLEAN NOT NULL DEFAULT TRUE",
        ("incidents", "caused_by_device_id"): "INTEGER REFERENCES devices(id)",
    }
    existing = {t: {c["name"] for c in insp.get_columns(t)} for t in ("devices", "incidents")}
    with engine.begin() as conn:
        for (table, col), ddl in added.items():
            if col not in existing[table]:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))


def sync_devices(engine: Engine, config_devices) -> dict[str, int]:
    """Insert or update configured devices, mark removed ones inactive (history is kept);
    return name -> id for the configured devices."""
    with engine.begin() as conn:
        conn.execute(devices.update().values(active=False))
        for d in config_devices:
            row = conn.execute(
                text("SELECT id FROM devices WHERE name = :name"), {"name": d.name}
            ).first()
            params = {"name": d.name, "host": d.host, "t": d.type, "port": d.port}
            if row:
                conn.execute(text(
                    "UPDATE devices SET host = :host, check_type = :t, port = :port, active = TRUE WHERE name = :name"
                ), params)
            else:
                conn.execute(text(
                    "INSERT INTO devices (name, host, check_type, port, active) VALUES (:name, :host, :t, :port, TRUE)"
                ), params)
        rows = conn.execute(text("SELECT id, name FROM devices WHERE active")).all()
    return {name: id_ for id_, name in rows}


def record_check(conn, device_id: int, result, at: datetime) -> None:
    conn.execute(checks.insert().values(
        device_id=device_id, checked_at=at, up=result.up,
        latency_ms=result.latency_ms, error=(result.error or None) and result.error[:255],
    ))


def open_incident(conn, device_id: int, at: datetime, error: str | None,
                  caused_by_device_id: int | None = None) -> None:
    conn.execute(incidents.insert().values(
        device_id=device_id, started_at=at, last_error=error and error[:255],
        caused_by_device_id=caused_by_device_id,
    ))


def close_incident(conn, device_id: int, at: datetime) -> None:
    conn.execute(ts_sql(
        "UPDATE incidents SET ended_at = :at WHERE device_id = :d AND ended_at IS NULL", "at"
    ), {"at": at, "d": device_id})


def open_incident_device_ids(engine: Engine) -> set[int]:
    with engine.connect() as conn:
        return {r[0] for r in conn.execute(
            text("SELECT device_id FROM incidents WHERE ended_at IS NULL")
        )}


# ---------- Reporting queries ----------

UPTIME_SQL = """
SELECT d.name,
       d.host,
       COUNT(c.id)                                                  AS total_checks,
       -- CAST to NUMERIC: PostgreSQL's ROUND(x, n) only accepts NUMERIC, not floats
       ROUND(CAST(100.0 * SUM(CASE WHEN c.up THEN 1 ELSE 0 END)
             / NULLIF(COUNT(c.id), 0) AS NUMERIC), 2)               AS uptime_pct,
       ROUND(CAST(AVG(CASE WHEN c.up THEN c.latency_ms END) AS NUMERIC), 1) AS avg_latency_ms
FROM devices d
LEFT JOIN checks c
       ON c.device_id = d.id AND c.checked_at >= :since
WHERE d.active
GROUP BY d.id, d.name, d.host
ORDER BY d.name
"""

LATEST_STATUS_SQL = """
SELECT d.name, c.up, c.latency_ms, c.checked_at, c.error
FROM devices d
JOIN checks c ON c.device_id = d.id
WHERE c.id = (SELECT MAX(c2.id) FROM checks c2 WHERE c2.device_id = d.id)
"""

INCIDENTS_SQL = """
SELECT d.name, i.started_at, i.ended_at, i.last_error, cause.name AS caused_by
FROM incidents i
JOIN devices d          ON d.id = i.device_id
LEFT JOIN devices cause ON cause.id = i.caused_by_device_id
WHERE d.active
ORDER BY i.started_at DESC
LIMIT :limit
"""


def _as_utc(dt):
    if dt is None:
        return None
    if isinstance(dt, str):  # SQLite can hand back strings from raw SQL
        dt = datetime.fromisoformat(dt)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def uptime_report(engine: Engine, hours: int = 24) -> list[dict]:
    since = now() - timedelta(hours=hours)
    with engine.connect() as conn:
        uptime = conn.execute(ts_sql(UPTIME_SQL, "since"), {"since": since}).mappings().all()
        latest = {r["name"]: r for r in conn.execute(text(LATEST_STATUS_SQL)).mappings()}
    out = []
    for r in uptime:
        last = latest.get(r["name"])
        out.append({
            "name": r["name"],
            "host": r["host"],
            "total_checks": r["total_checks"],
            "uptime_pct": float(r["uptime_pct"]) if r["uptime_pct"] is not None else None,
            "avg_latency_ms": float(r["avg_latency_ms"]) if r["avg_latency_ms"] is not None else None,
            "up": bool(last["up"]) if last else None,
            "last_checked": _as_utc(last["checked_at"]).isoformat() if last else None,
            "last_error": last["error"] if last else None,
        })
    return out


def recent_incidents(engine: Engine, limit: int = 20) -> list[dict]:
    """Recent outages, newest first. Outages caused by a parent device (e.g. the
    terminals during a router outage) are listed under the parent's incident in
    `affected`, so one root cause is one row."""
    with engine.connect() as conn:
        # Fetch extra rows: several child incidents can fold into one row.
        rows = conn.execute(text(INCIDENTS_SQL), {"limit": limit * 10}).mappings().all()

    items = []
    for r in rows:
        start, end = _as_utc(r["started_at"]), _as_utc(r["ended_at"])
        items.append({
            "name": r["name"],
            "started_at": start,
            "ended_at": end,
            "last_error": r["last_error"],
            "caused_by": r["caused_by"],
            "affected": [],
        })

    def overlaps(parent, child):
        return (parent["started_at"] <= child["started_at"]
                and (parent["ended_at"] is None or child["started_at"] <= parent["ended_at"]))

    roots = []
    for it in items:
        parent = it["caused_by"] and next(
            (p for p in items if p["name"] == it["caused_by"] and overlaps(p, it)), None)
        if parent:
            parent["affected"].append(it["name"])
        else:
            roots.append(it)

    out = []
    for it in roots[:limit]:
        start, end = it["started_at"], it["ended_at"]
        out.append({
            "name": it["name"],
            "started_at": start.isoformat(),
            "ended_at": end.isoformat() if end else None,
            "duration_seconds": int(((end or now()) - start).total_seconds()),
            "ongoing": end is None,
            "last_error": it["last_error"],
            "caused_by": it["caused_by"],
            "affected": sorted(it["affected"]),
        })
    return out
