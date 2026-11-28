import pytest

from netwatch.config import load_config


def write(tmp_path, text):
    p = tmp_path / "devices.yaml"
    p.write_text(text)
    return p


def test_loads_example_file():
    cfg = load_config("devices.example.yaml")
    assert len(cfg.devices) == 8
    assert cfg.devices[3].name == "Clover Station 1" and cfg.devices[3].depends_on == "Router"
    assert cfg.fail_threshold == 2


@pytest.mark.parametrize("body, msg", [
    ("devices: []", "no devices"),
    ("devices: [{name: A}]", "required"),
    ("devices: [{name: A, host: h, type: snmp}]", "type must be"),
    ("devices: [{name: A, host: h, type: tcp}]", "port"),
    ("devices: [{name: A, host: h}, {name: A, host: i}]", "duplicate"),
    ("devices: [{name: A, host: h, depends_on: Nope}]", "not a configured device"),
    ("devices: [{name: A, host: h, depends_on: A}]", "itself"),
])
def test_rejects_bad_config(tmp_path, body, msg):
    with pytest.raises(ValueError, match=msg):
        load_config(write(tmp_path, body))
