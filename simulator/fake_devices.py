"""Fake store network for demos and testing.

Opens one TCP listener per fake device. With --chaos, a random device
"crashes" every so often and comes back after a while, so you can watch
NetWatch detect the outage, alert, and record the recovery.
"""
from __future__ import annotations

import argparse
import random
import socket
import threading
import time

DEVICES = {
    "Router": 9001, "Back-office server": 9002,
    "Clover Station 1": 9011, "Clover Station 2": 9012,
    "Clover Mini 1": 9013, "Clover Mini 2": 9014,
}


class FakeDevice:
    def __init__(self, name: str, host: str, port: int):
        self.name, self.host, self.port = name, host, port
        self.sock: socket.socket | None = None
        self.lock = threading.Lock()

    def start(self):
        with self.lock:
            if self.sock:
                return
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((self.host, self.port))
            s.listen()
            self.sock = s
        threading.Thread(target=self._accept, args=(s,), daemon=True).start()

    def _accept(self, s: socket.socket):
        while True:
            try:
                conn, _ = s.accept()
                conn.close()
            except OSError:
                return  # socket was closed: device is "down"

    def stop(self):
        with self.lock:
            if self.sock:
                self.sock.close()
                self.sock = None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bind", default="127.0.0.1")
    p.add_argument("--chaos", action="store_true", help="randomly take devices down")
    p.add_argument("--down", nargs="*", default=[], help="device names to start in a down state")
    args = p.parse_args()

    fakes = {n: FakeDevice(n, args.bind, port) for n, port in DEVICES.items()}
    for name, f in fakes.items():
        if name not in args.down:
            f.start()
    print(f"fake devices listening on {args.bind}: " +
          ", ".join(f"{n}:{p}" for n, p in DEVICES.items() if n not in args.down), flush=True)

    while True:
        if not args.chaos:
            time.sleep(3600)
            continue
        time.sleep(random.uniform(20, 45))
        # Usually one terminal fails; sometimes the router fails and takes everything with it.
        if random.random() < 0.25:
            victims = list(fakes.values())
            print("[chaos] router outage: everything goes down", flush=True)
        else:
            victims = [random.choice([f for n, f in fakes.items() if n != "Router"])]
            print(f"[chaos] taking {victims[0].name} down", flush=True)
        for v in victims:
            v.stop()
        time.sleep(random.uniform(15, 40))
        print("[chaos] bringing " + ", ".join(v.name for v in victims) + " back", flush=True)
        for v in victims:
            v.start()


if __name__ == "__main__":
    main()
