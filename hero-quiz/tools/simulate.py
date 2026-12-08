# -*- coding: utf-8 -*-
"""Monte-Carlo pace check for TARGET_SCORE / MAX_ROUNDS, using the real rules in game.py.

    python tools/simulate.py                 # table for several targets
    python tools/simulate.py --target 15 --rounds 10

Assumptions (questions are calibrated per level, so every player faces the same odds):
accuracy per tier and a tier-choice mix per "player style". Change them below to taste.
"""
import argparse
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import game  # noqa: E402

# P(correct) by tier: questions are written so "Dễ" is known by most, "Khó" by a few, of that level.
ACCURACY = {"easy": 0.85, "medium": 0.65, "hard": 0.45}
STYLES = {  # probability of picking each tier
    "careful": {"easy": 0.5, "medium": 0.4, "hard": 0.1},
    "balanced": {"easy": 0.25, "medium": 0.45, "hard": 0.3},
    "bold": {"easy": 0.1, "medium": 0.3, "hard": 0.6},
}


def play_one(rng, n_players, target, max_rounds):
    players = [{"name": "P%d" % i, "kind": "adult"} for i in range(n_players)]
    m = game.new_match(players, target=target, max_rounds=max_rounds)
    styles = [rng.choice(list(STYLES)) for _ in range(n_players)]
    double_round = [rng.randint(3, 8) for _ in range(n_players)]
    while m["phase"] != "finished":
        p = game.current_player(m)
        mix = STYLES[styles[p["id"]]]
        tier = rng.choices(list(mix), weights=list(mix.values()))[0]
        use_double = (not p["double_used"]) and (m["round"] >= double_round[p["id"]] or m["sudden_death"])
        game.start_turn(m, tier, use_double)
        game.attach_question(m, {"stub": True})
        game.resolve_turn(m, rng.random() < ACCURACY[tier])
        game.next_turn(m)
    normal_rounds = min(m["round"] - m["sudden_death"], max_rounds)
    return normal_rounds, m["sudden_death"], max(p["score"] for p in m["players"]) >= target


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, nargs="*", default=[10, 12, 15, 18, 20])
    ap.add_argument("--rounds", type=int, default=10)
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--acc", type=float, nargs=3, metavar=("EASY", "MEDIUM", "HARD"),
                    help="override P(correct) per tier, e.g. --acc 0.9 0.75 0.55")
    a = ap.parse_args()
    if a.acc:
        ACCURACY.update(zip(("easy", "medium", "hard"), a.acc))
    rng = random.Random(a.seed)
    print("per-turn EV by style:", {s: round(sum(w * game.config.TIER_POINTS[t] * ACCURACY[t]
                                                for t, w in mix.items()), 2) for s, mix in STYLES.items()})
    print("%-7s %-8s %-7s %-7s %-9s %-9s %-9s %-8s" % ("target", "players", "mean", "median",
                                                      "<5 rnds", "5-10", "hit cap", "tie-brk"))
    for target in a.target:
        for n_players in (2, 3, 4):
            rounds, sds, reached = [], 0, 0
            for _ in range(a.n):
                r, sd, hit = play_one(rng, n_players, target, a.rounds)
                rounds.append(r)
                sds += 1 if sd else 0
                reached += 1 if hit else 0
            under5 = sum(1 for r in rounds if r < 5) / a.n
            in_range = sum(1 for r in rounds if 5 <= r <= 10) / a.n
            capped = 1 - reached / a.n
            print("%-7d %-8d %-7.2f %-7d %-9.1f%% %-8.1f%% %-8.1f%% %-7.1f%%" % (
                target, n_players, statistics.mean(rounds), statistics.median(rounds),
                100 * under5, 100 * in_range, 100 * capped, 100 * sds / a.n))


if __name__ == "__main__":
    main()
