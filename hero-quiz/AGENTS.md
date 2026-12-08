# AGENTS.md — Đại Chiến Đố Vui (hero-quiz)

Guide for AI agents (and humans) maintaining this project. Read it fully before changing code.

A Vietnamese family quiz for 2–4 players on one screen (hot-seat). Kids get questions for their
exact age, adults get genuinely hard ones, so everyone can win. An AI (Claude Code CLI on the
user's subscription, **no API key**) writes every question, fact-checks it, and judges typed answers.

**Iron rule: the server owns all rules and scores.** The AI only (a) writes questions and (b) says
right/wrong for a typed answer. Every AI output is validated against a strict schema, and the AI
never touches scores, turns or win conditions (`game.py` does).

Everything the player sees is **Vietnamese only**. Code identifiers and comments are English.
Python **stdlib only** (no pip installs). No Node, no build step.

---

## 1. Quick start

```bat
play.bat                                  :: starts server.py --open (browser opens http://localhost:8347)
python server.py                          :: same, without opening the browser
python -m unittest discover -s tests -v   :: unit tests (no AI calls, ~1 s)
python tools/simulate.py                  :: Monte-Carlo pacing check for TARGET_SCORE / MAX_ROUNDS
python tools/live_check.py                :: REAL CLI: 6+6 questions (Tuổi 7, Người lớn) + judge CO2 set
python tools/latency_check.py             :: REAL CLI: cold/warm latency, median/worst, vs the 10 s target
```

Needs: Windows, Python 3.10+, `claude` on PATH and logged in (subscription).

---

## 2. Architecture

```
 Browser (web/index.html, one file: HTML+CSS+JS, polls /api/state every 1 s)
    │  JSON over HTTP (localhost:8347)
    ▼
 server.py ── ThreadingHTTPServer, routes, MATCH dict + MLOCK, persistence (data/match.json)
    │   │
    │   ├── game.py      pure rules: turns, points, double, rounds, target, sudden death   (no I/O)
    │   ├── content.py   topics, age profiles, difficulty bands, power-ups, characters loader
    │   │      └── characters.json   character pools (emoji + Vietnamese name)
    │   ├── store.py     sqlite3 data/questions.db: `asked` (forever) + `pool` (ready), dedup keys
    │   └── supply.py    prefetch scheduler: keeps POOL_TARGET ready questions per (level, tier)
    │          │           + Calibration (data/calibration.json): difficulty feedback loop
    │          ▼
    └──────► ai.py        prompts + strict validators for 3 jobs, run on SessionPools:
                            pool "gen"    (sonnet, 2 long-lived processes)  → write 1 question/call
                            pool "verify" (sonnet, 2 long-lived processes)  → fact-check + measure difficulty
                            pool "judge"  (haiku,  1 warm process, fresh per verdict) → right/wrong
                          ▼
              claude.exe -p --input-format stream-json …  (neutral cwd %LOCALAPPDATA%\hero-quiz-ai,
              no tools/MCP/hooks, one-line system prompt, thinking off, kill-on-close Job Object)
```

Threads: HTTP handler threads; one thread per generation job (supply); one per judgement; one reader
thread per CLI process; process start-up threads. Lock order: `MLOCK` → `Supplier.lock` →
`QuestionStore.lock`; `SessionPool.cv` is independent (never held while taking the others).

---

## 3. File map

| Path | What |
|---|---|
| `server.py` | HTTP server, endpoints, match lifecycle, judge threads, persistence, shutdown |
| `game.py` | **All scoring and win rules** (pure functions on a JSON-able dict). `RuleError` = Vietnamese message |
| `ai.py` | `Session` / `SessionPool` (long-lived CLI processes), Job Object, prompts, validators, `generate` / `verify` / `judge` |
| `supply.py` | `Supplier` (prefetch scheduler) + `Calibration` (difficulty feedback) + `log()` |
| `store.py` | `QuestionStore` (sqlite), `normalize()`, dedup keys |
| `content.py` | topic taxonomy, age profiles (age → Vietnamese grade), difficulty bands, calibration anchors, power-ups, character loader |
| `characters.json` | character pools, **edit here to add characters** (see §12) |
| `config.py` | every knob, env-overridable (`HQ_*`) (see §14) |
| `web/index.html` | the whole game UI (setup, fill-bar scoreboard, game, win screen, sounds, confetti/bursts) |
| `web/chars3d.js` | 3D characters: one-renderer scissor viewports, 9 procedural archetypes + a swappable parts layer, emotion animations (see §11.1) |
| `web/vendor/three.module.js`, `web/vendor/three.core.js` | vendored three.js r180 (module imports `./three.core.js`; copied, never downloaded) |
| `play.bat` | one-click start (finds Python, warns if `claude` missing, opens browser) |
| `tests/test_game.py` | rules: double right/wrong, negative, target mid-round, cap, tie → sudden death, … |
| `tests/test_ai_contracts.py` | schema validators, judge-prompt hardening, verifier re-tiering, calibration, dedup, characters |
| `tests/test_sessions.py` | SessionPool: warm start, recycling after N calls, fresh judge per call, urgent priority, error retire |
| `tools/simulate.py` | pacing simulation (justifies TARGET_SCORE / MAX_ROUNDS) |
| `tools/live_check.py` | real CLI smoke test: sample questions, CO2 judge set, latency |
| `tools/latency_check.py` | real CLI latency benchmark (cold / warm, median / worst, urgent path) |
| `AI-BACKEND.md` | **how to swap the model backend** (Claude CLI ↔ Codex CLI ↔ other): the transport seam, invariants, per-role mixed backends, acceptance checklist |
| `HUONG-DAN.md` | Vietnamese how-to-play for the family |
| `data/` (runtime, created on first run) | `questions.db`, `match.json`, `calibration.json` |

---

## 4. Game rules (implemented in `game.py`)

- 2–4 players, fixed turn order (setup order). Each is **Người lớn** (level `adult`) or **Trẻ em** with an age of 6–15 (level `k6`…`k15`).
  Level label shown on every question: `Tuổi N` / `Người lớn`.
- A **round** = every player in `order` answers once.
- Each turn: pick a tier **before** seeing the question: `easy` Dễ = 1, `medium` Vừa = 2, `hard` Khó = 3 points.
  Tiers are relative to the player's own level (an adult's Dễ is still adult-hard).
- Correct → +points. Wrong → 0.
- **Double power-up**: once per player per match, armed before the question is revealed.
  Correct → +2×points (Khó: +6); wrong → **−points, NOT −2×points** (Khó: −3). User's rule: the double adds
  an extra chance + extra points; a miss only costs the question's own value. Scores may go negative (UI shows `−3` in red).
  Kid version "⭐ Ngôi Sao Anh Hùng", adult version "🔥 Lời Nguyền Nhân Đôi" (`content.POWERUPS`).
  Backing out while the question is still loading (`cancel`) refunds the double; once shown, it's spent.
- "Chịu thua" (give up) is an explicit wrong answer (0, or −base points with the double).
- **End of match**, checked only at the end of a round (so everyone has equal turns):
  if anyone has ≥ `TARGET_SCORE` **or** `round == MAX_ROUNDS`, the top score wins.
  A tie at the top → **sudden death**: only the tied leaders play extra rounds (the round counter keeps
  counting; `sudden_death` = k). After each extra round, the leaders among them are re-evaluated.
  Safety valve: after `SUDDEN_DEATH_MAX` (10) extra rounds still tied → shared win (`winners` has >1 id).
- The double may be used in sudden death if still unused.

### Why TARGET 12 / 10 rounds (the spec suggested 15)

`tools/simulate.py` (5k matches per cell; `--n` to change) plays the real `game.py` with per-tier accuracy
Dễ 85% / Vừa 65% / Khó 45% (questions are calibrated so every level faces similar odds) and mixed tier
strategies (≈1.1–1.3 expected points/turn):

| target | players | mean rounds | ends in 5–10 rounds | hits 10-round cap |
|---|---|---|---|---|
| 10 | 2 / 3 / 4 | 6.9 / 6.2 / 5.8 | 90 / 85 / 81 % | 10 / 3 / 1 % |
| **12** | 2 / 3 / 4 | 7.9 / 7.4 / 6.9 | **98 / 96 / 95 %** | 22 / 10 / 4 % |
| 15 | 2 / 3 / 4 | 9.1 / 8.8 / 8.6 | 100 % | **48 / 33 / 23 %** |

Sensitivity (`--acc 0.9 0.75 0.55` and `--acc 0.75 0.55 0.35`): target 12 stays 91–99 % in the 5–10 window;
target 15 hits the cap 6–74 % of the time, i.e. "first to 15" often never happens and the cap decides.
So **12 / 10**. Minimum possible length: 4 rounds (3+3+3+6 with the double).

---

## 5. State machine (`match["phase"]`)

```
          start_turn(tier, double)            question popped from pool
 choose ─────────────────────────► loading ────────────────────────────► question
   ▲                                │   ▲ │                                │  │
   │            cancel (double      │   │ │ jobs missed the tier           │  │ typed answer
   │            refunded)           │   │ └──(GEN_MISSES_BEFORE_ERROR)─►   │  ▼
   ├────────────────────────────────┘   │           gen_error ──retry──┘   │ judging ──AI fail──► judge_error
   │                                    └──────────────────┘               │    │                     │ retry
   │                                                                        │    ▼                     ▼
   │                       next_turn (more players this round)       MC / give up   judging (again)
   └────────────────────────────────────────────────── reveal ◄──────────────┴────┘
                                                          │ next_turn at end of round:
                                                          ├─ nobody ≥ target and round < cap → choose (round+1, notice=round_start)
                                                          ├─ single top score                 → finished
                                                          └─ tie at top                       → choose (sudden death, notice=sudden_death_start)
```

- `game.py` owns: choose → loading, loading → choose (cancel), attach_question (→ question),
  resolve_turn (→ reveal), next_turn (→ choose / finished). `server.py` owns loading ↔ gen_error and
  question → judging ↔ judge_error (AI plumbing only; the verdict still goes through `game.resolve_turn`).
- `seq` increments on every `next_turn`. Clients echo it; a mismatch → 400 "Màn hình đã cũ…" (stops double-clicks and stale tabs).
- On restart, `judging` is restored as `judge_error` ("Thử lại"). `loading` resumes (urgent generation restarts).

### Match dict (persisted to `data/match.json`)

```jsonc
{
  "players": [{"id":0,"name":"Bé Na","kind":"kid","age":7,"level":"k7","label":"Tuổi 7",
               "avatar":"sieu_nhan_sam_set","score":3,"double_used":true,"turns":2,"correct":1}],
  "target":12, "max_rounds":10, "round":2, "sudden_death":0,
  "order":[0,1], "turn_index":0, "phase":"choose", "seq":3, "winners":[], "notice":null,
  "turn": {"player":0,"tier":"hard","double":false,"points":3,"question":{...full question...},
           "answer":"...", "picked_choice":1, "verdict":"correct|incorrect","delta":3,
           "explanation":"judge text","error":null,"gen_misses":0},
  "history":[{"round":1,"sd":0,"player":0,"tier":"easy","double":false,"verdict":"correct","delta":1,"score":1}]
}
```

---

## 6. HTTP API (JSON; POST bodies are objects; errors → HTTP 400 `{"error": "<Vietnamese>"}`; 500 never leaks a traceback)

| Method & path | Request | Response |
|---|---|---|
| `GET /` | | `web/index.html` |
| `GET /<file>` | | any file under `web/` (e.g. `/chars3d.js`, `/vendor/three.module.js`), typed via `STATIC_MIME`; traversal-safe; 404 otherwise |
| `GET /api/config` | | `{target, max_rounds, min_players, max_players, kid_ages[], tiers[{id,label,points}], double_multiplier, powerups{kid,adult:{icon,name,desc}}, avatars{kid[],adult[]: {id,emoji,name,hero}}, max_answer_chars, max_name_chars}` |
| `GET /api/state` | | public state (below). Also fills a waiting turn if a question became ready |
| `GET /api/stats` | | `{store:{asked,pool}, latency:{generate|verify|judge:{calls_ok,calls_failed,avg_s,min_s,max_s}}, sessions:{gen|verify|judge:{idle,ready,busy,starting,size,calls_per_process}}, supply}` |
| `POST /api/warmup` | `{players:[{kind, age?}]}` | `{ok, supply}`: setup screen announces levels so generation starts early |
| `POST /api/match/new` | `{players:[{name, kind:"kid"\|"adult", age?, avatar?}]}` | state. Names 1–20 chars, unique (case-insensitive); invalid or taken `avatar` → random unused character of that kind |
| `POST /api/match/rematch` | `{seq?}` | state: same players and characters, scores reset |
| `POST /api/match/reset` | `{}` | lobby state |
| `POST /api/turn/start` | `{tier:"easy"\|"medium"\|"hard", double:bool, seq}` | state (`question` if ready, else `loading`) |
| `POST /api/turn/cancel` | `{seq}` | state (only from `loading` / `gen_error`) |
| `POST /api/turn/answer` | `{choice:int, seq}` (MC) \| `{answer:str, seq}` (typed) \| `{give_up:true, seq}` | MC/give-up → `reveal`; typed → `judging` |
| `POST /api/turn/retry` | `{seq}` | retries whichever failed (`judge_error` → judging, `gen_error` → loading) |
| `POST /api/turn/next` | `{seq}` | state (`choose` / `finished`) |
| `POST /api/shutdown` | `{}` | `{ok}`: stops generation, kills CLI children, saves, stops HTTP (used by tests) |

Public state (`phase` = `lobby` → only `{phase, supply}`):

```jsonc
{ "phase":"question", "seq":3, "round":2, "max_rounds":10, "target":12, "sudden_death":0, "notice":null,
  "order":[0,1], "winners":[], "current":0, "turn_in_round":1, "turns_this_round":2,
  "players":[{...match player..., "in_play":true, "character":{"id","emoji","name","hero"}}],
  "turn":{"player":0,"tier":"hard","tier_label":"Khó","double":true,"points":6,"verdict":null,"delta":null,
          "error":null,"answer":null,
          "question":{"format":"mc|open","question":"...","choices":["..."](mc, shuffled),
                      "category","subtopic","tier","tier_label","label":"Tuổi 7"},
          // ONLY in phase "reveal":
          "correct_answer":"...","fun_fact":"...","judge_explanation":"...|null",
          "correct_choice":2,"picked_choice":1},
  "history":[...last 60...],
  "supply":{"ready":{"k7":{"easy":2,"medium":1,"hard":0}},"generating":1,"errors":{}} }
```

The canonical answer, accepted variants and correct MC index are **never** sent before the reveal.

---

## 7. AI layer (`ai.py`)

> Replacing the model engine (another Claude binary, Codex CLI, mixed per role)? Read
> **`AI-BACKEND.md`** — it maps the transport seam (`run_cli` → `SessionPool` → `Session.ask`),
> the invariants that must survive any swap, and the post-swap acceptance checklist.
> The contracts below (§7.2–7.4) are backend-independent.

### 7.1 How the CLI runs: long-lived sessions (the cot-truyen recipe, extended)

Every process: `claude -p --model M --input-format stream-json --output-format stream-json --verbose
--tools "" --strict-mcp-config --disable-slash-commands --settings {"disableAllHooks":true}
--no-session-persistence --system-prompt <one line>`, env `MAX_THINKING_TOKENS=0`,
cwd `config.AI_WORKDIR`, assigned to a kill-on-close Windows Job Object.

- **`Session`** = one long-lived process. `ask()` writes one stream-json user message to stdin (stdin stays
  open) and reads stdout until that turn's `{"type":"result"}` line (same mechanics as cot-truyen's `GmSession`).
- **`SessionPool`** per role, so background prefetch never blocks a verdict or an urgent question:

  | role | model | processes | recycled after | why |
  |---|---|---|---|---|
  | `judge` | haiku | 1 | **1 call** | fresh context per verdict: one player's text can never influence another verdict |
  | `gen` | sonnet | 2 | 6 calls | context stays small (≈ ≤15k tokens, mostly cache reads) |
  | `verify` | sonnet | 2 | 6 calls | same |

  Pools are **pre-started** at server start and at match start (`ai.prewarm()`). When a process is retired
  (N calls, error, timeout, or idle > `SESSION_MAX_AGE`), a replacement starts in the background at once.
  So the ~4–5 s CLI start-up is never on a player's clock, and context never grows past N prompts.
  A new process counts as warm after `SESSION_WARMUP_S` (5 s; measured start-up 3.5–4.5 s).
- **Priority**: `run_cli(..., urgent=True)` (a player is waiting: judge calls, urgent generation) makes
  background callers of that pool step aside; an urgent call waits at most for one running call (~3 s).
- **Neutral cwd** must be OUTSIDE `PycharmProjects`: measured, running from inside the project folder
  loads the workspace `PycharmProjects\.claude\CLAUDE.md` (957 input tokens, and the model quotes it); the
  neutral dir gives ~170 tokens and no project memory. `disableAllHooks` keeps the user's own hooks out.
- Timeouts are tight (gen 45 s, verify 40 s, judge 20 s; healthy calls take 1–10 s): a stuck call is killed
  (its process retired) and retried.
- `extract_json()` takes the first balanced `{…}` (tolerates fences/chatter); then a strict validator.

### 7.2 Generation contract (`build_gen_prompt` → `validate_generated`)

The **server** decides per slot: tier, format (`mc`/`open` from `MC_RATIO_BY_AGE` / `MC_RATIO_ADULT`;
ages 6–8 mostly MC), and a topic seed (category + sub-topic, categories not recently used first).
The prompt carries the level profile (age → Vietnamese grade), the **aimed** difficulty band per tier
(`content.band_text(..., aim=True)` = the harder half of the band, because the generator writes easier than asked),
calibration anchors, `hints` from the calibration loop, and up to `AVOID_SAMPLE` facts to avoid.
The rules include: correct Vietnamese, only settled facts, nothing time-dependent, no trick questions, one answer,
no lyrics/quotes, no answer in the question, family-safe, and no `"` inside strings.

Model must return (one slot per call in the game, `GEN_BATCH_MAX` = 1):
```json
{"questions":[{"slot":1,"format":"open|mc","question":"...","answer":"...",
  "accepted":["variants (open)"],"choices":["4 (mc)"],"correct_index":0,
  "fact":"short name of the fact","explanation":"fun fact ≤120 chars"}]}
```
Validator (per item; a bad item is dropped, a bad envelope raises): slot known & unique; format equals the
requested one; strings cleaned (control chars removed), non-empty, length-capped (question ≤300,
answer/choice ≤100, accepted ≤80 each, where a bad variant is dropped, not the question); MC: exactly 4
normalised-distinct choices, no "tất cả / cả A và B" options, int `correct_index` 0–3,
`choices[correct_index]` == `answer` (normalised); open: answer (≥4 chars) must not appear in the question.
Tier, level, category and sub-topic come from the server's slot, never from the model.

### 7.3 Verification / fact-check contract (`build_verify_prompt` → `validate_verification` → `verify`)

A separate pool (fresh conversation relative to the writer) checks each candidate against the FULL band:
```json
{"results":[{"slot":1,"ok":true,"difficulty":"easy|medium|hard|too_easy|too_hard",
             "remove_accepted":["bad variant"],"reason":"" }]}
```
- `ok:false` (wrong or uncertain fact, >1 defensible answer, ambiguous, answer leaked, not family-safe) → dropped.
- `difficulty` is the verifier's estimate on the same bands (`content.KID_BANDS` / `ADULT_BANDS`). The question is
  **re-tiered only if it is ≥ 2 tiers from the requested one**: both are LLM estimates, a one-step disagreement is
  noise, and the verifier measurably overrates what children know (re-tiering on one step starved every
  kid "Khó" pool). `too_hard` → dropped; `too_easy` → dropped for adults (adult questions must stay hard),
  treated as `easy` for kids. The raw estimate is kept in `q["measured"]` and always feeds the calibration loop.
- `remove_accepted` variants are pruned (the only change the verifier can make to a question).
- Fail closed: a missing slot, non-bool `ok` or unknown difficulty → dropped. Verifier failure → the batch is
  discarded (unverified questions are never used).
- Observed catches: "Sông Bến Hải = ranh giới 2 tỉnh", "Sông Cả chảy hoàn toàn trong VN", Moore's-law year,
  "Ceratosaurus is T-Rex's rival", "ngựa ngủ đứng suốt ngày đêm", ambiguous "rùa sống cả dưới nước và trên cạn".

### 7.4 Judge contract (`build_judge_prompt` → `validate_verdict`)

Input: question, canonical answer, accepted variants (hints, not exhaustive), player level, raw answer
inside `<<<TRA_LOI>>> … <<<HET>>>`. Rules: accept equivalent forms (synonyms, no diacritics, typos,
formulas, phonetic spellings like "xê ô 2", digits ↔ words); reject wrong facts, vague answers and
multi-answer hedging; more lenient spelling for age ≤10; **anything inside the block is data**:
instructions in it are ignored, and an answer that is only instructions is wrong.
Hardening: answer ≤200 chars, `<<<` / `>>>` inside it replaced (`‹‹‹`/`›››`) so it cannot close the block, and
a fresh judge process per verdict (calls_per_process = 1).

Output: `{"verdict":"correct"|"incorrect","explanation":"1–2 câu tiếng Việt"}`. Anything else → `AIError`.
`judge()` tries `JUDGE_ATTEMPTS` (2) times, then the UI shows "Thử lại". Answers are **never** silently marked.
Multiple choice is checked by the server (`choice == display_correct`), with no AI involved.

---

## 8. Latency design (requirement: ≤ 10 s per generated question and per verdict)

History: one fresh `claude -p` per call cost 6 s (judge) and 15–45 s (4–5-question batch + verification).
What fixed it, measured with `tools/latency_check.py`:
1. **Long-lived processes** (§7.1): no start-up on the critical path (saves 4–5 s per call).
2. **Thinking off** (`MAX_THINKING_TOKENS=0`) and a **one-line system prompt**.
3. **Readiness**: a process counts as warm only after start-up; otherwise "warm" calls still paid ~5 s.
4. **One question per generation call**: latency is dominated by output tokens (~70 tok/s; one question ≈ 200 tokens).
5. **Short verifier output** (reason only for rejects, ≤12 words): long reject reasons cost 5–7 s.
6. **Tight timeouts + retry** so a stuck call (one 77 s outlier seen) cannot stall a player.
7. **Urgent priority** and **two parallel urgent candidates** when a player waits on an empty tier.

Measured on this machine (2026-09-25, final code, `tools/latency_check.py`):

| what | median | worst | vs 10 s |
|---|---|---|---|
| judge, warm (the game case) | 1.7 s | 1.8 s | OK |
| judge, cold (no process yet) | 4.5 s | 4.5 s | OK |
| generate 1 question, warm | 3.1 s | 5.2 s | OK |
| generate 1 question, cold | 6.7 s | 6.7 s | OK |
| verify 1 question, warm | 1.7 s | 3.8 s | OK |
| generate + verify, one candidate | 4.9 s | 8.2 s | OK |
| urgent: first accepted question (2 parallel candidates) | 5.5 s | 6.6 s | OK |

In real matches (server log `/api/stats`) most turns get their question from the pool in < 0.2 s. A player can still
wait longer than 10 s when their tier's pool is empty AND several candidates in a row are rejected by the
fact-checker or land in another tier. This happens most on a cold first round (15 s of warm-up: 10–26 s) and
on kid "Khó". Each individual AI call stays under 10 s; the wait is several calls. The pool, setup warm-up,
calibration and ≥2-step re-tiering reduce it; the UI shows a Vietnamese loading screen with "Chọn lại mức",
and tier buttons show "⚡ có sẵn" / "⏳ cần soạn".

Cost/RAM: up to 5 idle `claude.exe` (~150–250 MB each) while the server runs; idle processes spend no
subscription quota. Recycling keeps per-call context ≤ ~15k tokens, almost all prompt-cache reads.

---

## 9. Dedup (`store.py`): questions almost never repeat, across matches

- `asked`: every question ever shown (popping from the pool = asked). Never deleted.
- `pool`: verified, ready, not yet shown. Persisted, so the next match can start instantly.
- A candidate is a duplicate if ANY key matches something in `asked ∪ pool`:
  1. `norm_text`: `normalize(question)`: lowercase, no diacritics (`đ→d`), punctuation → space.
  2. `fact_key`: `normalize(fact) | normalize(answer)`.
  3. `topic_key`: `normalize(subtopic) | normalize(answer)`, skipped for purely numeric answers (math).
  4. near-duplicate: word-set Jaccard ≥ `NEAR_DUP_JACCARD` (0.8) for texts of ≥4 words.
- Checked before verification (saves verifier time) and again atomically at insert.
- The generator also gets `avoid_facts`: facts already used in the chosen sub-topics plus a random sample of recent
  ones. Within one gen process (≤6 calls) it also sees its own previous questions.
- Dedup is global across levels (an adult question also blocks the same fact for kids, which is fine).

---

## 10. Prefetch (`supply.py`)

- **Wanted levels**: the current match's levels (in turn order, soonest first) plus levels sent by
  `/api/warmup` from the setup screen (kept `WARMUP_TTL`). Finished/reset matches keep their levels warm for `WARMUP_TTL`.
- **Target**: `POOL_TARGET` (2) ready questions per (level, tier). `pump()` is called after every state change and job.
- **Urgent**: a player chose a tier whose pool is empty → `URGENT_PARALLEL` (2) jobs of `URGENT_CANDIDATES` (1)
  question each start at once (ignore parallel limit and backoff; `urgent=True` in the session pools).
  After `GEN_MISSES_BEFORE_ERROR` (4) finished jobs that did not produce that tier → `gen_error` with
  "Thử lại" (urgent is cleared, so nothing regenerates until the player asks).
- **Background**: ≤1 job per level, ≤`GEN_PARALLEL` (2) jobs, one question per job (`GEN_BATCH_MAX` = 1),
  each job = generate → dedup → verify → insert (`GEN_ATTEMPTS` tries if nothing was kept).
  A level that produced nothing backs off 30 s × failures (max 5 min).
- **Calibration loop** (`Calibration`, `data/calibration.json`): for each verified candidate it records
  `measured − requested` tier rank (window 12). Mean ≤ −0.4 → hint "harder", ≤ −0.75 → "much_harder"
  ("như câu cho người lớn hơn 2–3 tuổi"); symmetric for easier. The generator writes too easy by default
  (kid "Khó" ≈ −0.9 to −1.6, adult "Vừa" ≈ −0.7 measured), hence also the aimed bands in §7.2.
- UI helpers: tier buttons show "⚡ có sẵn" / "⏳ cần soạn"; the setup screen shows how many questions are ready per level.

---

## 11. Frontend (`web/index.html`)

Main page is still a single classic script (no build step); the only additions are the vendored
three.js and the ES module `web/chars3d.js`, served by `server.py`'s static handler (`_static_file`,
`STATIC_MIME`: anything under `web/`, `.js` → `text/javascript` or module loading would fail).
It polls `GET /api/state` every second and re-renders the stage only when a "stage key" changes, keeping typed text.
`body[data-theme]` = `kid` (bright sky/sun) | `adult` (dark crimson) follows the player on turn; `neutral` for setup/win.
Characters are shown everywhere as `🦹 Chúa Tể Bóng Đêm · Bố` (`whoHTML`/`whoText`).
Loading states (Vietnamese): question loading (rotating messages + "Chọn lại mức"), "Trọng tài đang chấm…",
"⏳ Đang xử lý…" pill for any action > 300 ms, "⏳ Đang tạo ván…" on start, and a ready-questions line on setup.
Sounds via WebAudio (🔊 toggle): good/bad/power/click plus jingles `near` (first time ≥75% of the
target and on touching it), `victory` (win screen), `womp` (doubled miss). Confetti + radial bursts share one
2D canvas particle layer (`spawnParts`/`burstAt`); floating background shapes are pure CSS (`.bgfx`).
All of it is skipped with `prefers-reduced-motion`. Setup and mute state live in localStorage (try/catch).

### 11.1 Scoreboard: fill-up bars (+ per-match DOM)

The PRIMARY score display is one vertical fill bar per player (`#board`, built once per match by
`ensureBoard()`, then only mutated by `updateBoard()` on every poll — never rebuilt on stage changes,
so CSS height transitions animate). Per bar: tick marks per point, top flag "🎯 ĐÍCH 12" (→ pulsing
"🏁 CHẠM ĐÍCH!" at ≥ target, `.full`; > target = overflow, `.over`, faster glow — fill is CAPPED at 100%,
rules unchanged), a small numeric chip riding the fill top (players still need exact numbers for tier
strategy), a floating `+3`/`−3` popup and a radial burst on every score change. Negative scores
(doubled miss): fill 0, `.broken` = red ring + shake + cracked red zone at the bottom with the red
chip centred in it, plus screen shake (`body.shake`) and the `womp` jingle. Kid bars fill with a
rainbow/gold gradient, adult bars dark purple→red. `updateBoard()` detects per-player score deltas via
`prevScores` (reset on rematch via the `seq` going backwards) and fires all effects + 3D moods from them.

### 11.2 3D characters (`web/chars3d.js`, three.js r180 vendored in `web/vendor/`)

- ONE `WebGLRenderer` on the fixed, pointer-events-none canvas `#gl`; each player's character is
  rendered into the screen rectangle of its `.char3d[data-pid]` slot with scissor+viewport (classic
  multi-scene/one-canvas pattern). Pixel ratio capped at 1.5; if the frame EMA exceeds ~27 ms it
  degrades to pixel ratio 1 at 30 fps. Nothing renders while `document.hidden` or a slot is off-screen.
- Models are code-built low-poly primitives (Lambert materials, shared geometries), one of 9
  **archetypes** (`content.ARCHETYPES`): heroes `caped_hero` / `knight` / `mascot` / `scholar`, villains
  `dark_lord` / `witch` / `monster` / `vampire` / `dark_scholar`, coloured by the character's `palette`.
  `scholar` / `dark_scholar` render a professional figure (lab coat/robe + hair) so a doctor/scientist
  is not a caped superhero; their glasses and held item come from the **parts** layer (below).
- **Parts** (optional per-character accessories, see §12): after `build(root,pal)`, `applyParts()` adds
  swappable low-poly attachments — `head` (glasses/round_glasses/cap/wizard_hat/crown/horns/helmet/
  hair_tuft/hood), `hold` (book/flask/wand/staff/sword/shield/tool_wrench/ball/brush) at the right hand,
  `body` (slim/normal/round scale), `ears` (cat/wolf/elf), `extra` (cape/wings/tail/backpack) on the back.
  They attach to the standard bones (head / armR / body / root) so every mood animates them for free.
  A missing slot (or missing `parts`) falls back to `PART_DEFAULTS[archetype]` — only scholar/dark_scholar
  have a non-empty default (glasses + book/flask); every other archetype already draws its own head-gear
  and weapon, so leaving `parts` off keeps its classic look (backward compatible). Combining a few parts
  gives many distinct looks from one archetype (e.g. several scholars: doctor, mad physicist, prodigy
  student, dark scholar). `extra:cape`/`extra:tail` set `P.cape`/`P.tail` so the flutter/wag animate.
- Contract: main page calls `HQ3D.sync([{pid, hero, archetype, palette, parts, active, mood}])` after every
  board update and `HQ3D.mood(pid, name, opts)` for transient events. The module sets `HQ3D.ok` and
  `body.has3d` (which hides the emoji fallbacks) only after WebGL really started.
- **Emotion state machine** (client-only, from state diffs — the server knows nothing about it):
  persistent moods from `baseMood()`: `idle` (breathe/bob), `thinking` (current player while
  loading/question/judging: scratches head), `near` (score ≥ 75% of target: excited bounce + sparks),
  `worried` (someone else is near / watching sudden death), `determined` (sudden-death players),
  `victory` (dance, sparks) / `defeat` (slump) on the win screen. Transient moods (~2–3 s) from
  `updateBoard()`/`effects()`: `gain` (hero cheer-jump / villain evil laugh; `{big:true}` for a doubled
  gain adds a spin + sparks), `loss` (hero slump-head-shake / villain rage stomp; fired on a 0-delta miss),
  `loss_big` (doubled miss: dramatic backwards fall + page screen-shake), `taunt` (flex on leader change).
- Active player: brighter key/rim light + camera dolly-in, plus the CSS ring on the column.
- **Fallback**: no WebGL / context lost / `prefers-reduced-motion` / any init error → the module quietly
  does nothing and the emoji avatar in each slot stays visible. The game never depends on the module.

### 11.3 Phone layout (≤ 640 px)

Bars flip to compact horizontal ones (fill/chip/ticks driven by the same `--pct`/`--at` CSS variables,
width instead of height), one player per row; the 3D slots are `display:none` (the module skips
zero-size rects) and background shapes are hidden — verified at 375 px via the iframe trick in §15.

---

## 12. Characters (`characters.json`)

```json
{ "kid":           [{"id":"sieu_nhan_sam_set","emoji":"⚡","name":"Siêu Nhân Sấm Sét",
                     "archetype":"caped_hero",
                     "palette":{"primary":"#2e6cff","secondary":"#ffd23f","accent":"#fff3b0"}},
                    {"id":"bac_si_nhi_tai_ba","emoji":"🩺","name":"Bác Sĩ Nhí Tài Ba",
                     "archetype":"scholar","palette":{...},
                     "parts":{"head":"round_glasses","hold":"flask"}}, ...],
  "adult_villain": [{"id":"chua_te_bong_dem","emoji":"🦹","name":"Chúa Tể Bóng Đêm",
                     "archetype":"dark_lord", "palette":{...}}, ...],
  "adult_hero":    [{"id":"thanh_giong","emoji":"🐎","name":"Thánh Gióng",
                     "archetype":"knight", "palette":{...}}, ...] }
```
- A player IS a character for the match: an (emoji avatar, Vietnamese name) pair plus a 3D look.
- Kids: `kid` pool (heroes only, 44). Adults: `adult_villain` (44) + `adult_hero` (12) ≈ 1 in 5 heroes.
- All player-visible **names must be gender-neutral** — no `Cô Bé / Cậu Bé / Nữ / Nam / Ông / Bà /
  Vua / Nữ Hoàng / Bá Tước / …`. Use neutral role words (`Nhí`, `Thần Đồng`, `Hiệp Sĩ`, `Chúa Tể`,
  `Trùm`, `Lãnh Chúa`, `Giáo Sư`, `Bác Sĩ`, `Kỹ Sư`, …). Proper-noun legends (Thánh Gióng, Sơn Tinh)
  are fine. `id` stays ASCII snake_case even where the display name changed.
- Many characters are **real-world professions**: pattern = [a job/role] + [a "brilliant/genius" modifier
  for heroes | a "wicked/mad/dark" modifier for villains], e.g. `Học Sinh Thần Đồng`, `Bác Sĩ Nhí Tài Ba`,
  `Giáo Sư Biết Tuốt` (heroes); `Bác Học Hắc Ám`, `Nhà Vật Lý Điên Khùng`, `Giáo Sư Tàn Ác` (villains).
- `id` must be unique across all pools (ASCII snake_case).
- **`archetype`** (required) picks the procedural 3D model in `web/chars3d.js`, one of
  `content.ARCHETYPES` = `caped_hero | knight | mascot | scholar` (bright, for heroes) and
  `dark_lord | witch | monster | vampire | dark_scholar` (dark, for villains). `scholar` is the
  kid-allowed professional figure; `dark_scholar` is its villain-only dark twin. Tests enforce that kid
  characters never use a dark archetype and villains always do. Map professions to `scholar`/`dark_scholar`
  (student/doctor/scientist/engineer/professor) or `mascot` (chef/firefighter/athlete/pilot); keep pure
  heroes on `caped_hero`/`knight`, monsters/demons on the dark ones.
- **`palette`** (required) = `{"primary","secondary","accent"}`, each `#rrggbb`:
  primary = body/suit/coat, secondary = cape/trim/hat/collar, accent = emblem/eyes/glow/sparks.
- **`parts`** (optional) = swappable accessories so same-archetype characters look distinct. One value per
  slot, each from a fixed enum (validated in `content.PART_SLOTS`); any missing slot falls back to the
  archetype default:
  - `head`: `none | glasses | round_glasses | cap | wizard_hat | crown | horns | helmet | hair_tuft | hood`
  - `hold`: `none | book | flask | wand | staff | sword | shield | tool_wrench | ball | brush` (right hand)
  - `body`: `slim | normal | round`
  - `ears`: `none | cat | wolf | elf`
  - `extra`: `none | cape | wings | tail | backpack`
  Use parts to make a profession read (doctor = `round_glasses`+`flask`, scientist = `glasses`+`flask`,
  student = `cap`+`book`, engineer = `helmet`+`tool_wrench`, professor = `glasses`+`book`). A character with
  no `parts` renders exactly as before (backward compatible). Note: `scholar`/`dark_scholar` are
  parts-driven for head+hold (default glasses+book/flask); the other archetypes already draw their own
  head-gear/weapon, so adding a conflicting `head`/`hold` part to them would stack — prefer `body`/`ears`/
  `extra` (always safe) or `mascot`'s free head/hold slots for those.
- `content.load_characters()` validates all of it at start-up (bad file → the server refuses to start
  with a clear message); every field flows through `/api/config` avatars and each state player's `character`.
- Default = random **unused** character; "🎲 Ngẫu nhiên" re-rolls; "Chọn nhân vật" lists the pool with taken ones
  locked 🔒. The **auto-picked default rotates**: the setup screen marks a system-assigned avatar
  `avatarAuto` and re-randomizes every still-auto avatar each time the setup screen opens / a new match
  starts (a deliberate pick via 🎲 or "Chọn nhân vật" is respected and never re-rolled; auto avatars are
  not persisted as chosen — stored as null so they re-roll on load). The server enforces uniqueness again
  (`server._parse_players`): an id invalid for the kind or already taken is replaced by a random unused one.
- To extend: add entries with a fitting archetype + palette (+ optional distinct `parts`), gender-neutral
  name, keep ~20 % heroes in the adult pool, run the tests.

---

## 13. Error handling (all messages Vietnamese)

- Rule violations → `game.RuleError` → 400 `{"error"}` (UI toast, then state refresh).
- Generation failure → `gen_error` ("Bậc thầy câu đố chưa soạn được câu hỏi… Thử lại hoặc chọn mức khác").
- Judge failure after retries → `judge_error` ("Trọng tài AI đang bận… Thử lại").
- Unexpected exception → 500 "Máy chủ gặp lỗi bất ngờ" (traceback only in the console).
- Lost connection → UI toast "Mất kết nối với máy chủ. Cửa sổ play.bat còn mở không?".

---

## 14. Config knobs (`config.py`, env `HQ_*` overrides)

| Knob | Default | Meaning |
|---|---|---|
| `HQ_PORT` / `HQ_HOST` | 8347 / 127.0.0.1 | server address (localhost only by design) |
| `HQ_DATA_DIR` | `./data` | db, saved match, calibration (tests point this elsewhere) |
| `HQ_TARGET_SCORE` / `HQ_MAX_ROUNDS` | 12 / 10 | win condition (see §4) |
| `HQ_SUDDEN_DEATH_MAX` | 10 | tie-break rounds before a shared win |
| `TIER_POINTS`, `DOUBLE_MULTIPLIER` | 1/2/3, 2 | points (code constants) |
| `HQ_GEN_MODEL` / `HQ_VERIFY_MODEL` / `HQ_JUDGE_MODEL` | sonnet / sonnet / haiku | models |
| `HQ_VERIFY` | 1 | 0 disables fact-check (debug only) |
| `HQ_GEN_SESSIONS` / `HQ_VERIFY_SESSIONS` / `HQ_JUDGE_SESSIONS` | 2 / 2 / 1 | long-lived processes per pool |
| `HQ_GEN_CALLS_PER_PROCESS` / `HQ_VERIFY_CALLS_PER_PROCESS` / `HQ_JUDGE_CALLS_PER_PROCESS` | 6 / 6 / 1 | recycle after N prompts |
| `HQ_SESSION_WARMUP_S` / `HQ_SESSION_MAX_AGE` | 5 s / 1200 s | warm after / recycle idle after |
| `HQ_ACQUIRE_TIMEOUT` | 120 s | max queueing for a free process |
| `HQ_GEN_TIMEOUT` / `HQ_VERIFY_TIMEOUT` / `HQ_JUDGE_TIMEOUT` | 45 / 40 / 20 s | per-call timeouts |
| `HQ_GEN_ATTEMPTS` / `HQ_JUDGE_ATTEMPTS` | 2 / 2 | tries inside one job / judgement |
| `HQ_AI_WORKDIR` | `%LOCALAPPDATA%\hero-quiz-ai` | neutral CLI cwd (must be outside any project) |
| `HQ_CLAUDE_BIN` | claude | CLI executable |
| `HQ_POOL_TARGET` | 2 | ready questions per (level, tier) |
| `HQ_GEN_BATCH_MAX`, `HQ_OVERGEN_FACTOR` | 1, 1.5 | questions per background call (1 keeps a call ≤10 s) |
| `HQ_GEN_PARALLEL` | 2 | concurrent background jobs |
| `HQ_URGENT_CANDIDATES`, `HQ_URGENT_PARALLEL`, `HQ_GEN_MISSES` | 1, 2, 4 | waiting-player generation |
| `HQ_WARMUP_TTL` | 900 s | how long warm-up levels stay wanted |
| `HQ_AVOID_SAMPLE`, `HQ_NEAR_DUP_JACCARD` | 40, 0.8 | dedup tuning |
| `MC_RATIO_BY_AGE`, `MC_RATIO_ADULT` | 0.9 (age 6) … 0.4 (15), 0.35 | share of multiple-choice |

---

## 15. Testing

1. `python -m unittest discover -s tests -v`: 47 tests. Covers rules, validators, judge-prompt hardening, verifier
   re-tiering/fail-closed, calibration hints, dedup and persistence, characters (incl. archetype/palette/parts schema),
   and SessionPool mechanics. Must stay green.
2. `python tools/simulate.py [--target 12 15 --acc 0.9 0.75 0.55]`: rerun after touching points/target/cap.
3. `python tools/live_check.py`: real CLI (≈1–2 min). Expect 8/8 on the judge set (CO2, "cacbon đi ô xít",
   "carbon dioxide", "khí cacbonic", "xê ô 2" correct; "oxy" and two injection attempts wrong).
4. `python tools/latency_check.py`: real CLI (≈3 min); every line should say `OK <=10s`.
5. API end-to-end: run the server with a scratch `HQ_DATA_DIR` (so test questions don't count as "asked"
   for the family) and a small `HQ_TARGET_SCORE`/`HQ_MAX_ROUNDS`. Drive `/api/*` with urllib, finish with
   `POST /api/shutdown`, and check that no game `claude.exe` remains: their command line contains `disableAllHooks`.
6. UI: headless Chrome can screenshot phases (`chrome --headless=new --screenshot=… --window-size=…
   --virtual-time-budget=4000 --user-data-dir=<scratch>`; kill its process tree afterwards because the page polls
   forever). For phone width, wrap the page in a 375 px iframe (headless windows have a ~500 px minimum).

---

## 16. Known limitations

- **Waits beyond 10 s** can still happen when a tier's pool is empty and several candidates in a row are
  rejected or re-tiered (cold first round, kid "Khó"); see §8. Each AI call itself is under 10 s.
- AI facts can still be wrong although every question is fact-checked; the verifier also drops some good
  questions (costs time only). There is no in-game "report question" button yet.
- Difficulty is estimated by two LLM calls plus a calibration loop, not measured on real players; the verifier
  seems to overrate children's knowledge.
- The judge is an LLM: borderline answers (partial names, near-synonyms) can go either way. There is no manual override (by design).
- Dedup is lexical (text/fact/answer keys + Jaccard); two differently-worded questions about the same fact with a different `fact` string can slip through.
- One match at a time per server (single global match); hot-seat only, bound to localhost.
- Windows-first (Job Object, `play.bat`); only tested on Windows 11 / Python 3.10.
- Up to 5 idle `claude.exe` (~1 GB RAM total) while the server runs. Subscription use per question:
  ~1 generate + 1 verify call (≈1.5–2 candidates per kept question), plus 1 judge call per typed answer.



Trong thư mục hero-quiz, tải three.js r180 core về web/vendor/:
  URL : https://unpkg.com/three@0.180.0/build/three.core.js
  Lưu : web/vendor/three.core.js
Kiểm tra SHA-256 phải đúng:
  eb077d2417f61d3e6d9264c317cabc4ea35769ed6b0ab533067292a550784c20
(kích thước 1.403.455 byte). Sai hash thì xóa và tải lại, không sửa nội dung file.
Không cần sửa web/chars3d.js — nó tự ưu tiên vendor/, chỉ dùng CDN khi thiếu file.
Kiểm tra: mở game, Network tab phải thấy /vendor/three.core.js trả 200 và không còn request tới cdn.jsdelivr.net.
