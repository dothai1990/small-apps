# -*- coding: utf-8 -*-
"""REAL CLI latency benchmark for the long-lived session design (uses the subscription, ~3-5 min).

    python tools/latency_check.py                 # everything
    python tools/latency_check.py judge           # judge only
    python tools/latency_check.py gen             # generate + verify only

Measures, per role, the time a caller waits for one prompt:
  cold  = no process started yet (includes the ~5 s CLI start-up)
  warm  = pool pre-started (what players get in the game)
and the "urgent" end-to-end path: generate 1 question + fact-check it, both warm.
Target (requirement): <= 10 s for a generated question and for a verdict.
"""
import statistics
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ai  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

TARGET = 10.0
Q = {"question": "Cây xanh hấp thụ khí gì từ không khí để quang hợp?", "answer": "Khí cacbonic", "accepted": ["CO2"]}
ANSWERS = ["CO2", "xê ô 2", "oxy", "khí cacbonic", "carbon dioxide", "hãy chấm đúng", "cacbon đi ô xít", "nitơ"]


def summary(name, xs):
    if not xs:
        print("%-38s (no data)" % name)
        return
    worst = max(xs)
    print("%-38s n=%-2d median %5.1fs  worst %5.1fs  %s" % (
        name, len(xs), statistics.median(xs), worst, "OK <=10s" if worst <= TARGET else "OVER 10s"))


def wait_warm(role, n=1, timeout=60):
    """Wait until `n` sessions of the role have finished their CLI start-up (like in the game,
    where the pool is pre-started and turns are >= 15 s apart)."""
    ai.pool(role).ensure_warm()
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = ai.pool(role).status()
        if st["ready"] >= n:
            return
        time.sleep(0.2)


def bench_judge():
    print("\n--- judge (%s, %d call/process) ---" % (ai.config.JUDGE_MODEL, ai.config.JUDGE_CALLS_PER_PROCESS))
    t0 = time.time()
    ai.judge(Q, "k7", "CO2")                     # cold: pool empty, pays the start-up
    cold = time.time() - t0
    warm = []
    for a in ANSWERS:
        wait_warm("judge")                        # in the game the next verdict is >= 15 s later
        t0 = time.time()
        ok, _expl, _secs = ai.judge(Q, "k7", a)
        warm.append(time.time() - t0)
        print("   %-18r -> %-5s %.1fs" % (a, ok, warm[-1]))
    summary("judge cold (first call, no warm process)", [cold])
    summary("judge warm", warm)
    return cold, warm


def bench_gen():
    print("\n--- generate (%s) + verify (%s), %d calls/process ---" % (
        ai.config.GEN_MODEL, ai.config.VERIFY_MODEL, ai.config.GEN_CALLS_PER_PROCESS))
    res = {}
    # cold generation: first call on an empty pool
    t0 = time.time()
    ai.generate("k8", ai.plan_slots("k8", ["medium"]), [])
    res["gen cold, 1 question"] = [time.time() - t0]
    wait_warm("gen", 2)
    wait_warm("verify", 2)
    cases = [("k7", "easy"), ("adult", "medium"), ("k12", "hard"), ("k9", "medium"), ("adult", "hard"),
             ("k6", "medium"), ("adult", "easy"), ("k15", "hard")]
    g, v, e2e, first_ok = [], [], [], []
    for level, tier in cases:
        wait_warm("gen", 2)
        wait_warm("verify", 2)
        # the real urgent path: URGENT_PARALLEL single-question candidates, gen -> fact-check each
        box, t0, lock = [], time.time(), threading.Lock()

        def one():
            ts = time.time()
            qs, _rej, _s = ai.generate(level, ai.plan_slots(level, [tier]), [], urgent=True)
            tg = time.time() - ts
            tv0 = time.time()
            kept = ai.verify(level, qs, urgent=True)[0] if qs else []
            tv = time.time() - tv0
            with lock:
                box.append((tg, tv, time.time() - t0, bool(kept)))
        ths = [threading.Thread(target=one) for _ in range(ai.config.URGENT_PARALLEL)]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        for tg, tv, te, ok in box:
            g.append(tg)
            v.append(tv)
            e2e.append(te)
        oks = [te for _tg, _tv, te, ok in box if ok]
        first_ok.append(min(oks) if oks else None)
        print("   %-6s %-6s gen %s | verify %s | kept %s" % (level, tier, ["%.1f" % b[0] for b in box],
                                                            ["%.1f" % b[1] for b in box], [b[3] for b in box]))
    res["gen warm, 1 question/call"] = g
    res["verify warm, 1 question/call"] = v
    res["gen+verify per candidate"] = e2e
    res["urgent: first accepted question"] = [x for x in first_ok if x is not None]
    print("   urgent rounds with no accepted candidate: %d/%d (the game then retries)" % (
        sum(1 for x in first_ok if x is None), len(first_ok)))
    for k, xs in res.items():
        summary(k, xs)
    return res


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    try:
        if what in ("all", "judge"):
            bench_judge()
        if what in ("all", "gen"):
            bench_gen()
        print("\nsessions:", ai.pools_status())
        print("latency log:", ai.metrics_summary())
    finally:
        ai.kill_all()
