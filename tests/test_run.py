import os

from netwatch.run import load_dotenv


def test_load_dotenv(tmp_path, monkeypatch):
    monkeypatch.delenv("NW_A", raising=False)
    monkeypatch.setenv("NW_B", "from-env")
    f = tmp_path / ".env"
    f.write_text('# comment\nNW_A="https://x/y?z=1"\nNW_B=from-file\n\nnot a line\n', encoding="utf-8-sig")
    load_dotenv(f)
    assert os.environ["NW_A"] == "https://x/y?z=1"
    assert os.environ["NW_B"] == "from-env"  # real environment variables win


def test_heartbeat_sent_each_cycle(engine, listening_port, tmp_path, monkeypatch):
    import netwatch.monitor as m

    calls = []
    monkeypatch.setattr(m, "send_heartbeat", calls.append)
    monkeypatch.setenv("HEARTBEAT_URL", "https://hc.example/abc")
    cfg = tmp_path / "devices.yaml"
    cfg.write_text(f"devices: [{{name: R, host: 127.0.0.1, type: tcp, port: {listening_port}}}]")
    m.monitor_forever(str(cfg), engine, once=True)
    assert calls == ["https://hc.example/abc"]
