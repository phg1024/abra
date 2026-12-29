#!/usr/bin/env python3
"""Hardware check of the v2 keypad's USB microphone ("Abra Mic"), with the keypad plugged in and Abra (the daemon) running.

  python3 tests/test_usbmic.py            # 8 open/close rounds
  python3 tests/test_usbmic.py --rounds 20

What it checks, all through things that need no microphone permission:
  - macOS lists Abra Mic as a one-channel 48 kHz input;
  - opening the stream with ffmpeg and closing it again, round after round, never hangs (each round has a hard
    timeout) and never makes the keypad reboot (its uptime only grows, no new watchdog line in the daemon log).
    This is the 12-26 bug: the second open panicked the USB stack;
  - while a stream is open the keypad hands the Mac about 48000 samples a second (heartbeat "mn" over "mms"), and the
    recording is the right length (48000 frames a second);
  - the level the keypad measures ("mlv", RMS before the mic switch mutes) is above a dead line and below clipping.
The recording itself is not checked for sound: a process without microphone permission gets silence from macOS.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from pathlib import Path

TOKEN = (Path.home() / ".config/agentdeck/token").read_text().strip()
LOG = Path.home() / "Library/Logs/agentdeck.log"
URL = "http://127.0.0.1:47823/state"
FFMPEG = os.environ.get("FFMPEG") or "ffmpeg"
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


def keypad():
    req = urllib.request.Request(URL, headers={"X-Agentdeck-Token": TOKEN})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.load(r)["keypad"]


def watchdog_lines():
    try:
        return LOG.read_text(errors="replace").count("rebooted by its watchdog")
    except FileNotFoundError:
        return 0


def avf_index(name):
    r = subprocess.run([FFMPEG, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                       capture_output=True, text=True)
    audio = r.stderr.split("audio devices", 1)[-1]
    m = re.search(r"\[(\d+)\] " + re.escape(name) + r"\s*$", audio, re.M)
    return m.group(1) if m else None


def record(idx, seconds, path, timeout):
    """ffmpeg from the device for `seconds`; returns (finished in time, seconds taken)."""
    t = time.time()
    p = subprocess.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "avfoundation", "-i", f":{idx}",
                          "-t", str(seconds), str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        p.wait(timeout=timeout)
        return p.returncode == 0, time.time() - t
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        return False, time.time() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=8)
    ap.add_argument("--seconds", type=float, default=5)
    a = ap.parse_args()

    k = keypad()
    check("keypad connected", bool(k.get("port")), k)
    fw = tuple(int(x) for x in str(k.get("fw") or "0").split("."))
    check("firmware has the USB mic (0.49+, 48 kHz)", fw >= (0, 49), k.get("fw"))
    if fails:
        sys.exit(1)

    prof = subprocess.run(["system_profiler", "SPAudioDataType"], capture_output=True, text=True).stdout
    blk = prof.split("Abra Mic:", 1)[1].split("\n\n", 2)[1] if "Abra Mic:" in prof else ""
    check("macOS lists Abra Mic", "Abra Mic:" in prof)
    check("Abra Mic: 1 input channel", "Input Channels: 1" in blk, blk.strip())
    check("Abra Mic: 48 kHz", "Current SampleRate: 48000" in blk, blk.strip())
    idx = avf_index("Abra Mic")
    check("ffmpeg sees Abra Mic", idx is not None)
    if fails:
        sys.exit(1)

    wd0, up0 = watchdog_lines(), k.get("up") or 0
    tmp = Path(tempfile.mkdtemp(prefix="abra-mic-test-"))
    rates, levels = [], []
    for r in range(1, a.rounds + 1):
        samples = []                                 # the keypad's heartbeats while this round streams
        stop = threading.Event()

        def poll():
            while not stop.wait(1.0):
                try:
                    samples.append(keypad())
                except Exception:
                    pass
        th = threading.Thread(target=poll, daemon=True)
        th.start()
        wav = tmp / f"r{r}.wav"
        done, took = record(idx, a.seconds, wav, timeout=a.seconds + 8)
        stop.set()
        th.join()
        check(f"round {r}: stream opened and closed in time", done, f"took {took:.1f} s")
        if done:
            with wave.open(str(wav)) as w:
                n, fr = w.getnframes(), w.getframerate()
            check(f"round {r}: recording is {a.seconds:g} s at 48 kHz", fr == 48000 and abs(n - fr * a.seconds) <= 480,
                  f"{n} frames at {fr} Hz")
        beats = []                                   # the poll can read the same heartbeat twice: keep each once
        for s in samples:
            key = (s.get("mn"), s.get("mms"), s.get("mlv"), s.get("up"))
            if not beats or key != beats[-1][0]:
                beats.append((key, s))
        live = [s for _, s in beats if (s.get("mn") or 0) > 0]
        full = live[1:-1]                            # drop the beats that saw the stream open or close part-way
        rates += [round(s["mn"] * 1000 / s["mms"]) for s in full if s.get("mms")]
        levels += [s.get("mlv") or 0 for s in full]
        time.sleep(0.5)                              # closed for a moment, then open again

    k = keypad()
    check("keypad still connected", bool(k.get("port")), k)
    check("keypad did not reboot (uptime grew)", (k.get("up") or 0) > up0, f"up {up0} -> {k.get('up')}")
    check("no new watchdog reboot in the daemon log", watchdog_lines() == wd0, f"{wd0} -> {watchdog_lines()}")
    check("samples per second while streaming 47800-48200",
          bool(rates) and all(47800 <= x <= 48200 for x in rates), rates)
    check("mic level alive and not clipping (RMS 20-20000)",
          bool(levels) and all(20 <= x <= 20000 for x in levels), levels)
    print(f"rates {min(rates, default=0)}-{max(rates, default=0)} /s, RMS {min(levels, default=0)}-{max(levels, default=0)}"
          f", {a.rounds} rounds")
    print("ALL OK" if not fails else f"{len(fails)} FAILED: {', '.join(fails)}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
