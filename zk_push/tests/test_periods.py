# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

"""Pay period dates (no Frappe needed):  python -m unittest zk_push.tests.test_periods"""

import unittest
from datetime import date

from zk_push.periods import ends_between, lock_day, lock_target, period_end, period_start, previous_end


class TestPeriods(unittest.TestCase):
	def test_period_bounds(self):
		self.assertEqual(period_end(date(2026, 11, 16), 16), date(2026, 11, 16))
		self.assertEqual(period_end(date(2026, 11, 17), 16), date(2026, 12, 16))
		self.assertEqual(period_end(date(2026, 12, 20), 16), date(2027, 1, 16))  # across the year
		self.assertEqual(period_start(date(2026, 12, 16)), date(2026, 11, 17))
		self.assertEqual(period_start(date(2027, 1, 16)), date(2026, 12, 17))
		self.assertEqual(period_start(date(2026, 3, 28)), date(2026, 3, 1))  # end_day 28, after February

	def test_previous_end(self):
		self.assertEqual(previous_end(date(2026, 12, 16), 16), date(2026, 12, 16))
		self.assertEqual(previous_end(date(2026, 12, 15), 16), date(2026, 11, 16))
		self.assertEqual(previous_end(date(2026, 1, 3), 16), date(2025, 12, 16))

	def test_locks_at_midnight_after_the_grace_days(self):
		# HR: the 17th-16th period locks 2 days after the 16th, from the start of the 18th.
		self.assertEqual(lock_target(date(2026, 12, 17), 16, 2), date(2026, 11, 16))
		self.assertEqual(lock_target(date(2026, 12, 18), 16, 2), date(2026, 12, 16))
		self.assertEqual(lock_day(date(2026, 12, 16), 2), date(2026, 12, 18))
		self.assertEqual(lock_target(date(2026, 12, 16), 16, 0), date(2026, 12, 16))

	def test_ends_between(self):
		self.assertEqual(ends_between(date(2026, 10, 16), date(2026, 12, 16), 16), [date(2026, 11, 16), date(2026, 12, 16)])
		self.assertEqual(ends_between(date(2026, 12, 16), date(2026, 12, 16), 16), [])
		self.assertEqual(ends_between(date(2026, 11, 20), date(2026, 12, 16), 16), [date(2026, 12, 16)])


if __name__ == "__main__":
	unittest.main()
