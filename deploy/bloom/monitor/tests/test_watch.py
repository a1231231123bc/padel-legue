"""Run: python3 -m unittest discover deploy/bloom/monitor/tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import probe  # noqa: E402
import watch  # noqa: E402


class Step(unittest.TestCase):
    def play(self, errors, state=None, start=0):
        state = {} if state is None else state
        return [watch.step(state, {"api": e}, start + i * 60) for i, e in enumerate(errors)]

    def test_deploy_blip_is_silent(self):
        self.assertTrue(all(r == ([], [], []) for r in self.play(["x", "x", "", "x", "x", "", ""])))

    def test_one_alert_then_one_recovery(self):
        out = self.play(["x"] * 6 + ["", "", ""])
        self.assertEqual([bool(r[0]) for r in out].count(True), 1)
        self.assertTrue(out[2][0])
        self.assertIn("7 мин", out[7][2][0])
        self.assertEqual(out[8], ([], [], []))

    def test_flapping_does_not_repeat_the_alert(self):
        out = self.play(["x", "x", "x", "", "x", "", "x", "x", "x", "x"])
        self.assertEqual(sum(bool(r[0]) for r in out), 1)
        self.assertFalse(any(r[2] for r in out))

    def test_reminder_keeps_the_start_time(self):
        out = self.play(["x"] * 200)
        reminders = [r[1][0] for r in out if r[1]]
        self.assertEqual(len(reminders), 1)
        self.assertIn("3 ч 2 мин", reminders[0])


class GuardWatcher(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.real = probe.telegram
        probe.telegram = lambda *a, **kw: self.sent.append(kw["text"])

    def tearDown(self):
        probe.telegram = self.real

    def test_silence_then_return(self):
        state = {"watcher_seen": 1}
        ok = {"containers": ""}
        probe.guard_watcher([], state, {"containers": "backend: exited"}, "t", "1")
        self.assertEqual(self.sent, [])
        probe.guard_watcher([], state, ok, "t", "1")
        probe.guard_watcher([], state, ok, "t", "1")
        self.assertEqual(len(self.sent), 1)
        probe.guard_watcher([(200, probe.WATCHER_ID, "")], state, ok, "t", "1")
        self.assertEqual(len(self.sent), 2)


if __name__ == "__main__":
    unittest.main()
