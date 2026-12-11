# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

"""One Punch on Attendance: the shift's auto attendance (after the shift end) marks a day with only a
clock in, or only a clock out, as Absent with no working hours. Such a day is flagged One Punch, with
a comment, so HR can find it (Attendance list, One Punch = Yes) and check it: approve an Attendance
Request if the employee worked, or leave it. An approved Attendance Request clears the flag."""

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate, today
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

FIELD = "zk_one_punch"
# The justification an employee picks on an Attendance Request. OTHER needs the Explanation.
JUSTIFICATION = "zk_justification"
OTHER = "Other"
JUSTIFICATIONS = ("Forgot to Punch In", "Forgot to Punch Out", "Device Not Working", OTHER)
# Required while the employee writes the request (new, or a draft not yet sent for approval). Requests
# made before the field existed can still be approved without it.
WHILE_DRAFT = "doc.docstatus == 0 && (!doc.workflow_state || doc.workflow_state == 'Draft')"
# How far back flag_half_day_leave looks.
RESYNC_DAYS = 7
CUSTOM_FIELDS = {
	"Attendance": [
		{
			"fieldname": FIELD,
			"label": "One Punch",
			"fieldtype": "Check",
			"insert_after": "out_time",
			"read_only": 1,
			"allow_on_submit": 1,
			"in_standard_filter": 1,
			"no_copy": 1,
			"description": "Only a clock in or only a clock out: HR needs to check this day. "
			"An approved Attendance Request clears it.",
		}
	],
	"Attendance Request": [
		{
			"fieldname": JUSTIFICATION,
			"label": "Justification",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(JUSTIFICATIONS),
			"insert_after": "reason",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"mandatory_depends_on": f"eval:{WHILE_DRAFT}",
			"description": "Why the day needs correcting. Other: write it in Explanation.",
		}
	],
}
# HRMS's Explanation, required when the justification is Other. Half Day is hidden: a request is for
# whole days (a half day is leave, see Leave Application).
PROPERTY_SETTERS = (
	("Attendance Request", "explanation", "mandatory_depends_on", f"eval:doc.{JUSTIFICATION} == '{OTHER}'"),
	("Attendance Request", "half_day", "hidden", "1"),
	("Attendance Request", "half_day_date", "hidden", "1"),
)


def setup_fields():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	create_custom_fields(CUSTOM_FIELDS, update=True)
	for doctype, field, prop, value in PROPERTY_SETTERS:
		fieldtype = "Check" if prop == "hidden" else "Code"
		make_property_setter(doctype, field, prop, value, fieldtype, validate_fields_for_doctype=False)


def after_install():
	"""Flag the One Punch days already marked (on an update the patch does this)."""
	from zk_push.patches.flag_one_punch_attendance import execute

	execute()


def remove_fields():
	for doctype, fields in CUSTOM_FIELDS.items():
		for field in fields:
			frappe.delete_doc("Custom Field", f"{doctype}-{field['fieldname']}", ignore_missing=True, force=True)
	for doctype, field, prop, _value in PROPERTY_SETTERS:
		frappe.db.delete("Property Setter", {"doc_type": doctype, "field_name": field, "property": prop})


def one_punch(doc) -> bool:
	return (
		bool(doc.in_time) != bool(doc.out_time)
		and doc.status != "On Leave"
		and not doc.get("attendance_request")
		and not doc.amended_from  # HR cancelled and amended it: already checked
	)


def validate(doc, method=None):
	doc.set(FIELD, 1 if one_punch(doc) else 0)


def on_submit(doc, method=None):
	if doc.get(FIELD):
		# No direction: with alternating entries HRMS stores a lone evening punch as the clock in.
		doc.add_comment("Comment", _("One punch: only one clock in/out. HR needs to check this day."))


def employee_writing(doc) -> bool:
	"""Whether the Attendance Request is still the employee's to write: new, or a draft not yet sent for
	approval (without Manager Approval every draft). Once sent, the approver and HR must not have it
	changed under them (attendance_lock.validate_request refuses any change of REQUEST_CONTENT)."""
	if doc.is_new():
		return True
	before = doc.get_doc_before_save()
	return doc.docstatus == 0 and (
		not before or (before.docstatus == 0 and before.get("workflow_state") in (None, "", "Draft"))
	)


def validate_justification(doc, method=None):
	"""Attendance Request validate: a justification from the list, and an Explanation for Other. Checked
	on the server too: a REST or mobile app save does not run the form's rules."""
	if not employee_writing(doc):
		return
	choice = doc.get(JUSTIFICATION)
	if choice not in JUSTIFICATIONS:
		frappe.throw(
			_("Pick a Justification: {0}").format(", ".join(_(j) for j in JUSTIFICATIONS)),
			frappe.MandatoryError,
			title=_("Justification Required"),
		)
	if choice == OTHER and not (doc.explanation or "").strip():
		frappe.throw(
			_("Write what happened in Explanation (Justification: Other)"),
			frappe.MandatoryError,
			title=_("Explanation Required"),
		)


def shift_assignments(employees, from_date, to_date):
	"""{employee: [assignment]} of the submitted Shift Assignments overlapping the days, Inactive ones
	included: an assignment that ended is set Inactive, but still was the shift on its days."""
	result = {}
	for a in frappe.get_all(
		"Shift Assignment",
		filters={"employee": ("in", list(employees)), "docstatus": 1, "start_date": ("<=", to_date)},
		or_filters=[["end_date", "is", "not set"], ["end_date", ">=", from_date]],
		fields=["employee", "shift_type", "start_date", "end_date", "status"],
	):
		result.setdefault(a.employee, []).append(a)
	return result


def pick_shift(assignments, default, from_date, to_date):
	"""The one shift of every day from_date .. to_date, or None. As HRMS (AttendanceRequest.validate_shifts
	in later versions, and auto attendance): a day's shift is its assignment (Active, or Inactive after it
	ended: one set Inactive before its end was stopped), else the Default Shift."""
	from_date, to_date, now = getdate(from_date), getdate(to_date or from_date), getdate(today())
	found = None
	for i in range(date_diff(to_date, from_date) + 1):
		day = add_days(from_date, i)
		shifts = {
			a.shift_type
			for a in assignments
			if getdate(a.start_date) <= day
			and (not a.end_date or day <= getdate(a.end_date))
			and (a.status == "Active" or (a.end_date and getdate(a.end_date) < now))
		} or ({default} if default else set())
		if not shifts:
			continue  # no shift that day: it does not decide
		if len(shifts) > 1 or (found and shifts != {found}):
			return None
		found = next(iter(shifts))
	return found


def default_shift(employee, from_date, to_date=None):
	"""The employee's shift for these days when there is only one (see pick_shift), else None, so they
	pick."""
	if not employee or not from_date:
		return None
	to_date = to_date or from_date
	assignments = shift_assignments([employee], from_date, to_date).get(employee, [])
	default = frappe.db.get_value("Employee", employee, "default_shift")
	return pick_shift(assignments, default, from_date, to_date)


@frappe.whitelist()
def request_shift(employee: str, from_date: str, to_date: str | None = None):
	"""For the Attendance Request form: the shift to fill in (see default_shift)."""
	frappe.has_permission("Employee", "read", employee, throw=True)
	return default_shift(employee, getdate(from_date), getdate(to_date) if to_date else None)


def prepare_request(doc, method=None):
	"""Attendance Request validate, while the employee writes it: whole days only (Half Day is hidden),
	and the employee's shift when they have only one, so the Attendance HRMS makes from it has a shift.
	Runs after HRMS's own validate (which in later versions fills the shift the same way)."""
	if not employee_writing(doc):
		return
	doc.half_day, doc.half_day_date = 0, None
	if not doc.shift:
		doc.shift = default_shift(doc.employee, doc.from_date, doc.to_date)


def justification_label(choice, explanation, reason=None) -> str:
	"""What the time card shows for a request: the picked justification, the Explanation for Other (and
	for requests made before the list existed), else HRMS's Reason."""
	explanation = " ".join((explanation or "").split())
	if len(explanation) > 80:
		explanation = explanation[:79] + "…"
	if choice and choice != OTHER:
		return _(choice)
	return explanation or (_(choice) if choice else _(reason) if reason else "")


def request_days(doc) -> list:
	"""The days of an Attendance Request HRMS acts on (AttendanceRequest.should_mark_attendance): not a
	holiday unless the request includes holidays, and not on approved leave."""
	from erpnext.setup.doctype.employee.employee import is_holiday

	days = []
	for i in range(date_diff(doc.to_date, doc.from_date) + 1):
		day = getdate(add_days(doc.from_date, i))
		if not doc.include_holidays and is_holiday(doc.employee, day, raise_exception=False):
			continue
		if doc.has_leave_record(day):
			continue
		days.append(day)
	return days


def on_attendance_request_submit(doc, method=None):
	"""An approved request means HR checked those days. HRMS updates the Attendance with db_set (no
	validate), and leaves it alone when it already has the requested status: clear the flag here."""
	days = request_days(doc)
	if days:
		frappe.db.sql(
			f"""update `tabAttendance` set `{FIELD}` = 0
			where employee = %s and attendance_date in %s and docstatus = 1 and `{FIELD}` = 1""",
			(doc.employee, tuple(days)),
		)


def on_attendance_request_cancel(doc, method=None):
	"""Flag again the days the request cleared. HRMS cancels the Attendance it linked to the request;
	the other days are still the ones marked from the punches."""
	days = request_days(doc)
	if not days:
		return
	for name in frappe.get_all(
		"Attendance",
		filters={"employee": doc.employee, "attendance_date": ["in", days], "docstatus": 1, FIELD: 0},
		pluck="name",
	):
		attendance = frappe.get_doc("Attendance", name)
		if one_punch(attendance):
			attendance.db_set(FIELD, 1, update_modified=False)


def on_leave_application_submit(doc, method=None):
	"""Approved leave turns the day's Attendance into On Leave with db_set (no validate): clear the
	flag, as validate would. Cancelling the leave cancels that Attendance, so nothing to restore."""
	if doc.status != "Approved":
		return
	frappe.db.sql(
		f"""update `tabAttendance` set `{FIELD}` = 0
		where leave_application = %s and status = 'On Leave' and docstatus = 1 and `{FIELD}` = 1""",
		doc.name,
	)


def flag_half_day_leave():
	"""Hourly: flag the one-punch days on half-day leave. HRMS creates that Attendance with
	ignore_validate when the leave is approved, and auto attendance later writes the punches into it
	with db.set_value: validate never runs on it. Only rows changed in the last RESYNC_DAYS days (the
	punches can be written long after the day when shift processing catches up)."""
	frappe.db.sql(
		f"""update `tabAttendance` set `{FIELD}` = 1
		where docstatus = 1 and status = 'Half Day' and leave_type is not null and leave_type != ''
		and `{FIELD}` = 0 and modified >= %s
		and (attendance_request is null or attendance_request = '')
		and (amended_from is null or amended_from = '')
		and ((in_time is null) != (out_time is null))""",
		add_days(today(), -RESYNC_DAYS),
	)

