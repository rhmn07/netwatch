"""Alert delivery. Every alert is logged; if DISCORD_WEBHOOK_URL is set it is
also posted to Discord (works for Slack-compatible webhooks too via 'text')."""
from __future__ import annotations

import json
import logging
import os
import urllib.request

log = logging.getLogger("netwatch.alerts")


def send_alert(message: str) -> None:
    log.warning("ALERT: %s", message)
    url = os.environ.get("DISCORD_WEBHOOK_URL")
    if not url:
        return
    body = json.dumps({"content": message, "text": message}).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json", "User-Agent": "netwatch"}
    )
    try:
        urllib.request.urlopen(req, timeout=5).close()
    except Exception as e:  # an alert failure must never crash the monitor
        log.error("could not deliver alert: %s", e)
