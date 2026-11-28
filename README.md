# NetWatch

Uptime monitoring and outage alerts for a small retail network: router, internet link, back-office server and Clover POS terminals.

I run IT for a supermarket. Before this tool, the first sign of a network or POS problem was usually a cashier saying a terminal had stopped working. NetWatch checks every device on a schedule, records the results in PostgreSQL, sends an alert when something goes down, and shows uptime and incident history on a dashboard.

![dashboard](docs/dashboard.jpg)

## Features

- **Reachability checks**: ICMP ping or a TCP port check per device, run in parallel. They only test whether a device answers. They never read traffic or payment data.
- **Fewer false alarms**: a device is marked DOWN only after N failures in a row (configurable), so one dropped packet doesn't send an alert.
- **One alert per root cause**: each device can name a parent (`depends_on`). When the router goes down, you get one alert naming every terminal that became unreachable, not six separate messages. Each outage is still recorded.
- **Store problem or ISP problem?**: separate checks for the internet link and Clover's cloud. If those fail while the terminals still answer, the internet is down, not the POS.
- **Incident tracking**: each outage is stored with its start time, end time and last error, and outages still open are picked up again if the monitor restarts.
- **Heartbeat**: optional `HEARTBEAT_URL` (e.g. healthchecks.io) alerts you if NetWatch itself stops running.
- **Alerts**: every alert is logged. If `DISCORD_WEBHOOK_URL` is set, alerts are also posted to Discord.
- **SQL reporting**: uptime %, average latency and incident history come from plain SQL queries (see `netwatch/db.py`).
- **Dashboard and JSON API**: `/`, `/api/status?hours=24`, `/api/incidents`, `/healthz`.
- **Deployment**: Docker Compose (PostgreSQL + monitor + web), a container that runs as a non-root user, and GitHub Actions CI that runs the tests on both SQLite and PostgreSQL.

## Architecture

```
devices.yaml ──► monitor (Python) ──► PostgreSQL ◄── web (Flask + Gunicorn) ──► dashboard / API
                    │
                    └──► alerts (log + Discord webhook)
```

| Table       | Purpose                                         |
|-------------|-------------------------------------------------|
| `devices`   | What is monitored (name, host, check type, port)|
| `checks`    | One row per check: up/down, latency, error      |
| `incidents` | One row per outage; `ended_at` is NULL while ongoing |

## Try the demo (no hardware needed)

A simulator starts 6 fake devices and takes a random one down every ~30 seconds.

```bash
./scripts/demo.sh
```

Then open http://localhost:8000.

With Docker:

```bash
DEVICES_FILE=devices.docker-demo.yaml docker compose --profile demo up --build
```

## Run it on a real network

**On one Windows PC (no Docker):** copy `devices.example.yaml` to `devices.yaml` and `.env.example` to `.env`, then:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
```

This runs the monitor and dashboard as one background process (`python -m netwatch.run`) using SQLite, and starts it at every login. See [docs/store-setup.md](docs/store-setup.md).

**With Docker (Linux / Raspberry Pi):**

```bash
cp devices.example.yaml devices.yaml   # edit IPs for your network
docker compose up -d --build
```

It runs well on a Raspberry Pi or any small Linux box on the store network. Get approval from whoever owns the network before monitoring it.

## Clover POS notes

Clover terminals (Station, Mini, Flex) connect to the store network over Wi-Fi or Ethernet, and need the internet to reach Clover's servers to take card payments. NetWatch never connects to a Clover payment service. It only checks:

1. **Do the terminals answer on the store network?** It pings each terminal's LAN IP. Give each terminal a DHCP reservation so its IP doesn't change. Confirm with `ping <ip>` that the terminals answer ping before relying on this check.
2. **Can the store reach the internet and Clover?** It opens a TCP connection to a public DNS server and to `www.clover.com:443`. This also tests DNS.

Clover does not publish an official list of the domains and ports its terminals use, so this checks reachability of the public Clover site, not the payment endpoints themselves. See `devices.example.yaml` for a full Clover setup.

## Tests

```bash
.venv/bin/pytest -v                                                  # SQLite
TEST_DATABASE_URL=postgresql://user:pass@localhost/db .venv/bin/pytest   # PostgreSQL
```

The tests cover config validation, real TCP checks against local sockets, the UP/DOWN state machine, a full outage-and-recovery cycle through the database, and the API.

## Stack

Python · Flask · SQLAlchemy · PostgreSQL · SQLite · Docker Compose · Gunicorn · GitHub Actions · Bash · pytest
