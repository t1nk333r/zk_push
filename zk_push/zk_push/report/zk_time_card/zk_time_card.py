# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

"""Attendance laid out like the ZKTeco software's Time Card, with overtime.

One row per submitted Attendance the user may read. The figures come from the Attendance's in /
out time and its Shift Type (start, end, grace periods when late entry / early exit marking is on);
see zk_push.time_card for the rules. On top of what HRMS records:
- A day with one punch, which HRMS marks Absent, is shown Present with a notice, the punch placed
  as clock in or clock out by the time of day; an approved one (Attendance Request) is not
  charged the missing punch.
- A Present / Work From Home day without punches (marked by HR or approved by an Attendance
  Request) counts as the whole shift, a Half Day as half.
- Half Day with leave: the leave half is neither Late nor Early; the worked half is half the
  shift, and less than that counts as Early. A Half Day without leave and with punches (HRMS marks
  one below the shift's half-day threshold) keeps its Late / Early, like the device software.
- With Count Days Not Marked, a working day with no Attendance at all (up to yesterday) is a row
  of its own, counted Absent. Holidays come from each employee's Holiday List, so an employee off on
  Friday only and one off on Friday and Saturday each get their own working days.
- With one Employee, a Monthly Salary and at most 31 days, the totals add a pay estimate. Leave
  Without Pay is deducted in full, Partially Paid Leave by the part not paid. A date with several
  shifts (several Attendance) deducts at most one day, shared by shift length.
- A closed attendance period (ZK Push Settings, Attendance Period Lock) shows the Attendance, days
  not marked and shifts saved when it closed, so later edits and shift changes do not change it.
"""

import re

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, getdate, today

from zk_push import attendance_lock
from zk_push.attendance import justification_label, pick_shift, shift_assignments
from zk_push.time_card import (
	Day,
	compute_day,
	estimate_pay,
	hhmm,
	minutes,
	place_single_punch,
	shift_bounds,
)

# Statuses where the employee was there (Absent and On Leave get no figures).
WORKED = ("Present", "Half Day", "Work From Home")
DURATIONS = ("late", "early", "overtime", "work", "attended", "actual_attended")
# The pay estimate is for one month: salary and GOSI are monthly amounts.
PAY_MAX_DAYS = 31
# Without an Employee every row is built in one request (employees x days).
ALL_EMPLOYEES_MAX_DAYS = 62


def execute(filters=None):
	filters = check_filters(filters)
	if not filters.employee and date_diff(filters.to_date, filters.from_date) + 1 > ALL_EMPLOYEES_MAX_DAYS:
		frappe.throw(
			_("Pick at most {0} days, or select an Employee for a longer period").format(ALL_EMPLOYEES_MAX_DAYS)
		)
	# The desk leaves out filters that are 0 or unticked, and always sends the defaults set in the
	# .js, so a number that is not there means 0.
	overtime_after = max(cint(filters.overtime_after), 0)
	missing_punch = max(cint(filters.missing_punch), 0)
	in_minutes = bool(cint(filters.in_minutes))
	# A blank cell for zero, as on the device software's report.
	show = (lambda m: m or None) if in_minutes else hhmm

	rows = attendance_rows(filters)
	shifts = shift_types()
	# Closed periods show what was saved when they closed (attendance_lock), not the current data.
	frozen = attendance_lock.frozen(filters)
	if frozen:
		rows = [r for r in rows if not frozen.covers(r.employee, r.attendance_date)] + frozen.attendance
		rows.sort(key=lambda r: (r.employee, r.attendance_date))
		# The justification as it is now: a request decided after the period closed (HR rejecting it, say)
		# does not save the card again.
		for r in frozen.attendance:
			r.pop("justification", None)
			r.pop("justification_state", None)
		add_justifications(rows)
	unpaid_leave = unpaid_shares()

	data, totals, row_shift = [], Day(), {}
	for r in rows:
		shift = r.frozen_shift if "frozen_shift" in r else shifts.get(r.shift)
		row, day = time_card_row(r, shift, unpaid_leave, overtime_after, missing_punch)
		for field in DURATIONS:
			setattr(totals, field, getattr(totals, field) + getattr(day, field))
			row[field] = show(getattr(day, field))
		row_shift[id(row)] = shift
		data.append(row)
	share_absence_between_shifts(data, lambda row: row_shift.get(id(row)))
	if cint(filters.not_marked):
		missing = not_marked_rows(filters, rows)
		if frozen:
			missing = [r for r in missing if not frozen.covers(r["employee"], r["attendance_date"])] + frozen.not_marked
		for row in missing:
			for field in DURATIONS:
				row[field] = show(0)
			data.append(row)
		data.sort(key=lambda row: (row["employee"], str(row["attendance_date"])))

	cards = summary(data, totals, in_minutes)
	if flt(filters.monthly_salary):
		cards += pay_cards(filters, data, totals)
	return columns(in_minutes), data, None, None, cards


def check_filters(filters):
	"""The filters as the report expects them: the download and REST callers can send anything."""
	filters = frappe._dict(filters or {})
	if not (filters.from_date and filters.to_date):
		frappe.throw(_("From Date and To Date are required"))
	for field in ("employee", "company"):
		if filters.get(field) and not isinstance(filters[field], str):
			frappe.throw(_("Pick one {0}").format(_(field.title())))
	# getdate throws a ValidationError for text that is not a date.
	filters.from_date, filters.to_date = getdate(filters.from_date), getdate(filters.to_date)
	if filters.to_date < filters.from_date:
		frappe.throw(_("To Date cannot be before From Date"))
	return filters


def unpaid_shares():
	"""{leave type: part of the day not paid}: 1 for Leave Without Pay, 1 - the paid fraction for
	Partially Paid Leave. Other leave is paid in full."""
	shares = {}
	for leave in frappe.get_all(
		"Leave Type",
		or_filters={"is_lwp": 1, "is_ppl": 1},
		fields=["name", "is_lwp", "fraction_of_daily_salary_per_leave"],
	):
		paid = 0 if leave.is_lwp else min(max(flt(leave.fraction_of_daily_salary_per_leave), 0), 1)
		if paid < 1:
			shares[leave.name] = 1 - paid
	return shares


def shift_minutes(shift):
	if not shift or shift.start_time is None or shift.end_time is None or shift.start_time == shift.end_time:
		return 0
	on, off = shift_bounds(getdate(), shift.start_time, shift.end_time)
	return minutes(off - on)


def share_absence_between_shifts(rows, shift_of):
	"""HRMS keeps one Attendance per shift, so a date with several shifts has several rows. Their
	absence is shared by shift length (equally when a length is unknown): missing one shift of
	two does not cost a whole day, and missing both costs one. shift_of(row) is the row's shift."""
	by_day = {}
	for row in rows:
		by_day.setdefault((row["employee"], row["attendance_date"]), []).append(row)
	for day_rows in by_day.values():
		if len(day_rows) < 2:
			continue
		lengths = [shift_minutes(shift_of(row)) for row in day_rows]
		if not all(lengths):
			lengths = [1] * len(day_rows)
		for row, length in zip(day_rows, lengths, strict=True):
			row["absent_days"] = round(row["absent_days"] * length / sum(lengths), 3)


SHIFT_FIELDS = (
	"name",
	"start_time",
	"end_time",
	"enable_late_entry_marking",
	"late_entry_grace_period",
	"enable_early_exit_marking",
	"early_exit_grace_period",
)


def shift_types():
	return {s.name: s for s in frappe.get_all("Shift Type", fields=list(SHIFT_FIELDS))}


def attendance_rows(filters, ignore_permissions=False):
	"""Submitted Attendance in the period, only what the user may read (User Permissions on
	Employee / Company apply), so the totals cannot show anyone the table hides."""
	conditions = {"docstatus": 1, "attendance_date": ["between", [filters.from_date, filters.to_date]]}
	if filters.employee:
		conditions["employee"] = filters.employee
	if filters.company:
		conditions["company"] = filters.company
	rows = frappe.get_list(
		"Attendance",
		filters=conditions,
		fields=[
			"name",
			"employee",
			"employee_name",
			"company",
			"attendance_date",
			"status",
			"half_day_status",
			"leave_type",
			"shift",
			"in_time",
			"out_time",
			"attendance_request",
			"zk_one_punch",
		],
		order_by="employee asc, attendance_date asc",
		limit_page_length=0,
		ignore_permissions=ignore_permissions,
	)
	add_justifications(rows)
	fill_missing_shifts(rows, filters.from_date, filters.to_date)
	return rows


def fill_missing_shifts(rows, from_date, to_date):
	"""HR marked the day, or an Attendance Request without a shift made it: the employee's only shift that
	day (attendance.pick_shift) stands in, so the day gets its figures (and is saved with it when the
	period closes)."""
	missing = [r for r in rows if not r.shift]
	if not missing:
		return
	employees = {r.employee for r in missing}
	assignments = shift_assignments(employees, from_date, to_date)
	defaults = dict(
		frappe.get_all("Employee", filters={"name": ("in", list(employees))}, fields=["name", "default_shift"],
			as_list=True)
	)  # fmt: skip
	for r in missing:
		r.shift = pick_shift(assignments.get(r.employee, []), defaults.get(r.employee), r.attendance_date, None)


def add_justifications(rows):
	"""Set row.justification (what the employee wrote, see attendance.justification_label) and
	row.justification_state ("approved", "pending" or "") from the Attendance Request covering the day:
	the one linked to the Attendance, else a submitted one, else one still waiting (a rejected request is
	cancelled, see attendance_lock). Rows that already have them (a saved card) are left as they are.
	All requests are read: the user already sees the day, and the justification explains it."""
	todo = [r for r in rows if "justification" not in r]
	if not todo:
		return
	for r in todo:
		r.justification, r.justification_state = "", ""
	days = [getdate(r.attendance_date) for r in todo]
	requests = frappe.get_all(
		"Attendance Request",
		filters={
			"employee": ["in", list({r.employee for r in todo})],
			"docstatus": ["<", 2],
			"from_date": ["<=", max(days)],
			"to_date": [">=", min(days)],
		},
		fields=["name", "employee", "from_date", "to_date", "docstatus", "reason", "explanation", "zk_justification"],
		order_by="docstatus desc, modified desc",
		limit_page_length=0,
	)
	if not requests:
		return
	by_name = {q.name: q for q in requests}
	for r in todo:
		day = getdate(r.attendance_date)
		request = by_name.get(r.get("attendance_request")) or next(
			(q for q in requests if q.employee == r.employee and getdate(q.from_date) <= day <= getdate(q.to_date)),
			None,
		)
		if request:
			r.justification = justification_label(request.zk_justification, request.explanation, request.reason)
			r.justification_state = "approved" if request.docstatus == 1 else "pending"


def with_justification(notice, r, approved):
	"""The notice with the day's justification: "One punch: no clock out: Forgot to Punch Out (approved)".
	approved: HR approved the day without a request found (an amended Attendance)."""
	text, state = r.get("justification"), r.get("justification_state")
	if state == "approved" or (approved and not state):
		mark = _("approved")
	elif state == "pending":
		mark = _("justification pending")
	elif notice:
		mark = _("not justified")
	else:
		return notice
	if not text:
		return f"{notice} ({mark})".strip()
	return f"{notice}: {text} ({mark})" if notice else f"{text} ({mark})"


def not_marked_rows(filters, rows, ignore_permissions=False):
	"""A row for each working day with no submitted Attendance, from the employee's joining (and their
	default shift's Process Attendance After) to yesterday or their relieving. Holidays are those of
	the employee's Holiday List (or the company's), so weekly offs can differ per employee. HRMS leaves
	such days unmarked when the employee has no shift, or the day was not processed: counted Absent, so
	the pay estimate does not pay for a day nobody checked."""
	from erpnext.setup.doctype.employee.employee import get_holiday_list_for_employee

	last = min(filters.to_date, getdate(add_days(today(), -1)))
	if last < filters.from_date:
		return []
	conditions = {"date_of_joining": ["<=", last], "status": ["!=", "Inactive"]}
	if filters.employee:
		conditions["name"] = filters.employee
	if filters.company:
		conditions["company"] = filters.company
	# get_list: only the employees the user may read, as for the Attendance rows.
	employees = frappe.get_list(
		"Employee",
		filters=conditions,
		fields=["name", "employee_name", "company", "date_of_joining", "relieving_date", "default_shift"],
		limit_page_length=0,
		ignore_permissions=ignore_permissions,
	)
	marked = {(r.employee, getdate(r.attendance_date)) for r in rows}
	starts = dict(
		frappe.get_all("Shift Type", filters={"process_attendance_after": ["is", "set"]},
			fields=["name", "process_attendance_after"], as_list=True)
	)  # fmt: skip
	holidays = {}
	result = []
	for e in employees:
		first = max(filters.from_date, getdate(e.date_of_joining))
		if e.default_shift in starts:
			first = max(first, getdate(starts[e.default_shift]))
		end = min(last, getdate(e.relieving_date)) if e.relieving_date else last
		holiday_list = get_holiday_list_for_employee(e.name, raise_exception=False)
		if holiday_list not in holidays:
			holidays[holiday_list] = set(
				frappe.get_all(
					"Holiday",
					filters={"parent": holiday_list, "holiday_date": ["between", [filters.from_date, last]]},
					pluck="holiday_date",
				)
				if holiday_list
				else ()
			)
		for i in range(date_diff(end, first) + 1):
			day = add_days(first, i)
			if (e.name, day) in marked or day in holidays[holiday_list]:
				continue
			result.append(
				{
					"attendance": None,
					"employee": e.name,
					"employee_name": e.employee_name,
					"company": e.company,
					"attendance_date": day,
					"day": _(day.strftime("%A")),
					"status": "Absent",
					"notice": _("Not marked: no Attendance for this day")
					if holiday_list
					else _("Not marked, and no Holiday List: set one on the Employee or Company"),
					"review": True,
					"shift": e.default_shift,
					"on_duty": "",
					"off_duty": "",
					"clock_in": "",
					"clock_out": "",
					"absent_days": 1,
				}
			)
	return result


def time_card_row(r, shift, unpaid_leave, overtime_after, missing_punch):
	"""The report row for one Attendance, and its figures. row["absent_days"] is what the pay
	estimate deducts for the day (1, 0.5, 0 or a part for Partially Paid Leave). unpaid_leave is
	{leave type: part of the day not paid}, see unpaid_shares."""
	status, notice = r.status, ""
	clock_in, clock_out = r.in_time, r.out_time
	checked = False  # the notice only says why HR approved the day
	# HR approved the day: an Attendance Request linked to it, or One Punch cleared (a request that left the
	# status as it was, an amended Attendance). Not on half-day leave: HRMS creates that Attendance without
	# validate, so its flag was never set. 0, not missing: rows built without the field are not approved.
	approved = bool(r.attendance_request) or (r.get("zk_one_punch") == 0 and not r.leave_type)
	half_leave = status == "Half Day" and r.leave_type
	unpaid = unpaid_leave.get(r.leave_type, 0) if r.leave_type else 0

	on_duty = off_duty = None
	# A shift that starts when it ends would be read as 24 hours. Midnight comes back as
	# timedelta(0), which is falsy, so test for None.
	bad_shift = shift and (
		shift.start_time is None or shift.end_time is None or shift.start_time == shift.end_time
	)
	if shift and not bad_shift:
		on_duty, off_duty = shift_bounds(r.attendance_date, shift.start_time, shift.end_time)

	if bool(clock_in) != bool(clock_out) and status in (*WORKED, "Absent"):
		# One punch: HRMS keeps it as the clock in and marks the day Absent (no working hours). The
		# device software counts the day, with the missing punch as Late / Early: show it Present
		# and flag it for review.
		if on_duty:
			clock_in, clock_out = place_single_punch(clock_in or clock_out, on_duty, off_duty)
		if status == "Absent":
			status = "Present"
		notice = _("One punch: no clock out") if clock_in else _("One punch: no clock in")
		notice = with_justification(notice, r, approved)
		checked = approved or r.get("justification_state") == "approved"
	elif clock_in and clock_out and clock_out <= clock_in:
		notice = _("Clock out before clock in")
	elif clock_in and clock_out and status == "Absent":
		notice = _("Short hours: check the punches")

	# Shown in orange for HR to check; a day corrected by an approved request only says why.
	if not notice and r.get("justification"):
		# Another day an Attendance Request covers: Absent and waiting, or approved and corrected by it.
		notice = with_justification("", r, approved)
		checked = r.get("justification_state") == "approved"
	review = bool(notice) and not checked

	absent_days = {"Absent": 1, "On Leave": unpaid}.get(status, 0)
	if status == "Half Day":
		absent_days = half_day_absence(r, half_leave, unpaid, punched=bool(clock_in or clock_out))
	day = Day()
	if status in WORKED and not on_duty:
		if clock_in and clock_out:
			day.attended = minutes(clock_out - clock_in)
		notice = notice or (
			_("Shift has no length: fix its start and end") if bad_shift
			else _("No shift: assign one to work out the figures")
		)  # fmt: skip
	elif status in WORKED and not clock_in and not clock_out:
		# No punches: marked by HR or approved by an Attendance Request. The shift counts as worked;
		# for a Half Day half of it, the other half being leave (paid or not) or missed.
		full = minutes(off_duty - on_duty)
		if status != "Half Day":
			day.work = full
		elif not (half_leave and r.half_day_status == "Absent"):
			day.work = full // 2
		day.actual_attended = day.work
	elif status in WORKED:
		day = compute_day(
			on_duty,
			off_duty,
			clock_in,
			clock_out,
			late_grace=cint(shift.late_entry_grace_period) if shift.enable_late_entry_marking else 0,
			early_grace=cint(shift.early_exit_grace_period) if shift.enable_early_exit_marking else 0,
			overtime_after=overtime_after,
			missing_punch=0 if approved else missing_punch,
		)
		if half_leave:
			# HRMS does not record which half was leave: neither arriving after it nor leaving for it
			# is Late / Early. The worked half is half the shift; less than that counts as Early.
			# An unapproved missing punch still costs missing_punch, as on a Present day.
			full = minutes(off_duty - on_duty)
			half = full // 2
			one_punch = bool(clock_in) != bool(clock_out) and not approved
			# compute_day already took the missing punch off Work; put it back before the cap.
			attended = day.work + (min(missing_punch, full) if one_punch else 0)
			day.late = 0
			day.work = max(0, min(attended, half) - (min(missing_punch, half) if one_punch else 0))
			day.early = half - day.work
			day.actual_attended = day.work + day.overtime

	row = {
		"attendance": r.name,
		"employee": r.employee,
		"employee_name": r.employee_name,
		"company": r.company,
		"attendance_date": r.attendance_date,
		"day": _(getdate(r.attendance_date).strftime("%A")),
		"status": status,
		"notice": notice,
		"review": review,
		"shift": r.shift,
		"on_duty": on_duty.strftime("%H:%M") if on_duty else "",
		"off_duty": off_duty.strftime("%H:%M") if off_duty else "",
		"clock_in": clock_in.strftime("%H:%M") if clock_in else "",
		"clock_out": clock_out.strftime("%H:%M") if clock_out else "",
		"absent_days": absent_days,
	}
	return row, day


def half_day_absence(r, half_leave, unpaid, punched):
	"""What a Half Day deducts, whether or not it has a shift. unpaid is the part of a leave day
	not paid (1 for Leave Without Pay, 0 for paid leave)."""
	if punched:
		# Worked one half; the other was leave. Without leave the punches' Late / Early stand for
		# the missing time.
		return 0.5 * unpaid if half_leave else 0
	if half_leave and r.half_day_status == "Absent":
		# Leave for one half, nothing recorded for the other.
		return 0.5 + 0.5 * unpaid
	# No punches: one half counted as worked; the other is the leave, or missed without leave.
	return 0.5 * unpaid if half_leave else 0.5


# Earnings counted as basic salary (OT, GOSI) and as housing (GOSI) when the pay estimate fills in
# from the Salary Structure: matched on the salary component's name, in English or Arabic.
BASIC_COMPONENT_RE = re.compile(r"basic|أساس", re.IGNORECASE)
HOUSING_COMPONENT_RE = re.compile(r"hous|سكن", re.IGNORECASE)


@frappe.whitelist()
def salary_from_structure(employee: str, on_date: str) -> dict:
	"""The pay estimate's salary fields from the employee's Salary Structure Assignment in force on
	`on_date`: the month's earnings as HRMS computes them (formulas included), the basic, and basic +
	housing as the GOSI wage. Empty when there is none, it is not monthly, or the user may not read it."""
	assignment = frappe.db.get_value(
		"Salary Structure Assignment",
		{"employee": employee, "docstatus": 1, "from_date": ("<=", getdate(on_date))},
		["name", "salary_structure"],
		order_by="from_date desc",
		as_dict=True,
	)
	if not assignment or not frappe.has_permission("Salary Structure Assignment", "read", assignment.name):
		return {}
	if frappe.db.get_value("Salary Structure", assignment.salary_structure, "payroll_frequency") != "Monthly":
		return {}
	from hrms.payroll.doctype.salary_structure.salary_structure import make_salary_slip

	try:
		slip = make_salary_slip(assignment.salary_structure, employee=employee, posting_date=getdate(on_date),
			for_preview=1, ignore_permissions=True)  # fmt: skip
	except frappe.ValidationError:
		# A structure HRMS cannot compute (a formula error, no holiday list...): the user types the salary.
		return {}
	finally:
		# The preview's notes ("Added tax components ...") are about payroll, not this report.
		frappe.clear_messages()
	# default_amount: the full month, before HRMS scales it down for days not worked.
	earnings = [(e.salary_component, flt(e.default_amount or e.amount)) for e in slip.earnings]
	basic = sum(amount for component, amount in earnings if BASIC_COMPONENT_RE.search(component))
	housing = sum(amount for component, amount in earnings if HOUSING_COMPONENT_RE.search(component))
	return {
		"assignment": assignment.name,
		"monthly_salary": sum(amount for _component, amount in earnings),
		"basic_salary": basic or None,
		"gosi_wage": basic + housing if basic else None,
	}


def pay_cards(filters, rows, totals):
	def message(text):
		return [{"label": _("Pay Estimate"), "value": text, "datatype": "Data"}]

	if not filters.employee:
		return message(_("Select one Employee"))
	if date_diff(filters.to_date, filters.from_date) + 1 > PAY_MAX_DAYS:
		return message(_("Pick at most {0} days (one pay month)").format(PAY_MAX_DAYS))
	if not rows:
		return []

	hours_per_day = flt(filters.hours_per_day) or 8
	amounts = (filters.monthly_salary, filters.gosi_wage, filters.gosi_percent, filters.basic_salary)
	if hours_per_day < 0 or any(flt(v) < 0 for v in amounts):
		return message(_("Salary, GOSI and hours cannot be negative"))
	pay = estimate_pay(
		flt(filters.monthly_salary),
		absent_days=sum(r["absent_days"] for r in rows),
		late_early_minutes=(totals.late + totals.early) if cint(filters.deduct_late_early) else 0,
		overtime_minutes=totals.overtime,
		gosi_percent=flt(filters.gosi_percent),
		gosi_wage=flt(filters.gosi_wage) or None,
		hours_per_day=hours_per_day,
		pay_overtime=bool(cint(filters.pay_overtime)),
		basic_salary=flt(filters.basic_salary) or None,
	)
	currency = frappe.get_cached_value("Company", rows[0]["company"], "default_currency")

	def money(label, value, indicator=None):
		card = {"label": label, "value": value or 0.0, "datatype": "Currency", "currency": currency}
		return {**card, "indicator": indicator} if indicator else card

	cards = [
		money(_("GOSI"), -pay.gosi, "Red"),
		money(_("Absence Deduction"), -pay.absence, "Red"),
		money(_("Late / Early Deduction"), -pay.late_early, "Red"),
	]
	if pay.overtime:
		cards.append(money(_("OT Pay"), pay.overtime, "Blue"))
	return [*cards, money(_("Estimated Net Pay"), pay.net, "Green" if pay.net >= 0 else "Red")]


def columns(in_minutes=False):
	def duration(fieldname, label):
		if in_minutes and fieldname in DURATIONS:
			return {"fieldname": fieldname, "label": _("{0} (min)").format(label), "fieldtype": "Int", "width": 95}
		return {"fieldname": fieldname, "label": label, "fieldtype": "Data", "width": 80}

	return [
		{"fieldname": "employee", "label": _("Employee"), "fieldtype": "Link", "options": "Employee", "width": 130},
		{"fieldname": "employee_name", "label": _("Name"), "fieldtype": "Data", "width": 150},
		{"fieldname": "attendance_date", "label": _("Date"), "fieldtype": "Date", "width": 100},
		{"fieldname": "day", "label": _("Day"), "fieldtype": "Data", "width": 95},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 90},
		{"fieldname": "notice", "label": _("Notice"), "fieldtype": "Data", "width": 190},
		{"fieldname": "shift", "label": _("Shift"), "fieldtype": "Link", "options": "Shift Type", "width": 120},
		duration("on_duty", _("On Duty")),
		duration("off_duty", _("Off Duty")),
		duration("clock_in", _("Clock In")),
		duration("clock_out", _("Clock Out")),
		duration("late", _("Late")),
		duration("early", _("Early")),
		duration("overtime", _("OT Time")),
		duration("work", _("Work Time")),
		duration("attended", _("ATT Time")),
		duration("actual_attended", _("Actual ATT")),
		{"fieldname": "attendance", "label": _("Attendance"), "fieldtype": "Link", "options": "Attendance", "width": 150},
	]


def summary(rows, totals, in_minutes=False):
	def total(label, value, indicator=None):
		if in_minutes:
			card = {"label": _("{0} (min)").format(label), "value": value, "datatype": "Int"}
		else:
			card = {"label": label, "value": hhmm(value) or "00:00", "datatype": "Data"}
		return {**card, "indicator": indicator} if indicator else card

	def count(label, statuses, indicator):
		value = sum(r["status"] in statuses for r in rows)
		return {"label": label, "value": value, "datatype": "Int", "indicator": indicator}

	return [
		total(_("Actual ATT"), totals.actual_attended, "Blue"),
		total(_("OT Time"), totals.overtime),
		total(_("Work Time"), totals.work),
		total(_("Late"), totals.late, "Red"),
		total(_("Early"), totals.early, "Red"),
		count(_("Present"), ("Present", "Work From Home"), "Green"),
		count(_("Half Day"), ("Half Day",), "Orange"),
		count(_("On Leave"), ("On Leave",), "Orange"),
		count(_("Absent"), ("Absent",), "Red"),
	]
