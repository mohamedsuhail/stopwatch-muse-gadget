#!/usr/bin/env python3
"""End-to-end test of Charm's call with Muse, on a flashed Charm, over its serial port.

    uv run --no-project --with pyserial python scripts/e2e_call.py [PORT]          # one call (~40 s)
    uv run --no-project --with pyserial python scripts/e2e_call.py [PORT] --all    # also a click and a reboot (~2 min)

It presses talk the way a person would (a long press over serial: "d", then "u"), checks the
call connects and goes live, waits a while in it, presses again to hang up, and checks the call
ends cleanly. Speech can't be fed into a call over serial, so what Muse hears and says is for a
person to check; the log's own lines are checked here. --all also checks that a click only
shows the hint (no call), and that a call works straight after a reboot.

It needs Charm idle (nobody using it), on Wi-Fi and set up with Muse. Each call is a real call
to Muse, so keep runs few.
"""
import argparse, re, sys, threading, time

import serial

ap = argparse.ArgumentParser()
ap.add_argument("port", nargs="?", default="/dev/cu.usbmodem101")
ap.add_argument("--all", action="store_true", help="also a click and a call after a reboot")
args = ap.parse_args()

ser = serial.Serial(args.port, 115200, timeout=0.2)
log = bytearray()
lock = threading.Lock()
running = True


def reader():
    while running:
        data = ser.read(4096)
        if data:
            with lock:
                log.extend(data)


threading.Thread(target=reader, daemon=True).start()


def text_from(mark):
    with lock:
        return log[mark:].decode(errors="replace")


def mark():
    with lock:
        return len(log)


def wait_for(pattern, since, timeout):
    """The first match of `pattern` after `since`, or None after `timeout` s."""
    end = time.time() + timeout
    while time.time() < end:
        m = re.search(pattern, text_from(since))
        if m:
            return m
        time.sleep(0.2)
    return None


def send(data):
    ser.write(data)
    ser.flush()


def press(hold):
    send(b"d")
    time.sleep(hold)
    send(b"u")


results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{'  - ' + detail if detail else ''}", flush=True)


def call(label, stay=20):
    """A long press, `stay` s in the call, a press to hang up."""
    send(b"w")   # awake
    time.sleep(1)
    m0 = mark()
    press(0.9)
    calling = wait_for(r"muse_call: calling", m0, 10)
    check(f"{label}: the long press calls Muse", calling)
    if not calling:
        return
    live = wait_for(r"call \S+ live after (\d+) ms", m0, 20)
    check(f"{label}: the call goes live", live, live and f"after {live.group(1)} ms")
    if not live:
        return
    time.sleep(stay)
    m1 = mark()
    press(0.1)
    ended = wait_for(r"call \S+ ended: ([^;\n]+)", m1, 25)
    check(f"{label}: a press hangs up", ended and "CALL ENDED" in ended.group(1), ended and ended.group(1))
    stats = wait_for(r"(\d+) dropped, (\d+) bad audio, (\d+) bad lines", m1, 5)
    check(f"{label}: no audio dropped or garbled", stats and stats.groups() == ("0", "0", "0"),
          stats and stats.group(0))


time.sleep(3)
start = mark()
print("== call ==", flush=True)
call("call")

if args.all:
    print("\n== a click ==", flush=True)
    send(b"w")
    time.sleep(1)
    m0 = mark()
    press(0.1)
    time.sleep(4)
    check("a click doesn't call", not re.search(r"muse_call: calling", text_from(m0)))

    print("\n== straight after a reboot ==", flush=True)
    m0 = mark()
    ser.dtr = False   # the USB serial's reset
    ser.rts = True
    time.sleep(0.2)
    ser.rts = False
    up = wait_for(r"setup=done wifi=up", m0, 40)
    check("Charm comes back up", up)
    time.sleep(3)
    call("after a reboot", stay=10)

whole = text_from(start)
mins = [int(x) for x in re.findall(r"min=(\d+)K", whole)]
check("internal RAM never ran out", not mins or min(mins) > 4, mins and f"lowest {min(mins)} K")
errors = re.findall(r"E \(\d+\) [^\n]*", whole)
check("no error lines", not errors, "; ".join(errors[:3]))

running = False
with open("/tmp/e2e_call.log", "wb") as f:
    with lock:
        f.write(log)
failed = [n for n, ok, _ in results if not ok]
print(f"\n{len(results) - len(failed)} of {len(results)} passed; the watch's log is in /tmp/e2e_call.log")
sys.exit(1 if failed else 0)
