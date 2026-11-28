from netwatch.checks import check_tcp, run_check
from netwatch.config import Device


def test_tcp_up(listening_port):
    up, latency, err = check_tcp("127.0.0.1", listening_port, 1)
    assert up and latency is not None and err is None


def test_tcp_down(closed_port):
    up, latency, err = check_tcp("127.0.0.1", closed_port, 1)
    assert not up and latency is None and err == "Connection refused"


def test_run_check_tcp(listening_port):
    r = run_check(Device("POS-1", "127.0.0.1", "tcp", listening_port), 1)
    assert r.device == "POS-1" and r.up


from netwatch.checks import _ping_cmd, _ping_succeeded

WIN_OK = "Reply from 192.168.1.20: bytes=32 time=2ms TTL=64"
WIN_UNREACHABLE = "Reply from 192.168.1.5: Destination host unreachable."


def test_windows_ping_command():
    assert _ping_cmd("10.0.0.1", 2, "Windows") == ["ping", "-n", "1", "-w", "2000", "10.0.0.1"]


def test_windows_ping_needs_a_real_reply():
    assert _ping_succeeded(0, WIN_OK, "Windows")
    # Windows exits 0 here even though the device never answered
    assert not _ping_succeeded(0, WIN_UNREACHABLE, "Windows")
    assert not _ping_succeeded(1, "Request timed out.", "Windows")


def test_unix_ping():
    assert _ping_cmd("10.0.0.1", 2, "Linux")[:3] == ["ping", "-c", "1"]
    assert _ping_succeeded(0, "", "Linux") and not _ping_succeeded(1, "", "Linux")


def test_readable_errors():
    import socket

    from netwatch.checks import describe_error

    assert describe_error(ConnectionRefusedError(61, "Connection refused")) == "Connection refused"
    assert describe_error(TimeoutError()) == "Timed out"
    assert describe_error(socket.gaierror(8, "nodename nor servname provided")) == "DNS lookup failed"
    assert describe_error(OSError(65, "no route to host")) == "No route to host"
