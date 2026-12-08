# -*- coding: utf-8 -*-
"""SessionPool mechanics (long-lived CLI processes) with a fake Session: no real CLI calls."""
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ai  # noqa: E402

CREATED = []


class FakeSession:
    def __init__(self, model, system_prompt):
        self.model, self.created, self.ready_at, self.calls, self.dead = model, time.time(), 0, 0, False
        CREATED.append(self)

    def alive(self):
        return not self.dead

    def ready(self):
        return True

    def ask(self, prompt, timeout):
        time.sleep(0.05)
        self.calls += 1
        return "echo:" + prompt, 0.05

    def kill(self):
        self.dead = True


class SessionPoolTests(unittest.TestCase):
    def setUp(self):
        CREATED.clear()
        self.orig = ai.Session
        ai.Session = FakeSession

    def tearDown(self):
        ai.Session = self.orig

    def wait_idle(self, pool, n):
        t0 = time.time()
        while pool.status()["idle"] < n and time.time() - t0 < 3:
            time.sleep(0.01)

    def test_warm_and_recycle_after_max_calls(self):
        pool = ai.SessionPool("t", "m", "sys", size=1, max_calls=2, warm=1)
        pool.ensure_warm()
        self.wait_idle(pool, 1)
        self.assertEqual(len(CREATED), 1)                     # pre-started before any call
        self.assertEqual(pool.run("a", 5)[0], "echo:a")
        self.assertEqual(pool.run("b", 5)[0], "echo:b")      # same process, 2nd call
        self.assertEqual(CREATED[0].calls, 2)
        self.wait_idle(pool, 1)
        self.assertTrue(CREATED[0].dead)                      # recycled after max_calls ...
        self.assertEqual(len(CREATED), 2)                     # ... with a warm replacement
        pool.run("c", 5)
        self.assertEqual(CREATED[1].calls, 1)
        pool.close()

    def test_one_call_per_process_gives_fresh_context_each_time(self):
        pool = ai.SessionPool("judge", "m", "sys", size=1, max_calls=1, warm=1)
        pool.ensure_warm()
        for i in range(3):
            self.wait_idle(pool, 1)
            pool.run(str(i), 5)
        self.assertEqual([s.calls for s in CREATED[:3]], [1, 1, 1])
        pool.close()

    def test_urgent_caller_goes_before_background(self):
        pool = ai.SessionPool("gen", "m", "sys", size=1, max_calls=10, warm=1)
        pool.ensure_warm()
        self.wait_idle(pool, 1)
        held = pool.acquire(5)
        order = []

        def worker(name, urgent):
            s = pool.acquire(5, urgent)
            order.append(name)
            time.sleep(0.05)
            pool.release(s, True)

        bg = threading.Thread(target=worker, args=("background", False))
        bg.start()
        time.sleep(0.1)                                       # background is queued first ...
        ur = threading.Thread(target=worker, args=("urgent", True))
        ur.start()
        time.sleep(0.1)
        pool.release(held, True)
        bg.join(5)
        ur.join(5)
        self.assertEqual(order, ["urgent", "background"])    # ... but the waiting player wins
        pool.close()

    def test_failed_call_retires_the_process(self):
        pool = ai.SessionPool("t", "m", "sys", size=1, max_calls=10, warm=1)
        pool.ensure_warm()
        self.wait_idle(pool, 1)

        def boom(prompt, timeout):
            raise ai.AIError("x")
        CREATED[0].ask = boom
        with self.assertRaises(ai.AIError):
            pool.run("a", 5)
        self.assertTrue(CREATED[0].dead)
        self.wait_idle(pool, 1)
        self.assertEqual(pool.run("b", 5)[0], "echo:b")
        pool.close()


if __name__ == "__main__":
    unittest.main()
