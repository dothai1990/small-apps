# -*- coding: utf-8 -*-
"""
ĐẠI CHIẾN ĐỐ VUI — local server (Python stdlib only).

    python server.py        then open http://localhost:8347   (or double-click play.bat)

Principle: THE SERVER OWNS THE RULES. The AI only (a) writes questions and (b) says
right/wrong for a typed answer. Every AI output is schema-validated (ai.py) and the
AI never sets scores; game.py does. See AGENTS.md for the full design.
"""
import json
import random
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ai
import config
import content
import game
from store import QuestionStore
from supply import Supplier, log

MLOCK = threading.RLock()
MATCH = None            # current match dict (game.py) or None = lobby
STORE = None
SUPPLY = None
HTTPD = None


# ---------------------------------------------------------------- persistence
def save():
    """Write the match to disk (atomic replace). Caller holds MLOCK."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if MATCH is None:
        if config.MATCH_SAVE.exists():
            config.MATCH_SAVE.unlink()
        return
    tmp = config.MATCH_SAVE.with_suffix(".tmp")
    tmp.write_text(json.dumps(MATCH, ensure_ascii=False), encoding="utf-8")
    tmp.replace(config.MATCH_SAVE)


def restore():
    global MATCH
    if not config.MATCH_SAVE.exists():
        return
    try:
        m = json.loads(config.MATCH_SAVE.read_text(encoding="utf-8"))
        if m.get("phase") not in game.PHASES:
            raise ValueError("bad phase")
    except (ValueError, OSError) as e:
        log("could not restore match: %s" % e)
        return
    if m["phase"] == "judging":          # the judge thread died with the old process
        m["phase"] = "judge_error"
        m["turn"]["error"] = "Máy chủ vừa khởi động lại. Bấm “Thử lại” để trọng tài chấm lại."
    MATCH = m
    log("restored match: round %s, phase %s" % (m["round"], m["phase"]))


# ---------------------------------------------------------------- helpers
def _clean_name(s):
    s = "".join(ch for ch in str(s or "") if ch.isprintable()).strip()
    return " ".join(s.split())


def _levels_in_turn_order(m):
    """Levels of the players who play next, soonest first (prefetch priority)."""
    if m["phase"] == "finished":
        return []
    order = m["order"][m["turn_index"]:] + m["order"][:m["turn_index"]]
    return [m["players"][i]["level"] for i in order] + [p["level"] for p in m["players"]]


def _refresh_supply_wishes():
    """Caller holds MLOCK. Tell the supplier what is needed now."""
    m = MATCH
    if m is None:
        SUPPLY.set_match_levels([], alive=False)
        SUPPLY.set_urgent(None)
        return
    SUPPLY.set_match_levels(_levels_in_turn_order(m), alive=m["phase"] != "finished")
    if m["phase"] in ("loading", "gen_error") and m["turn"]:
        p = m["players"][m["turn"]["player"]]
        if m["phase"] == "loading":
            SUPPLY.set_urgent(p["level"], m["turn"]["tier"])
    else:
        SUPPLY.set_urgent(None)


def _attach(m, q):
    """Shuffle choices (server keeps the correct index) and put the question on the turn."""
    if q["format"] == "mc":
        perm = list(range(len(q["choices"])))
        random.shuffle(perm)
        q["display_choices"] = [q["choices"][i] for i in perm]
        q["display_correct"] = perm.index(q["correct_index"])
    game.attach_question(m, q)


def _try_fill():
    """Caller holds MLOCK. If a turn is waiting for a question and one is ready, show it."""
    m = MATCH
    if m is None or m["phase"] != "loading":
        return False
    p = m["players"][m["turn"]["player"]]
    q = STORE.pop(p["level"], m["turn"]["tier"])
    if q is None:
        return False
    _attach(m, q)
    SUPPLY.set_urgent(None)
    save()
    return True


def on_supply_change(level, tiers, got, error):
    """Called by the supplier after every generation job (background thread).
    got = {tier: questions added}. A job that was supposed to produce the tier a player is
    waiting for but did not is a 'miss'; after GEN_MISSES_BEFORE_ERROR misses (and nothing
    else generating that tier) the player gets the "Thử lại" screen instead of waiting forever."""
    with MLOCK:
        m = MATCH
        if m is None or m["phase"] != "loading":
            return
        p = m["players"][m["turn"]["player"]]
        if p["level"] != level:
            return
        if _try_fill():
            return
        tier = m["turn"]["tier"]
        if tier not in tiers:
            return
        m["turn"]["gen_misses"] = m["turn"].get("gen_misses", 0) + 1
        if m["turn"]["gen_misses"] >= config.GEN_MISSES_BEFORE_ERROR and not SUPPLY.covers(level, tier):
            SUPPLY.set_urgent(None)                 # stop regenerating until the player asks again
            m["phase"] = "gen_error"
            m["turn"]["error"] = ("Bậc thầy câu đố chưa soạn được câu hỏi (AI đang bận hoặc gặp sự cố). "
                                  "Bấm “Thử lại” hoặc chọn mức khác.")
            log("turn waiting for %s/%s -> gen_error: %s" % (level, tier, error))
            save()


def public_question(q):
    d = {"format": q["format"], "question": q["question"], "category": q["category"],
         "subtopic": q["subtopic"], "tier": q["tier"], "tier_label": content.TIER_LABEL[q["tier"]],
         "label": game.level_label(q["level"])}
    if q["format"] == "mc":
        d["choices"] = q["display_choices"]
    return d


def public_state():
    with MLOCK:
        _try_fill()
        m = MATCH
        if m is None:
            return {"phase": "lobby", "supply": SUPPLY.status()}
        st = {k: m[k] for k in ("phase", "seq", "round", "max_rounds", "target", "sudden_death",
                                "notice", "order", "winners")}
        st["players"] = [dict(p, in_play=p["id"] in m["order"],
                              character=content.character(p["kind"], p["avatar"]) or
                              {"id": p["avatar"], "emoji": "❓", "name": "Nhân vật bí ẩn", "hero": True,
                               "archetype": "mascot", "parts": {},
                               "palette": {"primary": "#9aa7c0", "secondary": "#38c8e8", "accent": "#ffd23f"}})
                         for p in m["players"]]
        st["current"] = None if m["phase"] == "finished" else game.current_player(m)["id"]
        st["turn_in_round"] = m["turn_index"] + 1
        st["turns_this_round"] = len(m["order"])
        t = m["turn"]
        if t:
            pt = {k: t[k] for k in ("player", "tier", "double", "base", "points", "penalty",
                                     "verdict", "delta", "error")}
            pt["tier_label"] = content.TIER_LABEL[t["tier"]]
            pt["answer"] = t["answer"]
            q = t["question"]
            pt["question"] = public_question(q) if q else None
            if m["phase"] == "reveal" and q:
                # the correct answer is only revealed AFTER the verdict
                pt["correct_answer"] = q["answer"]
                pt["fun_fact"] = q["explanation"]
                pt["judge_explanation"] = t["explanation"]
                if q["format"] == "mc":
                    pt["correct_choice"] = q["display_correct"]
                    pt["picked_choice"] = t.get("picked_choice")
            st["turn"] = pt
        else:
            st["turn"] = None
        st["history"] = m["history"][-60:]
        levels = sorted({p["level"] for p in m["players"]})
        st["supply"] = SUPPLY.status(levels)
        return st


def public_config():
    return {
        "target": config.TARGET_SCORE, "max_rounds": config.MAX_ROUNDS,
        "min_players": config.MIN_PLAYERS, "max_players": config.MAX_PLAYERS,
        "kid_ages": list(range(config.KID_MIN_AGE, config.KID_MAX_AGE + 1)),
        "tiers": [{"id": t, "label": content.TIER_LABEL[t], "points": config.TIER_POINTS[t]}
                  for t in ("easy", "medium", "hard")],
        "double_multiplier": config.DOUBLE_MULTIPLIER,
        "powerups": content.POWERUPS,
        "avatars": {"kid": content.avatar_pool("kid"), "adult": content.avatar_pool("adult")},
        "max_answer_chars": config.MAX_ANSWER_CHARS, "max_name_chars": config.MAX_NAME_CHARS,
    }


def _check_seq(body):
    """Reject clicks made on an outdated screen (double-clicks, two tabs)."""
    if "seq" in body and MATCH is not None and body["seq"] != MATCH["seq"]:
        raise game.RuleError("Màn hình đã cũ, đang tải lại…")


def _parse_players(raw):
    if not isinstance(raw, list):
        raise game.RuleError("Danh sách người chơi không hợp lệ.")
    if not (config.MIN_PLAYERS <= len(raw) <= config.MAX_PLAYERS):
        raise game.RuleError("Cần từ %d đến %d người chơi." % (config.MIN_PLAYERS, config.MAX_PLAYERS))
    out, names, used_chars = [], set(), set()
    for i, p in enumerate(raw, 1):
        if not isinstance(p, dict):
            raise game.RuleError("Người chơi số %d không hợp lệ." % i)
        name = _clean_name(p.get("name"))
        if not name:
            raise game.RuleError("Hãy nhập tên cho người chơi số %d." % i)
        if len(name) > config.MAX_NAME_CHARS:
            raise game.RuleError("Tên người chơi số %d dài quá (tối đa %d ký tự)." % (i, config.MAX_NAME_CHARS))
        if name.lower() in names:
            raise game.RuleError("Hai người chơi đang trùng tên “%s”." % name)
        names.add(name.lower())
        kind = p.get("kind")
        age = p.get("age")
        if kind == "kid":
            try:
                age = int(age)
            except (TypeError, ValueError):
                raise game.RuleError("Hãy chọn tuổi cho %s." % name)
        else:
            age = None
        game.level_of(kind, age)                        # validates kind/age (Vietnamese errors)
        out.append({"name": name, "kind": kind, "age": age, "avatar": p.get("avatar")})
    # characters: keep the requested one if valid and not taken, else a random unused one
    for pl in out:
        if pl["avatar"] in content.avatar_ids(pl["kind"]) and pl["avatar"] not in used_chars:
            used_chars.add(pl["avatar"])
        else:
            pl["avatar"] = None
    for pl in out:
        if pl["avatar"] is None:
            free = [c["id"] for c in content.avatar_pool(pl["kind"]) if c["id"] not in used_chars]
            pl["avatar"] = random.choice(free)
            used_chars.add(pl["avatar"])
    return out


# ---------------------------------------------------------------- actions (each returns public_state)
def act_new_match(body):
    global MATCH
    players = _parse_players(body.get("players"))
    with MLOCK:
        MATCH = game.new_match(players)
        _refresh_supply_wishes()
        save()
    ai.prewarm()
    SUPPLY.pump()
    return public_state()


def act_rematch(body):
    global MATCH
    with MLOCK:
        if MATCH is None:
            raise game.RuleError("Chưa có ván nào để đấu lại.")
        players = [{k: p[k] for k in ("name", "kind", "age", "avatar")} for p in MATCH["players"]]
        MATCH = game.new_match(players)
        _refresh_supply_wishes()
        save()
    SUPPLY.pump()
    return public_state()


def act_reset(body):
    global MATCH
    with MLOCK:
        MATCH = None
        _refresh_supply_wishes()
        save()
    return public_state()


def act_warmup(body):
    levels = set()
    for p in body.get("players") or []:
        if isinstance(p, dict):
            try:
                age = int(p["age"]) if p.get("kind") == "kid" else None
                levels.add(game.level_of(p.get("kind"), age))
            except (game.RuleError, KeyError, TypeError, ValueError):
                pass
    SUPPLY.want(sorted(levels))
    SUPPLY.pump()
    return {"ok": True, "supply": SUPPLY.status(sorted(levels))}


def _need_match():
    if MATCH is None:
        raise game.RuleError("Chưa có ván nào. Hãy tạo ván mới.")


def act_start(body):
    with MLOCK:
        _need_match()
        _check_seq(body)
        game.start_turn(MATCH, body.get("tier"), body.get("double") is True)
        if not _try_fill():
            _refresh_supply_wishes()
        save()
    SUPPLY.pump()
    return public_state()


def act_cancel(body):
    with MLOCK:
        _need_match()
        _check_seq(body)
        game.cancel_turn(MATCH)
        _refresh_supply_wishes()
        save()
    return public_state()


def _judge_worker(seq, q, level, answer):
    try:
        ok, expl, secs = ai.judge(q, level, answer)
        log("judge %s in %.1fs: %r -> %s" % (level, secs, answer[:40], ok))
        err = None
    except ai.AIError as e:
        ok, expl, err = None, None, str(e)
        log("judge FAILED: %s" % err)
    with MLOCK:
        m = MATCH
        if m is None or m["seq"] != seq or m["phase"] != "judging":
            return                      # match changed meanwhile; drop the late verdict
        if err:
            m["phase"] = "judge_error"
            m["turn"]["error"] = ("Trọng tài AI đang bận hoặc gặp sự cố nên chưa chấm được. "
                                  "Bấm “Thử lại” để chấm lại.")
        else:
            game.resolve_turn(m, ok, expl)
        save()


def _launch_judge():
    m = MATCH
    t = m["turn"]
    m["phase"] = "judging"
    t["error"] = None
    level = m["players"][t["player"]]["level"]
    threading.Thread(target=_judge_worker, args=(m["seq"], t["question"], level, t["answer"]),
                     daemon=True).start()


def act_answer(body):
    with MLOCK:
        _need_match()
        _check_seq(body)
        m = MATCH
        if m["phase"] != "question":
            raise game.RuleError("Bây giờ chưa trả lời được.")
        t = m["turn"]
        q = t["question"]
        if body.get("give_up") is True:
            t["answer"] = "(chịu thua)"
            game.resolve_turn(m, False, "Bạn đã chọn chịu thua câu này.")
        elif q["format"] == "mc":
            choice = body.get("choice")
            if not isinstance(choice, int) or isinstance(choice, bool) or not 0 <= choice < len(q["display_choices"]):
                raise game.RuleError("Hãy chọn một đáp án.")
            t["answer"] = q["display_choices"][choice]
            t["picked_choice"] = choice
            # multiple choice: the server checks directly, no AI needed
            game.resolve_turn(m, choice == q["display_correct"], None)
        else:
            ans = body.get("answer")
            ans = " ".join(str(ans or "").split())
            if not ans:
                raise game.RuleError("Hãy nhập câu trả lời, hoặc bấm “Chịu thua”.")
            if len(ans) > config.MAX_ANSWER_CHARS:
                raise game.RuleError("Câu trả lời dài quá (tối đa %d ký tự)." % config.MAX_ANSWER_CHARS)
            t["answer"] = ans
            _launch_judge()
        save()
    return public_state()


def act_retry(body):
    with MLOCK:
        _need_match()
        _check_seq(body)
        m = MATCH
        if m["phase"] == "judge_error":
            _launch_judge()
        elif m["phase"] == "gen_error":
            m["phase"] = "loading"
            m["turn"]["error"] = None
            m["turn"]["gen_misses"] = 0
            _refresh_supply_wishes()
            _try_fill()
        else:
            raise game.RuleError("Không có gì cần thử lại.")
        save()
    SUPPLY.pump()
    return public_state()


def act_next(body):
    with MLOCK:
        _need_match()
        _check_seq(body)
        game.next_turn(MATCH)
        _refresh_supply_wishes()
        save()
    SUPPLY.pump()
    return public_state()


ROUTES = {
    "/api/match/new": act_new_match,
    "/api/match/rematch": act_rematch,
    "/api/match/reset": act_reset,
    "/api/warmup": act_warmup,
    "/api/turn/start": act_start,
    "/api/turn/cancel": act_cancel,
    "/api/turn/answer": act_answer,
    "/api/turn/retry": act_retry,
    "/api/turn/next": act_next,
}


# ---------------------------------------------------------------- HTTP
WEB_ROOT = (config.HERE / "web").resolve()
# Extensions the game actually ships. ".js" MUST be a JavaScript type or the browser
# refuses to run ES modules (web/chars3d.js + web/vendor/three.*.js).
STATIC_MIME = {
    ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript",
    ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml",
    ".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif",
    ".ico": "image/x-icon", ".woff2": "font/woff2", ".woff": "font/woff",
}


def _static_file(path):
    """Map a GET path to a file under web/ (e.g. /chars3d.js, /vendor/three.module.js).
    Returns (bytes, content_type) or None. Never serves anything outside web/."""
    if path.startswith("/api/") or "\\" in path or "\0" in path:
        return None
    try:
        f = (WEB_ROOT / path.lstrip("/")).resolve()
        f.relative_to(WEB_ROOT)                 # raises ValueError on .. traversal
        if not f.is_file():
            return None
        return f.read_bytes(), STATIC_MIME.get(f.suffix.lower(), "application/octet-stream")
    except (ValueError, OSError):
        return None


class GameHTTPServer(ThreadingHTTPServer):
    """No SO_REUSEADDR (on Windows it would let a 2nd copy bind the same port); exclusive bind instead."""
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, data, ctype="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self._send(200, (config.HERE / "web" / "index.html").read_bytes(), "text/html")
        elif path == "/api/state":
            self._send(200, public_state())
        elif path == "/api/config":
            self._send(200, public_config())
        elif path == "/api/stats":
            self._send(200, {"store": STORE.stats(), "latency": ai.metrics_summary(),
                             "sessions": ai.pools_status(), "supply": SUPPLY.status()})
        else:
            hit = _static_file(path)
            if hit:
                self._send(200, hit[0], hit[1])
            else:
                self._send(404, {"error": "Không tìm thấy."})

    def do_POST(self):
        path = self.path.split("?")[0]
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(n, 65536)) if n else b""
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(body, dict):
                raise ValueError("body is not an object")
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": "Dữ liệu gửi lên bị hỏng."})
            return
        if path == "/api/shutdown":
            self._send(200, {"ok": True})
            threading.Thread(target=shutdown, daemon=True).start()
            return
        fn = ROUTES.get(path)
        if fn is None:
            self._send(404, {"error": "Không tìm thấy."})
            return
        try:
            self._send(200, fn(body))
        except game.RuleError as e:
            self._send(400, {"error": str(e)})
        except Exception as e:  # never leak a traceback to players
            log("ERROR %s: %r" % (path, e))
            import traceback
            traceback.print_exc()
            self._send(500, {"error": "Máy chủ gặp lỗi bất ngờ. Hãy thử lại."})

    def log_message(self, fmt, *args):
        if args and "/api/state" in str(args[0]):
            return
        log(fmt % args)


_SHUTDOWN_ONCE = threading.Lock()


def shutdown():
    """Stop generation, kill every CLI child process, save, stop HTTP."""
    if not _SHUTDOWN_ONCE.acquire(blocking=False):
        return
    log("shutting down…")
    if SUPPLY:
        SUPPLY.stop()
    ai.kill_all()
    with MLOCK:
        try:
            save()
        except OSError:
            pass
    if HTTPD:
        HTTPD.shutdown()


def main():
    global STORE, SUPPLY, HTTPD
    for s in (sys.stdout, sys.stderr):          # avoid crashes on cp1252 consoles
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    url = "http://localhost:%d" % config.PORT
    try:
        HTTPD = GameHTTPServer((config.HOST, config.PORT), Handler)
    except OSError:
        # most likely the game is already running (play.bat double-clicked twice)
        print("Cổng %d đang bận — có lẽ trò chơi đã chạy sẵn. Đang mở %s" % (config.PORT, url), flush=True)
        if "--open" in sys.argv:
            webbrowser.open(url)
        return
    STORE = QuestionStore()
    SUPPLY = Supplier(STORE, on_supply_change)
    restore()
    with MLOCK:
        _refresh_supply_wishes()
    ai.prewarm()
    SUPPLY.pump()
    print("ĐẠI CHIẾN ĐỐ VUI — %s  (Ctrl+C để dừng)" % url, flush=True)
    print("Kho câu hỏi: %s" % STORE.stats(), flush=True)
    if "--open" in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        HTTPD.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        threading.Thread(target=shutdown, daemon=True).start()
        time.sleep(0.5)
        ai.kill_all()
        STORE.close()
        print("Đã dừng máy chủ.", flush=True)


if __name__ == "__main__":
    main()
