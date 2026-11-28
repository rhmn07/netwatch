"""Reachability checks. These only test whether a device answers;
they never read traffic or payment data."""
from __future__ import annotations

import platform
import socket
import subprocess
import time
from dataclasses import dataclass

from .config import Device


@dataclass(frozen=True)
class CheckResult:
    device: str
    up: bool
    latency_ms: float | None
    error: str | None = None


def check_tcp(host: str, port: int, timeout: float) -> tuple[bool, float | None, str | None]:
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, (time.perf_counter() - start) * 1000, None
    except OSError as e:
        return False, None, f"{type(e).__name__}: {e}"


def _ping_cmd(host: str, timeout: float, system: str | None = None) -> list[str]:
    system = system or platform.system()
    if system == "Windows":  # -n count, -w timeout in milliseconds
        return ["ping", "-n", "1", "-w", str(int(timeout * 1000)), host]
    if system == "Darwin":  # macOS: -W is milliseconds
        return ["ping", "-c", "1", "-W", str(int(timeout * 1000)), host]
    return ["ping", "-c", "1", "-W", str(max(1, int(timeout))), host]  # Linux: seconds


def _ping_succeeded(returncode: int, stdout: str, system: str | None = None) -> bool:
    system = system or platform.system()
    if system == "Windows":
        # Windows ping exits 0 even for "Destination host unreachable" (that reply
        # comes from the router, not the device). Only a real echo reply has "TTL=".
        return returncode == 0 and "TTL=" in stdout.upper()
    return returncode == 0


def check_ping(host: str, timeout: float) -> tuple[bool, float | None, str | None]:
    start = time.perf_counter()
    # On Windows, keep ping from flashing a console window when run in the background.
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            _ping_cmd(host, timeout), capture_output=True, text=True, timeout=timeout + 1,
            creationflags=flags,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        return False, None, type(e).__name__
    if _ping_succeeded(proc.returncode, proc.stdout):
        return True, (time.perf_counter() - start) * 1000, None
    return False, None, "no reply"


def run_check(device: Device, timeout: float) -> CheckResult:
    if device.type == "tcp":
        up, latency, err = check_tcp(device.host, device.port, timeout)
    else:
        up, latency, err = check_ping(device.host, timeout)
    return CheckResult(device.name, up, round(latency, 2) if latency else None, err)
