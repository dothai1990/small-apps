# AI-BACKEND.md — swapping the model behind Đại Chiến Đố Vui

Audience: an AI agent (Claude, Codex, or other) asked to maintain this game or to replace the
engine that writes questions / fact-checks them / judges typed answers. Read `AGENTS.md` §7
(contracts) and §8 (latency) first; this file covers only *how the model is called* and how to
swap that part without breaking the game.

## 1. Where the seam is

Everything above the AI layer is provider-agnostic. `server.py` and `supply.py` use only:

```
ai.plan_slots  ai.generate  ai.verify  ai.judge          (the three jobs + slot planning)
ai.prewarm  ai.kill_all  ai.pools_status  ai.metrics_summary  ai.AIError
```

Inside `ai.py`, every model call funnels through ONE choke point:

```
generate()/verify()/judge()
  └─ run_cli(prompt, role, timeout, urgent)     # ai.py — role ∈ {"gen","verify","judge"}
       └─ pool(role).run(...)                   # SessionPool: warm processes, recycling, urgent priority
            └─ Session.ask(prompt, timeout)     # ← PROVIDER-SPECIFIC below here
                 └─ _spawn(model, system_prompt)# builds the actual `claude` command line
```

Provider-specific code is confined to: `_claude_bin()`, `_spawn()`, `Session._reader()/ask()`
(the stream-json stdin/stdout mechanics) and the `FAST_ENV` env dict. **Prompts
(`build_*_prompt`), validators (`validate_*`), pools, retries, dedup, calibration and the
server never change when the backend changes.**

The transport contract a backend must satisfy:

> Given one prompt string, return the model's raw completion text (blocking, within
> `timeout` seconds) or raise `AIError`. The text must contain one JSON object;
> `extract_json()` tolerates fences/chatter around it. No tool use, no conversation
> memory the game didn't send, no thinking output required (and none wanted).

## 2. Invariants — keep these no matter the backend

| Invariant | Why |
|---|---|
| Judge gets a **fresh context per verdict** (`JUDGE_CALLS_PER_PROCESS=1`) | one player's text must never influence another verdict |
| Player answer stays inside the `<<<TRA_LOI>>>…<<<HET>>>` block, sanitized (`sanitize_answer`) | prompt-injection hardening (tested in `tests/test_ai_contracts.py`) |
| Validators stay **fail-closed** (bad output → drop/AIError, never "assume correct") | AI never touches scores; server owns rules |
| CLI runs in an **empty dir outside `PycharmProjects`** (`config.AI_WORKDIR`) | any agent CLI auto-loads context files from cwd: Claude reads `CLAUDE.md`, **Codex reads `AGENTS.md`** — measured leak of the NCB workspace file when run from inside the project |
| No tools, no hooks/plugins, no MCP, reasoning/thinking off or minimal | latency (§8 of AGENTS.md) and isolation |
| All player-visible strings stay Vietnamese | product requirement |
| Processes tracked in the kill-on-close Job Object (`_attach_to_job`) and `kill_all()` on shutdown | no orphan CLI processes eating RAM/quota |

## 3. Swap level A — same Claude CLI, different binary/models (env only, no code)

```
HQ_CLAUDE_BIN=<path>  HQ_GEN_MODEL=sonnet  HQ_VERIFY_MODEL=sonnet  HQ_JUDGE_MODEL=haiku
```

Model names are whatever that CLI's `--model` accepts. Nothing else to do.

## 4. Swap level B — a different provider CLI (e.g. Codex)

Two options, in order of preference:

**B1 — keep `SessionPool`, replace the transport.** Write a sibling of `_spawn` + `Session`
for the new CLI and select per role. Suggested config extension (add to `config.py`):
`HQ_GEN_BACKEND` / `HQ_VERIFY_BACKEND` / `HQ_JUDGE_BACKEND` = `claude` (default) | `codex`.
Pools are already per-role, so **mixed backends are supported by design** — e.g. questions
from Codex while the judge stays on Claude haiku.

**B2 — one-shot subprocess per call** (simplest; pay the start-up cost every call). Replace
`Session.ask`'s body for that backend with a `subprocess.run` and skip pooling (`size` stays,
`calls_per_process=1`). Only acceptable if the measured call time still fits §8's budget —
see the Codex numbers below.

### Codex CLI mapping (verify against `codex --help` of the installed version)

| Need | Claude CLI (current) | Codex CLI equivalent |
|---|---|---|
| headless one-shot | `claude -p "<prompt>"` | `codex exec "<prompt>"` |
| model | `--model sonnet` | `-m <model>` |
| working dir | `cwd=AI_WORKDIR` | same, plus `-C <AI_WORKDIR>` and keep the dir EMPTY (Codex auto-reads `AGENTS.md` from cwd upward — this very file must never be in its cwd) |
| no tools / no writes | `--tools ""` | `--sandbox read-only` |
| thinking off | env `MAX_THINKING_TOKENS=0` | `-c model_reasoning_effort="low"` (or `minimal` if supported) |
| skip repo checks | n/a | `--skip-git-repo-check` |
| plain final output | `--output-format stream-json` (parsed) | `--output-last-message <file>` or `codex exec --json` |
| long-lived session | `--input-format stream-json`, stdin open | `codex proto` (experimental JSONL stdin/stdout) — evaluate before relying on it |
| no hooks/plugins | `--settings {"disableAllHooks":true}` | check for an equivalent; empty cwd covers most of it |

**Measured on this machine** (AI News Radio project, 2026-08): one-shot Codex calls ran
**~20 s each**. That breaks the ≤10 s target of AGENTS.md §8 if used naively:

- a ~20 s **judge** is felt on every typed answer → keep the judge on Claude haiku (B1 mixed
  backend), or prove `codex proto` warm calls are fast before switching it;
- ~20 s **generation** is tolerable only in the background → raise `HQ_POOL_TARGET` (e.g. 3–4)
  and start the setup-screen warm-up earlier so players draw from the pool, never live.

## 5. Acceptance checklist after ANY backend change

1. `python -m unittest discover -s tests` — all green (no CLI needed; transports are mocked).
2. `python tools/live_check.py` — real calls: sample questions for Tuổi 7 + Người lớn look sane;
   the CO2 judge set scores 8/8 (5 accepted variants ĐÚNG, "oxy" + 2 injection answers SAI).
3. `python tools/latency_check.py` — compare against the table in AGENTS.md §8; every
   in-game call type ≤ 10 s, judge-warm ideally ≤ 3 s.
4. Play one match end-to-end through the HTTP API (see AGENTS.md §6) including one typed
   wrong answer and one give-up.
5. Kill the server (including force-kill): no `claude.exe`/`codex.exe` left (`tasklist`).
6. Note the cost model: Claude CLI spends the user's Claude subscription; Codex spends the
   user's OpenAI/ChatGPT subscription. Say in your report which quota the new setup burns.

## 6. Prompt portability notes

- Prompts live in `build_gen_prompt` / `build_verify_prompt` / `build_judge_prompt` and are
  plain text — no provider-specific syntax. They demand STRICT JSON answers; weaker models
  drift into prose → `extract_json` + validators will reject, the retry loop absorbs
  occasional misses, but a backend that fails >~1 in 4 calls will starve the pools
  (watch `/api/stats` → `latency` and `supply`).
- The generator is deliberately asked for the harder half of each difficulty band
  (`aim=True`) because models write easier than asked; re-tune `content.py` bands/anchors,
  not the prompts, if a new backend skews difficulty (the calibration loop in `supply.py`
  adapts slowly on its own).
- Temperature/sampling knobs are NOT set anywhere — don't add them without measuring
  question-quality drift (`tools/live_check.py` prints samples).
