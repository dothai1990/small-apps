# -*- coding: utf-8 -*-
"""Persistent question store (sqlite3, stdlib).

Two tables:
  asked - every question ever shown to a player, across all matches (never deleted)
  pool  - validated, de-duplicated questions generated ahead of time, waiting to be asked
          (persisted, so the next match starts instantly)

Duplicate = ANY of these matches something in asked or pool (see AGENTS.md "Dedup"):
  1. norm_text : normalised question text (lowercase, no diacritics, no punctuation)
  2. fact_key  : norm(fact) + "|" + norm(answer)       (the model names the fact it tests)
  3. topic_key : norm(subtopic) + "|" + norm(answer)   (skipped for purely numeric answers)
  4. near-dup  : word-set Jaccard of normalised text >= NEAR_DUP_JACCARD (texts of >= 4 words)
"""
import json
import random
import re
import sqlite3
import threading
import time
import unicodedata

import config

_PUNCT = re.compile(r"[^0-9a-z]+")


def normalize(text):
    """'Cây hấp thụ khí gì?' -> 'cay hap thu khi gi'."""
    s = unicodedata.normalize("NFD", str(text or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("đ", "d")
    return _PUNCT.sub(" ", s).strip()


def keys_for(q):
    """Dedup keys for a question dict (needs question, fact, answer, subtopic)."""
    ans = normalize(q["answer"])
    norm_text = normalize(q["question"])
    fact_key = normalize(q.get("fact", "")) + "|" + ans
    topic_key = None if ans.replace(" ", "").isdigit() else normalize(q.get("subtopic", "")) + "|" + ans
    return norm_text, fact_key, topic_key


def _words(norm_text):
    return frozenset(norm_text.split())


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class QuestionStore:
    def __init__(self, path=None):
        self.path = path or config.DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        for table in ("asked", "pool"):
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS %s (id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " level TEXT, tier TEXT, category TEXT, subtopic TEXT, fact TEXT,"
                " norm_text TEXT, fact_key TEXT, topic_key TEXT, question_json TEXT, ts REAL)" % table)
        self.db.execute("CREATE INDEX IF NOT EXISTS pool_lt ON pool(level, tier)")
        self.db.commit()
        # in-memory mirror of every key in asked + pool (fast duplicate checks)
        self.norm_texts, self.fact_keys, self.topic_keys, self.wordsets = set(), set(), set(), []
        for table in ("asked", "pool"):
            for nt, fk, tk in self.db.execute("SELECT norm_text, fact_key, topic_key FROM %s" % table):
                self._remember(nt, fk, tk)

    def _remember(self, nt, fk, tk):
        self.norm_texts.add(nt)
        self.fact_keys.add(fk)
        if tk:
            self.topic_keys.add(tk)
        ws = _words(nt)
        if len(ws) >= 4:
            self.wordsets.append(ws)

    def duplicate_reason(self, q):
        """None if new; otherwise a short reason string (for logs)."""
        nt, fk, tk = keys_for(q)
        with self.lock:
            return self._dup_locked(nt, fk, tk)

    def _dup_locked(self, nt, fk, tk):
        if nt in self.norm_texts:
            return "same text"
        if fk in self.fact_keys:
            return "same fact+answer"
        if tk and tk in self.topic_keys:
            return "same subtopic+answer"
        ws = _words(nt)
        if len(ws) >= 4:
            for other in self.wordsets:
                if jaccard(ws, other) >= config.NEAR_DUP_JACCARD:
                    return "near-duplicate text"
        return None

    def add_to_pool(self, level, tier, q):
        """Insert a validated question into the ready pool unless it duplicates anything.
        Returns None on success, or the duplicate reason."""
        nt, fk, tk = keys_for(q)
        with self.lock:
            reason = self._dup_locked(nt, fk, tk)
            if reason:
                return reason
            self.db.execute(
                "INSERT INTO pool (level, tier, category, subtopic, fact, norm_text, fact_key, topic_key,"
                " question_json, ts) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (level, tier, q.get("category"), q.get("subtopic"), q.get("fact"), nt, fk, tk,
                 json.dumps(q, ensure_ascii=False), time.time()))
            self.db.commit()
            self._remember(nt, fk, tk)
            return None

    def pop(self, level, tier):
        """Take the oldest ready question for (level, tier) and record it as asked. None if empty."""
        with self.lock:
            row = self.db.execute(
                "SELECT id, level, tier, category, subtopic, fact, norm_text, fact_key, topic_key,"
                " question_json FROM pool WHERE level=? AND tier=? ORDER BY id LIMIT 1",
                (level, tier)).fetchone()
            if not row:
                return None
            self.db.execute("DELETE FROM pool WHERE id=?", (row[0],))
            self.db.execute(
                "INSERT INTO asked (level, tier, category, subtopic, fact, norm_text, fact_key, topic_key,"
                " question_json, ts) VALUES (?,?,?,?,?,?,?,?,?,?)", row[1:] + (time.time(),))
            self.db.commit()
            return json.loads(row[9])

    def pool_counts(self):
        with self.lock:
            return {(lv, t): n for lv, t, n in
                    self.db.execute("SELECT level, tier, COUNT(*) FROM pool GROUP BY level, tier")}

    def avoid_facts(self, subtopics, limit=None):
        """Facts the generator should NOT reuse: those already used in the chosen sub-topics,
        plus a sample of the most recent ones overall."""
        limit = limit or config.AVOID_SAMPLE
        out = []
        with self.lock:
            per = max(3, limit // (2 * max(1, len(subtopics))))
            for st in subtopics:
                for (f,) in self.db.execute(
                        "SELECT fact FROM (SELECT fact, ts FROM asked WHERE subtopic=? UNION ALL "
                        "SELECT fact, ts FROM pool WHERE subtopic=?) ORDER BY ts DESC LIMIT ?", (st, st, per)):
                    out.append(f)
            rest = limit - len(out)
            if rest > 0:
                recent = [f for (f,) in self.db.execute(
                    "SELECT fact FROM (SELECT fact, ts FROM asked UNION ALL SELECT fact, ts FROM pool)"
                    " ORDER BY ts DESC LIMIT ?", (rest * 3,))]
                random.shuffle(recent)
                out.extend(recent[:rest])
        seen, uniq = set(), []
        for f in out:
            if f and f not in seen:
                seen.add(f)
                uniq.append(f)
        return uniq[:limit]

    def recent_categories(self, n=8):
        with self.lock:
            return [c for (c,) in self.db.execute(
                "SELECT category FROM (SELECT category, ts FROM asked UNION ALL SELECT category, ts FROM pool)"
                " ORDER BY ts DESC LIMIT ?", (n,))]

    def stats(self):
        with self.lock:
            a = self.db.execute("SELECT COUNT(*) FROM asked").fetchone()[0]
            p = self.db.execute("SELECT COUNT(*) FROM pool").fetchone()[0]
        return {"asked": a, "pool": p}

    def close(self):
        with self.lock:
            self.db.close()
