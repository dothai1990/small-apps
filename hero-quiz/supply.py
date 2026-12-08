# -*- coding: utf-8 -*-
"""Question supply = prefetch scheduler (see AGENTS.md "Prefetch").

Keeps config.POOL_TARGET ready questions for every (level, tier) that is *wanted*:
  - levels of the current match (wanted while the match lives, + WARMUP_TTL after it ends)
  - levels announced from the setup screen via /api/warmup (wanted for WARMUP_TTL)

One generation job = generate (GEN_MODEL) -> drop duplicates -> verify (VERIFY_MODEL)
-> add to the persistent pool (store re-checks duplicates atomically).

Scheduling (pump):
  1. URGENT: the player on turn is waiting for (level, tier) and the pool is empty ->
     URGENT_PARALLEL small jobs (URGENT_CANDIDATES question each) start right away on the
     sessions the background is not allowed to use (ignores the parallel limit and backoff).
  2. Background: at most one job per level, at most GEN_PARALLEL background jobs (their CLI
     calls step aside in the session pools whenever an urgent call is waiting),
     levels in turn order (whoever plays soonest first), tiers interleaved.
Jobs over-generate (OVERGEN_FACTOR, URGENT_CANDIDATES) because the fact-checker drops or
re-tiers part of every batch. A level whose job produced nothing backs off (30 s x failures,
max 5 min).
"""
import collections
import itertools
import json
import threading
import time

import ai
import config

TIERS = ("easy", "medium", "hard")


_LOG_LOCK = threading.Lock()


def log(msg):
    """One atomic console line (many threads log at once)."""
    import sys
    with _LOG_LOCK:
        sys.stdout.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), msg))
        sys.stdout.flush()


RANK = {"too_easy": 0, "easy": 1, "medium": 2, "hard": 3, "too_hard": 4}


class Calibration:
    """Closed loop on difficulty: for every verified candidate remember
    (measured rank - requested rank) per (level, tier). If recent candidates for a tier come
    out easier (mean <= -0.4) the generator is told to write harder ones, and vice versa; a whole
    tier off (|mean| >= 0.75) escalates to "much harder/easier".
    Persisted in data/calibration.json so it survives restarts."""
    WINDOW = 12

    def __init__(self, path=None):
        self.path = path or (config.DATA_DIR / "calibration.json")
        self.lock = threading.Lock()
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def record(self, level, requested, measured):
        if requested not in RANK or measured not in RANK:
            return
        with self.lock:
            xs = self.data.setdefault(level, {}).setdefault(requested, [])
            xs.append(RANK[measured] - RANK[requested])
            del xs[:-self.WINDOW]
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps(self.data), encoding="utf-8")
            except OSError:
                pass

    def hints(self, level):
        out = {}
        with self.lock:
            for tier, xs in self.data.get(level, {}).items():
                if len(xs) >= 3:
                    mean = sum(xs) / len(xs)
                    if mean <= -0.75:
                        out[tier] = "much_harder"     # about a whole tier too easy on average
                    elif mean <= -0.4:
                        out[tier] = "harder"
                    elif mean >= 0.75:
                        out[tier] = "much_easier"
                    elif mean >= 0.4:
                        out[tier] = "easier"
        return out


class Supplier:
    def __init__(self, store, on_change):
        self.store = store
        self.calib = Calibration()
        self.on_change = on_change        # callback(level, tiers, got_by_tier, error) after each job
        self.lock = threading.Lock()
        self.wanted = {}                  # level -> expiry timestamp
        self.priority = []                # match levels in turn order (soonest first)
        self.urgent = None                # (level, tier) a player is waiting for
        self.jobs = {}                    # id -> {"level", "tiers", "urgent", "started"}
        self.failures = {}                # level -> {"count", "until", "error"}
        self._ids = itertools.count(1)
        self.stopped = False

    # ------------------------------------------------------------ wishes
    def set_match_levels(self, levels_in_turn_order, alive=True):
        now = time.time()
        with self.lock:
            for lv in self.priority:
                self.wanted[lv] = now + config.WARMUP_TTL      # old match levels expire softly
            self.priority = list(dict.fromkeys(levels_in_turn_order)) if alive else []
            for lv in self.priority:
                self.wanted[lv] = float("inf")

    def want(self, levels):
        exp = time.time() + config.WARMUP_TTL
        with self.lock:
            for lv in levels:
                self.wanted[lv] = max(self.wanted.get(lv, 0), exp)

    def set_urgent(self, level=None, tier=None):
        with self.lock:
            self.urgent = (level, tier) if level else None
            if level:
                self.failures.pop(level, None)     # a waiting player overrides backoff

    # ------------------------------------------------------------ status
    def covers(self, level, tier):
        """Is some running job generating this (level, tier)?"""
        with self.lock:
            return any(j["level"] == level and tier in j["tiers"] for j in self.jobs.values())

    def status(self, levels=None):
        counts = self.store.pool_counts()
        with self.lock:
            lvls = levels if levels is not None else sorted(self.wanted)
            return {
                "ready": {lv: {t: counts.get((lv, t), 0) for t in TIERS} for lv in lvls},
                "generating": len(self.jobs),
                "errors": {lv: f["error"] for lv, f in self.failures.items()},
            }

    # ------------------------------------------------------------ scheduling
    def pump(self):
        if self.stopped:
            return
        counts = self.store.pool_counts()
        launch = []
        now = time.time()
        with self.lock:
            for lv in [lv for lv, exp in self.wanted.items() if exp < now]:
                del self.wanted[lv]
            inflight = collections.Counter()
            for j in self.jobs.values():
                for t in j["tiers"]:
                    inflight[(j["level"], t)] += 1
            # 1. urgent
            if self.urgent:
                lv, t = self.urgent
                n_urgent = sum(1 for j in self.jobs.values() if j["urgent"] and j["level"] == lv and t in j["tiers"])
                if counts.get((lv, t), 0) == 0:
                    for _ in range(config.URGENT_PARALLEL - n_urgent):
                        launch.append(self._register(lv, [t] * config.URGENT_CANDIDATES, urgent=True))
            # 2. background, soonest-playing levels first
            order = [lv for lv in self.priority if lv in self.wanted]
            order += sorted((lv for lv in self.wanted if lv not in order), key=lambda lv: self.wanted[lv])
            running_bg = sum(1 for j in self.jobs.values() if not j["urgent"])
            for lv in order:
                if running_bg >= config.GEN_PARALLEL:
                    break
                if any(j["level"] == lv and not j["urgent"] for j in self.jobs.values()):
                    continue
                f = self.failures.get(lv)
                if f and f["until"] > now:
                    continue
                need = {t: max(0, config.POOL_TARGET - counts.get((lv, t), 0) - inflight[(lv, t)]) for t in TIERS}
                tiers = [t for i in range(config.POOL_TARGET) for t in TIERS if need[t] > i]
                if tiers:   # over-generate: the fact-checker drops or re-tiers a share of candidates
                    want = min(config.GEN_BATCH_MAX, int(len(tiers) * config.OVERGEN_FACTOR + 0.999))
                    tiers = (tiers * 3)[:want]
                if tiers:
                    launch.append(self._register(lv, tiers, urgent=False))
                    running_bg += 1
        for job_id in launch:
            threading.Thread(target=self._run_job, args=(job_id,), daemon=True).start()

    def _register(self, level, tiers, urgent):
        job_id = next(self._ids)
        self.jobs[job_id] = {"level": level, "tiers": list(tiers), "urgent": urgent, "started": time.time()}
        return job_id

    def _run_job(self, job_id):
        job = self.jobs[job_id]
        level, tiers = job["level"], job["tiers"]
        accepted, err = 0, None
        got = collections.Counter()
        log("gen start #%d %s %s%s %s" % (job_id, level, tiers, " (URGENT)" if job["urgent"] else "",
                                          self.calib.hints(level) or ""))
        for _attempt in range(max(1, config.GEN_ATTEMPTS)):
            if self.stopped:
                break
            try:
                slots = ai.plan_slots(level, tiers, self.store.recent_categories())
                avoid = self.store.avoid_facts([s["subtopic"] for s in slots])
                hints = self.calib.hints(level)
                qs, rejects, secs = ai.generate(level, slots, avoid, hints=hints, urgent=job["urgent"])
                for slot, why in rejects:
                    log("  #%d schema reject slot %s: %s" % (job_id, slot, why))
                fresh = []
                for q in qs:
                    why = self.store.duplicate_reason(q)
                    if why:
                        log("  #%d duplicate (%s): %s" % (job_id, why, q["question"][:70]))
                    else:
                        fresh.append(q)
                vsecs = 0.0
                if config.VERIFY_ENABLED and fresh:
                    fresh, dropped, vsecs = ai.verify(level, fresh, urgent=job["urgent"])
                    for q, why in dropped:
                        log("  #%d verifier dropped: %s | %s" % (job_id, q["question"][:70], why[:120]))
                    for q in fresh + [d[0] for d in dropped]:
                        self.calib.record(level, q.get("requested_tier", q["tier"]), q.get("measured"))
                for q in fresh:
                    why = self.store.add_to_pool(level, q["tier"], q)
                    if why:
                        log("  #%d duplicate at insert (%s)" % (job_id, why))
                    else:
                        accepted += 1
                        got[q["tier"]] += 1
                        if q.get("requested_tier") != q["tier"]:
                            log("  #%d re-tiered %s -> %s: %s" % (job_id, q.get("requested_tier"), q["tier"],
                                                                 q["question"][:60]))
                log("gen done  #%d %s: %d/%d kept (gen %.1fs, verify %.1fs)" % (
                    job_id, level, accepted, len(tiers), secs, vsecs))
                if accepted:
                    break
                err = "không có câu hợp lệ trong lượt sinh"
            except ai.AIError as e:
                err = str(e)
                log("gen error #%d %s: %s" % (job_id, level, err))
        with self.lock:
            self.jobs.pop(job_id, None)
            if accepted:
                self.failures.pop(level, None)
            else:
                f = self.failures.get(level, {"count": 0})
                n = f["count"] + 1
                self.failures[level] = {"count": n, "until": time.time() + min(300, 30 * n), "error": err}
        try:
            self.on_change(level, tiers, dict(got), None if accepted else err)
        finally:
            self.pump()

    def stop(self):
        self.stopped = True
