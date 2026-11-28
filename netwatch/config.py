"""Load and validate the devices file."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

VALID_TYPES = {"tcp", "ping"}


@dataclass(frozen=True)
class Device:
    name: str
    host: str
    type: str = "ping"
    port: int | None = None
    depends_on: str | None = None  # e.g. POS terminals depend on the router


@dataclass(frozen=True)
class Config:
    devices: list[Device]
    interval_seconds: int = 30
    timeout_seconds: float = 2.0
    fail_threshold: int = 2
    extra: dict = field(default_factory=dict)


def load_config(path: str | Path) -> Config:
    raw = yaml.safe_load(Path(path).read_text()) or {}
    devices = []
    names = set()
    for i, d in enumerate(raw.get("devices") or []):
        name, host = d.get("name"), d.get("host")
        dtype = d.get("type", "ping")
        if not name or not host:
            raise ValueError(f"device #{i + 1}: 'name' and 'host' are required")
        if dtype not in VALID_TYPES:
            raise ValueError(f"{name}: type must be one of {sorted(VALID_TYPES)}")
        if dtype == "tcp" and not d.get("port"):
            raise ValueError(f"{name}: tcp checks need a 'port'")
        if name in names:
            raise ValueError(f"duplicate device name: {name}")
        names.add(name)
        devices.append(Device(name=name, host=str(host), type=dtype, port=d.get("port"),
                              depends_on=d.get("depends_on")))
    if not devices:
        raise ValueError("no devices configured")
    for d in devices:
        if d.depends_on is not None and d.depends_on not in names:
            raise ValueError(f"{d.name}: depends_on '{d.depends_on}' is not a configured device")
        if d.depends_on == d.name:
            raise ValueError(f"{d.name}: a device cannot depend on itself")
    return Config(
        devices=devices,
        interval_seconds=int(raw.get("interval_seconds", 30)),
        timeout_seconds=float(raw.get("timeout_seconds", 2)),
        fail_threshold=int(raw.get("fail_threshold", 2)),
    )
