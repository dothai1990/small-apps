# -*- coding: utf-8 -*-
"""Scoring / win-condition rules (game.py). Run:  python -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402
import game  # noqa: E402


def mk(n=2, target=12, max_rounds=10):
    players = [{"name": "P%d" % i, "kind": "adult" if i % 2 else "kid", "age": 8} for i in range(n)]
    return game.new_match(players, target=target, max_rounds=max_rounds)


def play(m, tier, correct, double=False):
    """One full turn for whoever is on turn; returns the score delta."""
    game.start_turn(m, tier, double)
    game.attach_question(m, {"stub": True})
    d = game.resolve_turn(m, correct)
    game.next_turn(m)
    return d


def play_round(m, results):
    """results: list of (tier, correct, double) per player in current order."""
    for tier, correct, double in results:
        play(m, tier, correct, double)


class ScoringTests(unittest.TestCase):
    def test_tier_points(self):
        m = mk()
        self.assertEqual(play(m, "easy", True), 1)
        self.assertEqual(play(m, "medium", True), 2)
        self.assertEqual(play(m, "hard", True), 3)

    def test_wrong_without_double_is_zero(self):
        m = mk()
        self.assertEqual(play(m, "hard", False), 0)
        self.assertEqual(m["players"][0]["score"], 0)

    def test_double_right(self):
        m = mk()
        self.assertEqual(play(m, "hard", True, double=True), 6)
        self.assertTrue(m["players"][0]["double_used"])

    def test_double_wrong_loses_base_points_and_goes_negative(self):
        m = mk()
        self.assertEqual(play(m, "medium", False, double=True), -2)
        self.assertEqual(m["players"][0]["score"], -2)          # -base, not -2x base
        # negative score keeps counting normally afterwards
        play(m, "easy", True)                                    # player 1
        play(m, "easy", True)                                    # player 0 again
        self.assertEqual(m["players"][0]["score"], -1)

    def test_double_only_once_per_match(self):
        m = mk()
        play(m, "easy", True, double=True)
        play(m, "easy", True)
        with self.assertRaises(game.RuleError):
            game.start_turn(m, "easy", True)

    def test_cancel_before_question_refunds_double(self):
        m = mk()
        game.start_turn(m, "hard", True)
        game.cancel_turn(m)
        self.assertFalse(m["players"][0]["double_used"])
        self.assertEqual(m["phase"], "choose")
        # cannot cancel once the question is shown
        game.start_turn(m, "hard", True)
        game.attach_question(m, {"stub": True})
        with self.assertRaises(game.RuleError):
            game.cancel_turn(m)

    def test_bad_tier_and_wrong_phase(self):
        m = mk()
        with self.assertRaises(game.RuleError):
            game.start_turn(m, "insane", False)
        with self.assertRaises(game.RuleError):
            game.resolve_turn(m, True)          # no question yet
        with self.assertRaises(game.RuleError):
            game.next_turn(m)

    def test_verdict_must_be_bool(self):
        m = mk()
        game.start_turn(m, "easy", False)
        game.attach_question(m, {"stub": True})
        with self.assertRaises(game.RuleError):
            game.resolve_turn(m, "correct")     # AI strings never reach the rules directly


class WinConditionTests(unittest.TestCase):
    def test_target_reached_mid_round_finishes_the_round(self):
        m = mk(n=3, target=5)
        play_round(m, [("hard", True, False)] * 3)               # 3, 3, 3
        # round 2: player 0 reaches 6 (>= target) first ...
        play(m, "hard", True)
        self.assertEqual(m["phase"], "choose")                   # ... but the round continues
        self.assertEqual(game.current_player(m)["id"], 1)
        play(m, "easy", True)                                    # P1 = 4
        play(m, "hard", True, double=True)                       # P2 = 9 overtakes in the same round
        self.assertEqual(m["phase"], "finished")
        self.assertEqual(m["winners"], [2])
        self.assertEqual(m["round"], 2)
        # everyone had the same number of turns
        self.assertEqual({p["turns"] for p in m["players"]}, {2})

    def test_highest_score_wins_even_if_reacher_is_not_first(self):
        m = mk(n=2, target=3)
        play(m, "hard", True)                                    # P0 = 3 reaches target
        play(m, "hard", True, double=True)                       # P1 = 6
        self.assertEqual(m["winners"], [1])

    def test_round_cap(self):
        m = mk(n=2, target=100, max_rounds=10)
        for r in range(10):
            self.assertEqual(m["round"], r + 1)
            play_round(m, [("easy", True, False), ("easy", r < 9, False)])   # P1 misses the last one
        self.assertEqual(m["phase"], "finished")
        self.assertEqual(m["round"], 10)
        self.assertEqual(m["winners"], [0])
        self.assertEqual(m["players"][0]["score"], 10)
        self.assertEqual(m["players"][1]["score"], 9)

    def test_tie_goes_to_sudden_death_between_leaders_only(self):
        m = mk(n=3, target=3)
        play_round(m, [("hard", True, False), ("hard", True, False), ("easy", True, False)])  # 3, 3, 1
        self.assertEqual(m["phase"], "choose")
        self.assertEqual(m["sudden_death"], 1)
        self.assertEqual(m["order"], [0, 1])                     # player 2 sits out
        self.assertEqual(m["notice"], "sudden_death_start")
        play(m, "easy", True)                                    # P0 = 4
        play(m, "easy", False)                                   # P1 = 3
        self.assertEqual(m["phase"], "finished")
        self.assertEqual(m["winners"], [0])

    def test_sudden_death_repeats_while_still_tied(self):
        m = mk(n=2, target=1)
        play_round(m, [("easy", True, False), ("easy", True, False)])   # 1 - 1 -> SD 1
        play_round(m, [("easy", False, False), ("easy", False, False)])  # still tied -> SD 2
        self.assertEqual(m["sudden_death"], 2)
        self.assertEqual(m["phase"], "choose")
        play_round(m, [("medium", True, False), ("easy", True, False)])  # 3 vs 2
        self.assertEqual(m["winners"], [0])

    def test_tie_at_round_cap_also_goes_to_sudden_death(self):
        m = mk(n=2, target=100, max_rounds=2)
        play_round(m, [("easy", True, False), ("easy", True, False)])
        play_round(m, [("easy", True, False), ("easy", True, False)])
        self.assertEqual(m["sudden_death"], 1)
        self.assertEqual(m["phase"], "choose")

    def test_sudden_death_safety_valve_shares_the_win(self):
        m = mk(n=2, target=1)
        play_round(m, [("easy", True, False), ("easy", True, False)])
        for _ in range(config.SUDDEN_DEATH_MAX):
            play_round(m, [("easy", False, False), ("easy", False, False)])
        self.assertEqual(m["phase"], "finished")
        self.assertEqual(sorted(m["winners"]), [0, 1])

    def test_negative_scores_can_still_win_under_cap(self):
        m = mk(n=2, target=100, max_rounds=1)
        play_round(m, [("medium", False, True), ("hard", False, True)])   # -4 vs -6
        self.assertEqual(m["winners"], [0])

    def test_double_can_be_used_in_sudden_death(self):
        m = mk(n=2, target=1)
        play_round(m, [("easy", True, False), ("easy", True, False)])
        play(m, "hard", True, double=True)
        self.assertEqual(m["players"][0]["score"], 7)


class SetupTests(unittest.TestCase):
    def test_player_count_and_levels(self):
        with self.assertRaises(game.RuleError):
            game.new_match([{"name": "A", "kind": "adult"}])
        with self.assertRaises(game.RuleError):
            game.new_match([{"name": str(i), "kind": "adult"} for i in range(5)])
        with self.assertRaises(game.RuleError):
            game.new_match([{"name": "A", "kind": "kid", "age": 5}, {"name": "B", "kind": "adult"}])
        m = game.new_match([{"name": "A", "kind": "kid", "age": 15}, {"name": "B", "kind": "adult"}])
        self.assertEqual([p["label"] for p in m["players"]], ["Tuổi 15", "Người lớn"])
        self.assertEqual([p["level"] for p in m["players"]], ["k15", "adult"])

    def test_defaults_come_from_config(self):
        m = game.new_match([{"name": "A", "kind": "adult"}, {"name": "B", "kind": "adult"}])
        self.assertEqual(m["target"], config.TARGET_SCORE)
        self.assertEqual(m["max_rounds"], config.MAX_ROUNDS)


if __name__ == "__main__":
    unittest.main()
