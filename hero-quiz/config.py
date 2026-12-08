# -*- coding: utf-8 -*-
"""All tunable knobs in one place. Env vars (HQ_*) override the defaults.

See AGENTS.md "Config knobs" for what each one does and why it has its value.
"""
import os
from pathlib import Path


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _env_float(name, default):
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("HQ_DATA_DIR", HERE / "data"))
DB_PATH = DATA_DIR / "questions.db"      # persistent question store (asked + ready pool)
MATCH_SAVE = DATA_DIR / "match.json"     # the match in progress, survives a server restart

# ---------------------------------------------------------------- server
HOST = os.environ.get("HQ_HOST", "127.0.0.1")   # hot-seat on one screen -> localhost only
PORT = _env_int("HQ_PORT", 8347)

# ---------------------------------------------------------------- rules
# Tuned with tools/simulate.py (see AGENTS.md "Why 12 / 10"): realistic play scores
# ~1.0-1.5 points per turn. With 12, 90-99% of matches end in 5-10 rounds and the target
# (not the cap) usually decides. The originally proposed 15 left 2-player matches hitting
# the 10-round cap 27-74% of the time, so "first to 15" would rarely matter.
TARGET_SCORE = _env_int("HQ_TARGET_SCORE", 12)
MAX_ROUNDS = _env_int("HQ_MAX_ROUNDS", 10)
SUDDEN_DEATH_MAX = _env_int("HQ_SUDDEN_DEATH_MAX", 10)  # safety valve: after this many tie-break rounds -> shared win
MIN_PLAYERS, MAX_PLAYERS = 2, 4
KID_MIN_AGE, KID_MAX_AGE = 6, 15
TIER_POINTS = {"easy": 1, "medium": 2, "hard": 3}
DOUBLE_MULTIPLIER = 2
MAX_ANSWER_CHARS = 200
MAX_NAME_CHARS = 20

# ---------------------------------------------------------------- AI (Claude Code CLI, subscription, no API key)
CLAUDE_BIN = os.environ.get("HQ_CLAUDE_BIN", "claude")
GEN_MODEL = os.environ.get("HQ_GEN_MODEL", "sonnet")     # strong model writes questions
JUDGE_MODEL = os.environ.get("HQ_JUDGE_MODEL", "haiku")  # fast model judges typed answers
VERIFY_MODEL = os.environ.get("HQ_VERIFY_MODEL", "sonnet")  # fresh-context fact-check of every new question
VERIFY_ENABLED = os.environ.get("HQ_VERIFY", "1") != "0"    # turn off only for debugging
VERIFY_TIMEOUT = _env_int("HQ_VERIFY_TIMEOUT", 40)
# Long-lived CLI processes (see ai.SessionPool / AGENTS.md "Latency"). Each role has its own pool so
# background prefetching never blocks a player waiting for a verdict or an urgent question.
# A process is recycled after CALLS_PER_PROCESS prompts (context stays small) with a warm replacement.
GEN_SESSIONS = _env_int("HQ_GEN_SESSIONS", 2)                    # urgent callers jump the queue
GEN_CALLS_PER_PROCESS = _env_int("HQ_GEN_CALLS_PER_PROCESS", 6)
VERIFY_SESSIONS = _env_int("HQ_VERIFY_SESSIONS", 2)
VERIFY_CALLS_PER_PROCESS = _env_int("HQ_VERIFY_CALLS_PER_PROCESS", 6)
JUDGE_SESSIONS = _env_int("HQ_JUDGE_SESSIONS", 1)
JUDGE_CALLS_PER_PROCESS = _env_int("HQ_JUDGE_CALLS_PER_PROCESS", 1)  # 1 = fresh context per verdict
SESSION_MAX_AGE = _env_int("HQ_SESSION_MAX_AGE", 1200)          # seconds before an idle process is recycled
SESSION_WARMUP_S = _env_float("HQ_SESSION_WARMUP_S", 5.0)        # a new process counts as warm after this
ACQUIRE_TIMEOUT = _env_int("HQ_ACQUIRE_TIMEOUT", 120)           # max wait for a free process (queueing, not the call)
# Timeouts are tight on purpose: a healthy call takes 1-10 s; a stuck one is killed and retried.
GEN_TIMEOUT = _env_int("HQ_GEN_TIMEOUT", 45)             # seconds per generation call
JUDGE_TIMEOUT = _env_int("HQ_JUDGE_TIMEOUT", 20)         # seconds per judge call
GEN_ATTEMPTS = _env_int("HQ_GEN_ATTEMPTS", 2)            # tries per generation job before giving up
JUDGE_ATTEMPTS = _env_int("HQ_JUDGE_ATTEMPTS", 2)        # tries per judging before showing "Thử lại"
# Neutral working dir for the CLI: outside every project, so no CLAUDE.md / project memory leaks in.
AI_WORKDIR = Path(os.environ.get("HQ_AI_WORKDIR",
                                 Path(os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))) / "hero-quiz-ai"))

# ---------------------------------------------------------------- question supply (prefetch)
POOL_TARGET = _env_int("HQ_POOL_TARGET", 2)          # ready questions kept per (level, tier)
GEN_BATCH_MAX = _env_int("HQ_GEN_BATCH_MAX", 1)      # candidates per CLI call: 1 question ~3-4 s (<= 10 s target)
OVERGEN_FACTOR = _env_float("HQ_OVERGEN_FACTOR", 1.5)  # candidates per missing question (verifier drops some)
URGENT_CANDIDATES = _env_int("HQ_URGENT_CANDIDATES", 1)  # candidates per urgent call (1 = fastest call)
URGENT_PARALLEL = _env_int("HQ_URGENT_PARALLEL", 2)      # concurrent urgent calls for the waiting tier
GEN_MISSES_BEFORE_ERROR = _env_int("HQ_GEN_MISSES", 4)  # finished jobs that missed the waiting tier -> "Thử lại"
GEN_PARALLEL = _env_int("HQ_GEN_PARALLEL", 2)        # concurrent background jobs (urgent calls still go first)
WARMUP_TTL = _env_int("HQ_WARMUP_TTL", 900)          # seconds a setup-screen warm-up request stays active
AVOID_SAMPLE = _env_int("HQ_AVOID_SAMPLE", 40)       # recent facts passed to the generator to avoid
NEAR_DUP_JACCARD = _env_float("HQ_NEAR_DUP_JACCARD", 0.8)  # word-set similarity treated as a duplicate

# Share of multiple-choice questions by level (the rest are typed answers).
MC_RATIO_BY_AGE = {6: 0.9, 7: 0.85, 8: 0.75, 9: 0.55, 10: 0.5, 11: 0.5, 12: 0.45,
                   13: 0.45, 14: 0.4, 15: 0.4}
MC_RATIO_ADULT = 0.35
