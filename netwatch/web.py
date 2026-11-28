"""Read-only dashboard and JSON API."""
from __future__ import annotations

import os

from flask import Flask, jsonify, render_template, request

from . import db


def create_app(engine=None) -> Flask:
    app = Flask(__name__)
    engine = engine or db.get_engine()

    def hours_arg() -> int:
        try:
            return max(1, min(24 * 30, int(request.args.get("hours", 24))))
        except ValueError:
            return 24

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/status")
    def status():
        return jsonify(devices=db.uptime_report(engine, hours_arg()), window_hours=hours_arg())

    @app.get("/api/incidents")
    def incidents():
        return jsonify(incidents=db.recent_incidents(engine))

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    return app


if __name__ == "__main__":
    create_app().run(host=os.environ.get("NETWATCH_HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8000)))
