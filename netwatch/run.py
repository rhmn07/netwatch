"""Run the monitor and the dashboard together in one process.

This is the easiest way to run NetWatch on a single Windows PC without Docker:
    python -m netwatch.run --config devices.yaml
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from waitress import serve

from . import db
from .monitor import monitor_forever
from .web import create_app

log = logging.getLogger("netwatch")


def load_dotenv(path: str | Path = ".env") -> None:
    """Read KEY=value lines from .env into the environment (existing variables win)."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def setup_logging(log_file: str) -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    file_handler = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)
    if sys.stderr is not None:  # pythonw.exe (background on Windows) has no console
        console = logging.StreamHandler()
        console.setFormatter(fmt)
        root.addHandler(console)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="NetWatch: monitor + dashboard")
    p.add_argument("--config", default="devices.yaml")
    p.add_argument("--host", default=os.environ.get("NETWATCH_HOST", "127.0.0.1"),
                   help="127.0.0.1 = dashboard only on this PC (default); 0.0.0.0 = whole store network")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    p.add_argument("--log-file", default="netwatch.log")
    args = p.parse_args(argv)

    load_dotenv()
    setup_logging(args.log_file)
    engine = db.get_engine()

    threading.Thread(
        target=monitor_forever, args=(args.config, engine), name="monitor", daemon=True
    ).start()
    log.info("dashboard on http://%s:%d", "localhost" if args.host == "127.0.0.1" else args.host, args.port)
    serve(create_app(engine), host=args.host, port=args.port, threads=4)


if __name__ == "__main__":
    main()
