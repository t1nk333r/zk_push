# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

import frappe

from zk_push.attendance import FIELD, request_days, setup_fields


def execute():
	"""Flag the One Punch days already marked, except the days an approved Attendance Request covers
	(the same days the submit hook clears: not the holidays or leave days HRMS skipped)."""
	setup_fields()
	frappe.db.sql(
		f"""update `tabAttendance` set `{FIELD}` = 1
		where docstatus = 1 and status != 'On Leave'
		and (attendance_request is null or attendance_request = '')
		and (amended_from is null or amended_from = '')
		and ((in_time is null) != (out_time is null))"""
	)
	for name in frappe.get_all("Attendance Request", filters={"docstatus": 1}, pluck="name"):
		request = frappe.get_doc("Attendance Request", name)
		days = request_days(request)
		if days:
			frappe.db.sql(
				f"""update `tabAttendance` set `{FIELD}` = 0
				where employee = %s and attendance_date in %s and docstatus = 1""",
				(request.employee, tuple(days)),
			)
