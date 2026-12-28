"""The daemon's session state machine (12-28): every transition in the table, events a phase ignores, and the
keypad's order. Runs without a daemon: python3 tests/test_states.py"""
import importlib.util
import sys
import time
from pathlib import Path

spec = importlib.util.spec_from_file_location("agentdeck", Path(__file__).parent.parent / "daemon" / "agentdeck.py")
ad = importlib.util.module_from_spec(spec)
sys.argv = ["agentdeck"]
spec.loader.exec_module(ad)

fails = 0


def check(name, ok, info=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {info}"))
    fails += not ok


def sess(phase, slot=1, since=0.0, active=0.0):
    return {"phase": phase, "since": since, "active": active, "slot": slot, "blocked": None}


# every phase x every event: the result is the table's, or unchanged
phases = [ad.IDLE, ad.WORKING, ad.WAIT_KEYPAD, ad.WAIT_APP, ad.ASKED, ad.ERROR, ad.ERROR_SEEN, ad.DONE_UNREAD,
          ad.DONE_READ]
for ev, t in ad.TRANSITIONS.items():
    for ph in phases:
        s = sess(ph)
        ad.step(s, ev)
        want = t.get(ph, t.get(ad.ANY, ph))
        check(f"{ph} --{ev}--> {want}", s["phase"] == want, s["phase"])

# a whole turn
s = sess(ad.IDLE)
for ev, want in [("prompt", ad.WORKING), ("request_held", ad.WAIT_KEYPAD), ("handed_back", ad.WAIT_APP),
                 ("answered", ad.WORKING), ("reply", ad.DONE_UNREAD), ("seen", ad.DONE_READ),
                 ("asked", ad.ASKED), ("tool", ad.WORKING), ("failed", ad.ERROR), ("seen", ad.ERROR_SEEN)]:
    ad.step(s, ev)
    check(f"turn: {ev} -> {want}", s["phase"] == want, s["phase"])

# asked clears its message when it moves on
s = sess(ad.DONE_READ)
s["blocked"] = "要我继续吗？"
ad.step(s, "asked")
ad.step(s, "prompt")
check("leaving asked clears the question", s["blocked"] is None and s["phase"] == ad.WORKING)

# seen does not touch what is not a result
for ph in (ad.WORKING, ad.WAIT_KEYPAD, ad.WAIT_APP, ad.ASKED, ad.IDLE):
    s = sess(ph)
    check(f"seen leaves {ph} alone", not ad.step(s, "seen") and s["phase"] == ph)

# the order: waiting (oldest first), errors, new results, read results, running, idle; recent first inside those
now = time.time()
pool = [sess(ad.IDLE, 1, active=now), sess(ad.WORKING, 2, active=now - 5), sess(ad.WORKING, 3, active=now - 1),
        sess(ad.DONE_READ, 4, active=now), sess(ad.DONE_UNREAD, 5, active=now - 50), sess(ad.ERROR, 6),
        sess(ad.ASKED, 7, since=now - 10), sess(ad.WAIT_KEYPAD, 8, since=now - 1), sess(ad.WAIT_KEYPAD, 9, since=now - 9),
        sess(ad.ERROR_SEEN, 10, active=now - 100)]
order = [x["slot"] for x in sorted(pool, key=ad.priority)]
check("keypad order", order == [9, 8, 7, 6, 5, 4, 10, 3, 2, 1], order)

# what the keypad is told
check("waiting phases show amber", all(ad.VIEW[p][0] == "perm" for p in (ad.WAIT_KEYPAD, ad.WAIT_APP, ad.ASKED)))
check("unread only on new results and errors", [p for p in phases if ad.VIEW[p][1]] == [ad.ERROR, ad.DONE_UNREAD])

print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
