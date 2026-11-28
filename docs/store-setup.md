# Store setup checklist (store Windows PC)

NetWatch runs on the **store Windows PC** and watches:

- Router
- Internet and Clover's servers
- Clover Station
- Money transfer PC

The store PC doesn't monitor itself. The heartbeat in step 5 covers that.

## 0. Get the owner's OK

Tell the owner what NetWatch does: it checks every 30 seconds whether each device is on and connected. It never reads sales, card or money transfer data. Get a clear yes before installing anything.

## 1. Keep the store PC awake

NetWatch only works while the PC is on and awake. With the owner's OK, go to **Settings → System → Power** and set **"When plugged in, put my device to sleep after"** to **Never**. Turning the screen off is fine.

NetWatch starts when someone **logs in** to Windows. If the PC restarts (for example after Windows updates), someone has to log in again before NetWatch runs. If the PC already logs in automatically, nothing else is needed.

## 2. Find each device's IP

- **Router:** on the store PC, open Command Prompt and run `ipconfig`. The router's IP is the **Default Gateway**.
- **Clover Station:** on the Clover, go to **Settings → Network** (or Wi-Fi/Ethernet) and look for the IP address.
- **Money transfer PC:** find it in the router's admin page (type the router's IP into a browser, then look for "connected devices" or "DHCP clients"). That way you don't have to touch the PC.

In the router's admin page, give the Clover Station and the money transfer PC a **DHCP reservation** (also called "static lease" or "address reservation") so their IPs don't change. This changes a router setting, so ask the owner first.

Put the IPs in `devices.yaml`.

## 3. Test that each device answers ping

In Command Prompt on the store PC:

```
ping 192.168.1.20
```

A working device sends back `Reply from 192.168.1.20: bytes=32 time=2ms TTL=64`.

- **Router:** almost always answers.
- **Clover Station:** probably answers. If it doesn't, tell Claude so we can look for another check.
- **Money transfer PC:** **don't change any settings on it.** These machines are often locked down by the money transfer company for compliance, and Windows blocks ping by default. If it doesn't answer, either:
  - ask the money transfer company's support whether they allow ping on the local network, or
  - remove it from `devices.yaml` for now.

`Destination host unreachable` counts as **no answer**. NetWatch treats it that way too.

## 4. Discord alerts

1. Create a private Discord server, or use one you own, and add a channel like `#store-alerts`.
2. In the channel settings, go to **Integrations → Webhooks → New Webhook** and copy the URL.
3. Copy `.env.example` to `.env` and paste the URL after `DISCORD_WEBHOOK_URL=`.

Treat the webhook URL like a password. Anyone who has it can post in your channel.

## 5. Heartbeat: get an alert if the store PC itself goes down

If the store PC is off or frozen, NetWatch can't send alerts. A free outside service can watch for that:

1. Sign up at healthchecks.io (free plan) and create a check with **Period: 5 minutes** and **Grace: 5 minutes**.
2. Copy its ping URL into `.env` as `HEARTBEAT_URL=...`.
3. In healthchecks.io, under **Integrations**, add the same Discord webhook.

NetWatch pings that URL after every round of checks. If the pings stop, healthchecks.io alerts you.

## 6. Install

1. Install **Python 3.12 or newer** from python.org. Tick **"Add python.exe to PATH"** during install.
2. Copy the `netwatch` folder onto the store PC, for example to `C:\netwatch`. Make sure `devices.yaml` and `.env` are in it.
3. Open **PowerShell** in that folder and run:

   ```
   powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
   ```

   This creates a Python environment and checks `devices.yaml`. It also sets NetWatch to start in the background at every login and to restart if it crashes, then opens the dashboard at http://localhost:8000.

Useful commands:

```
powershell -ExecutionPolicy Bypass -File scripts\windows\status.ps1      # is it running? last log lines
powershell -ExecutionPolicy Bypass -File scripts\windows\uninstall.ps1   # stop and remove it
```

The data lives in `netwatch.db` and the logs in `netwatch.log`, both in the same folder.

The dashboard opens only on the store PC itself, which is the safe default. To view it from your phone on the store Wi-Fi, add `NETWATCH_HOST=0.0.0.0` to `.env`. Windows will ask whether to allow it through the firewall; choose **Private networks only**. Anyone on the store Wi-Fi could then see the dashboard, so do this only if customers aren't on that Wi-Fi.

## 7. Test it once

During a quiet moment, and with the owner's OK, unplug the Clover Station's network cable or turn off its Wi-Fi. Within about a minute you should get a 🔴 alert in Discord. When you plug it back in, you should get a 🟢 alert. If both arrive, it's working.
