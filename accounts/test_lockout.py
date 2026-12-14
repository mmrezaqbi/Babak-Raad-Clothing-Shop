import unittest
from datetime import datetime, timedelta

from . import lockout

NOW = datetime(2026, 1, 1, 12, 0)


class LockoutArithmeticTests(unittest.TestCase):
    def test_delay_grows_and_is_capped(self):
        minutes = [lockout.delay_after(n) / timedelta(minutes=1) for n in (0, 4, 5, 6, 7, 11, 500)]
        self.assertEqual(minutes, [0, 0, 1, 2, 4, 60, 60])

    def test_pair_wait_runs_out(self):
        last = NOW - timedelta(seconds=30)
        self.assertEqual(lockout.pair_wait(5, last, NOW), timedelta(seconds=30))
        self.assertEqual(lockout.pair_wait(5, last, NOW + timedelta(minutes=1)), timedelta(0))
        self.assertEqual(lockout.pair_wait(0, None, NOW), timedelta(0))

    def test_window_cap(self):
        times = [NOW - timedelta(minutes=i) for i in range(5)]
        self.assertEqual(lockout.window_wait(times, 6, timedelta(minutes=15), NOW), timedelta(0))
        self.assertEqual(lockout.window_wait(times, 5, timedelta(minutes=15), NOW), timedelta(minutes=11))


if __name__ == "__main__":
    unittest.main()
