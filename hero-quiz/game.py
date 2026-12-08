# -*- coding: utf-8 -*-
"""Pure game rules: no I/O, no AI, no threads. The server calls these functions
and they are the ONLY place where scores and win conditions change.

A match is a plain dict (JSON-serialisable, so it can be saved to disk).

Phases (state machine, see AGENTS.md):
    choose -> loading -> question -> reveal -> choose ... -> finished
                 |          |  \\-> judging -> reveal
                 |          |         \\-> judge_error -> judging (retry)
                 |          \\-(typed answer)
                 \\-> gen_error -> loading (retry)
    loading -> choose  (cancel before the question is shown: double is refunded)
"""
import config

PHASES = ("choose", "loading", "gen_error", "question", "judging", "judge_error", "reveal", "finished")


class RuleError(ValueError):
    """An illegal action. The message is Vietnamese and safe to show to players."""


def level_of(kind, age=None):
    """Level key used everywhere: 'adult' or 'k6'..'k15'."""
    if kind == "adult":
        return "adult"
    if kind == "kid":
        if not isinstance(age, int) or isinstance(age, bool) or not (config.KID_MIN_AGE <= age <= config.KID_MAX_AGE):
            raise RuleError("Tuổi của bé phải từ %d đến %d." % (config.KID_MIN_AGE, config.KID_MAX_AGE))
        return "k%d" % age
    raise RuleError("Hãy chọn Người lớn hoặc Trẻ em.")


def level_label(level):
    return "Người lớn" if level == "adult" else "Tuổi %s" % level[1:]


def new_match(players, target=None, max_rounds=None):
    """players: list of dicts {name, kind, age?, avatar}. Already validated by the caller
    except for count/level (checked here)."""
    if not (config.MIN_PLAYERS <= len(players) <= config.MAX_PLAYERS):
        raise RuleError("Cần từ %d đến %d người chơi." % (config.MIN_PLAYERS, config.MAX_PLAYERS))
    ps = []
    for i, p in enumerate(players):
        lvl = level_of(p.get("kind"), p.get("age"))
        ps.append({
            "id": i, "name": p["name"], "kind": p["kind"],
            "age": p.get("age") if p["kind"] == "kid" else None,
            "level": lvl, "label": level_label(lvl), "avatar": p.get("avatar"),
            "score": 0, "double_used": False, "turns": 0, "correct": 0,
        })
    return {
        "players": ps,
        "target": target if target is not None else config.TARGET_SCORE,
        "max_rounds": max_rounds if max_rounds is not None else config.MAX_ROUNDS,
        "round": 1,               # counts normal rounds, then keeps counting through sudden death
        "sudden_death": 0,        # 0 = normal play; k = k-th tie-break round
        "order": [p["id"] for p in ps],   # who plays this round (sudden death: only the tied leaders)
        "turn_index": 0,          # index into order
        "phase": "choose",
        "turn": None,             # the turn in progress
        "seq": 1,                 # bumps on every new turn; clients echo it to avoid stale clicks
        "winners": [],
        "history": [],            # resolved turns (compact)
        "notice": None,           # e.g. "sudden_death_start", "round_start" for the UI banner
    }


def current_player(m):
    return m["players"][m["order"][m["turn_index"]]]


def _need_phase(m, *phases):
    if m["phase"] not in phases:
        raise RuleError("Chưa đến bước này (đang ở bước: %s)." % m["phase"])


def start_turn(m, tier, use_double):
    """Player picks a tier (and maybe the double) BEFORE seeing the question."""
    _need_phase(m, "choose")
    if tier not in config.TIER_POINTS:
        raise RuleError("Mức câu hỏi không hợp lệ.")
    p = current_player(m)
    use_double = bool(use_double)
    if use_double and p["double_used"]:
        raise RuleError("Bạn đã dùng sức mạnh nhân đôi trong ván này rồi.")
    if use_double:
        p["double_used"] = True
    base = config.TIER_POINTS[tier]
    m["turn"] = {
        "player": p["id"], "tier": tier, "double": use_double, "base": base,
        "points": base * (config.DOUBLE_MULTIPLIER if use_double else 1),
        "penalty": base if use_double else 0,
        "question": None, "answer": None, "verdict": None, "delta": None,
        "explanation": None, "error": None,
    }
    m["phase"] = "loading"
    m["notice"] = None
    return m["turn"]


def cancel_turn(m):
    """Back out while the question is still loading (not yet seen) -> double refunded."""
    _need_phase(m, "loading", "gen_error")
    t = m["turn"]
    if t["double"]:
        m["players"][t["player"]]["double_used"] = False
    m["turn"] = None
    m["phase"] = "choose"


def attach_question(m, q):
    _need_phase(m, "loading", "gen_error")
    m["turn"]["question"] = q
    m["turn"]["error"] = None
    m["phase"] = "question"


def resolve_turn(m, correct, explanation=None):
    """Apply a verdict. correct=True -> +points (base x2 with the double);
    wrong -> 0, or -base (NOT -2x base) if the double was on."""
    _need_phase(m, "question", "judging", "judge_error")
    if not isinstance(correct, bool):
        raise RuleError("Kết quả chấm không hợp lệ.")
    t = m["turn"]
    p = m["players"][t["player"]]
    if correct:
        delta = t["points"]
    else:
        delta = -t["penalty"]
    p["score"] += delta
    p["turns"] += 1
    p["correct"] += 1 if correct else 0
    t["verdict"] = "correct" if correct else "incorrect"
    t["delta"] = delta
    t["explanation"] = explanation
    t["error"] = None
    m["phase"] = "reveal"
    m["history"].append({"round": m["round"], "sd": m["sudden_death"], "player": p["id"],
                         "tier": t["tier"], "double": t["double"], "verdict": t["verdict"],
                         "delta": delta, "score": p["score"]})
    return delta


def next_turn(m):
    """After the reveal: move to the next player; at the end of a round decide the match."""
    _need_phase(m, "reveal")
    m["turn"] = None
    m["seq"] += 1
    m["turn_index"] += 1
    if m["turn_index"] < len(m["order"]):
        m["phase"] = "choose"
        m["notice"] = None
        return
    _end_of_round(m)


def _end_of_round(m):
    if m["sudden_death"] == 0:
        best = max(p["score"] for p in m["players"])
        if best >= m["target"] or m["round"] >= m["max_rounds"]:
            _decide(m, [p["id"] for p in m["players"]])
        else:
            m["round"] += 1
            m["turn_index"] = 0
            m["phase"] = "choose"
            m["notice"] = "round_start"
    else:
        _decide(m, m["order"])


def _decide(m, candidate_ids):
    best = max(m["players"][i]["score"] for i in candidate_ids)
    leaders = [i for i in candidate_ids if m["players"][i]["score"] == best]
    if len(leaders) == 1 or m["sudden_death"] >= config.SUDDEN_DEATH_MAX:
        m["winners"] = leaders
        m["phase"] = "finished"
        m["notice"] = "finished"
        return
    # tie at the top -> sudden death between the tied leaders only
    m["sudden_death"] += 1
    m["round"] += 1
    m["order"] = leaders
    m["turn_index"] = 0
    m["phase"] = "choose"
    m["notice"] = "sudden_death_start"


def standings(m):
    return sorted(m["players"], key=lambda p: (-p["score"], p["id"]))
