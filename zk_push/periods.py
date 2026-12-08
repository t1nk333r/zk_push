# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

"""Pay periods that end on a day of the month (end_day 16: the 17th to the 16th). No Frappe needed.

end_day is 1 to 28, so every month has it.
"""

from datetime import date, timedelta


def period_end(day: date, end_day: int) -> date:
	"""The end of the period `day` is in: the next end_day on or after it."""
	if day.day <= end_day:
		return day.replace(day=end_day)
	year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
	return date(year, month, end_day)


def period_start(end: date) -> date:
	"""The first day of the period ending on `end`: the day after the previous month's end_day."""
	year, month = (end.year - 1, 12) if end.month == 1 else (end.year, end.month - 1)
	return date(year, month, end.day) + timedelta(days=1)


def previous_end(day: date, end_day: int) -> date:
	"""The last period end on or before `day`."""
	end = period_end(day, end_day)
	return end if end == day else period_end(period_start(end) - timedelta(days=1), end_day)


def lock_target(today: date, end_day: int, after_days: int) -> date:
	"""The last period that is closed on `today`: a period locks at midnight `after_days` days after
	its end (end 16, 2 days: locked from the 18th)."""
	return previous_end(today - timedelta(days=after_days), end_day)


def lock_day(end: date, after_days: int) -> date:
	"""The day the period ending on `end` locks (at its start)."""
	return end + timedelta(days=after_days)


def ends_between(after: date, through: date, end_day: int) -> list[date]:
	"""Period ends E with after < E <= through, oldest first."""
	ends = []
	end = period_end(after + timedelta(days=1), end_day)
	while end <= through:
		ends.append(end)
		end = period_end(end + timedelta(days=1), end_day)
	return ends
