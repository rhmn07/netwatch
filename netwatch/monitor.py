"""The monitoring loop: check every device, store results, track outages."""
from __future__ import annotations

import argparse
import logging
import os
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from . import db
from .alerts import send_alert
from .checks import CheckResult, run_check
from .config import Config, load_config

log = logging.getLogger("netwatch.monitor")


class StateTracker:
    """Turns raw check results into UP/DOWN transitions.

    A device goes DOWN only after `fail_threshold` failures in a row, so one
    dropped packet doesn't page anyone. It comes back UP on the first success.
    """

    def __init__(self, fail_threshold: int, initially_down: set[str] | None = None):
        self.fail_threshold = fail_threshold
        self.down: set[str] = set(initially_down or ())
        self.fail_streak: dict[str, int] = {}

    def update(self, result: CheckResult) -> str | None:
        """Return 'down', 'up', or None (no change)."""
        name = result.device
        if result.up:
            self.fail_streak[name] = 0
            if name in self.down:
                self.down.discard(name)
                return "up"
            return None
        self.fail_streak[name] = self.fail_streak.get(name, 0) + 1
        if name not in self.down and self.fail_streak[name] >= self.fail_threshold:
            self.down.add(name)
            return "down"
        return None


def _root_down_parent(name: str, parents: dict[str, str | None], down: set[str]) -> str | None:
    """Walk up the depends_on chain; return the highest ancestor that is down, if any."""
    found, seen = None, set()
    node = parents.get(name)
    while node and node not in seen:
        seen.add(node)
        if node in down:
            found = node
        node = parents.get(node)
    return found


def run_cycle(engine, config: Config, ids: dict[str, int], tracker: StateTracker,
              alert: Callable[[str], None] = send_alert,
              suppressed: set[str] | None = None) -> list[CheckResult]:
    """Check every device once. Outages are always recorded, but if a device's
    parent (e.g. the router) is down, the child's alert is folded into the
    parent's alert instead of sending one message per terminal."""
    suppressed = suppressed if suppressed is not None else set()
    parents = {d.name: d.depends_on for d in config.devices}
    with ThreadPoolExecutor(max_workers=min(16, len(config.devices))) as pool:
        results = list(pool.map(lambda d: run_check(d, config.timeout_seconds), config.devices))
    at = db.now()
    changes = {r.device: tracker.update(r) for r in results}

    went_down = [r for r in results if changes[r.device] == "down"]
    affected: dict[str, list[str]] = {}
    cause_of: dict[str, str] = {}
    for r in went_down:
        cause = _root_down_parent(r.device, parents, tracker.down)
        if cause:
            affected.setdefault(cause, []).append(r.device)
            cause_of[r.device] = cause
            suppressed.add(r.device)

    with engine.begin() as conn:
        for r in results:
            device_id = ids[r.device]
            db.record_check(conn, device_id, r, at)
            change = changes[r.device]
            if change == "down":
                cause = cause_of.get(r.device)
                db.open_incident(conn, device_id, at, r.error, ids[cause] if cause else None)
                if r.device in suppressed:
                    log.info("%s is down; alert folded into its parent's", r.device)
                    continue
                msg = f"🔴 {r.device} is DOWN ({r.error or 'no response'})"
                if affected.get(r.device):
                    msg += f". Also unreachable because of it: {', '.join(affected[r.device])}"
                alert(msg)
            elif change == "up":
                db.close_incident(conn, device_id, at)
                if r.device in suppressed:
                    suppressed.discard(r.device)
                    continue
                alert(f"🟢 {r.device} is back UP ({r.latency_ms} ms)")
    # A child that failed after its parent was already down: report it under the parent too.
    for cause, kids in affected.items():
        if changes.get(cause) != "down":
            alert(f"🔴 {', '.join(kids)} unreachable (because {cause} is down)")
    return results


def send_heartbeat(url: str | None) -> None:
    """Tell an outside service (e.g. healthchecks.io) "I'm still running".
    If the heartbeats stop because this PC is off or frozen, that service alerts you."""
    if not url:
        return
    try:
        urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": "netwatch"}), timeout=5
        ).close()
    except Exception as e:
        log.warning("heartbeat failed: %s", e)


def monitor_forever(config_path: str, engine=None, stop: threading.Event | None = None,
                    once: bool = False) -> None:
    config = load_config(config_path)
    engine = engine or db.get_engine()
    stop = stop or threading.Event()
    ids = db.sync_devices(engine, config.devices)
    id_to_name = {v: k for k, v in ids.items()}
    already_down = {id_to_name[i] for i in db.open_incident_device_ids(engine) if i in id_to_name}
    tracker = StateTracker(config.fail_threshold, already_down)
    suppressed: set[str] = set()
    heartbeat_url = os.environ.get("HEARTBEAT_URL")
    log.info("monitoring %d devices every %ss", len(config.devices), config.interval_seconds)

    while not stop.is_set():
        started = time.monotonic()
        try:
            results = run_cycle(engine, config, ids, tracker, suppressed=suppressed)
            log.info("cycle done: %d/%d up", sum(r.up for r in results), len(results))
            send_heartbeat(heartbeat_url)
        except Exception:  # e.g. database locked for a moment: log it and keep monitoring
            log.exception("check cycle failed")
        if once:
            return
        stop.wait(max(0.0, config.interval_seconds - (time.monotonic() - started)))


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="NetWatch monitor")
    p.add_argument("--config", default="devices.yaml")
    p.add_argument("--once", action="store_true", help="run one check cycle and exit")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    monitor_forever(args.config, once=args.once)


if __name__ == "__main__":
    main()
