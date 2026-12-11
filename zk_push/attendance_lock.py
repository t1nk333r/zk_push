# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

"""Attendance period lock and manager approval of Attendance Requests (ZK Push Settings).

Pay periods end on Period End Day (16: the 17th to the 16th). At midnight Lock After days later the
period closes (run hourly):
- Attendance Requests dated in it can no longer be created, changed, approved, cancelled or deleted,
  except by roles.LOCK_ROLES (HR Manager, Attendance Period Manager, IT, System Manager);
- justifications still waiting for the manager go to HR (Pending HR);
- each employee's ZK Time Card inputs for the period (their Attendance, the days not marked, and the
  shifts as they were) are saved as a ZK Time Card Snapshot, which the report shows from then on, so
  later edits or shift changes do not change a closed period. An Attendance Request approved or
  cancelled in a closed period (only LOCK_ROLES can) saves that employee's period again.
On Period End Day, from REMINDER_HOUR, employees with days to justify and managers with justifications
waiting get an in-app notification.

With Manager Approval, Attendance Request follows WORKFLOW: Draft -> Pending Manager (the employee's
Reports To, saved in APPROVER_FIELD) -> Approved (submitted) / Rejected, or Pending HR when the employee
has no manager with a user or the period closes first.
"""

import json

import frappe
from frappe import _
from frappe.utils import add_days, cstr, get_datetime, getdate, now_datetime, to_timedelta, today

from zk_push import periods, roles

SETTINGS = "ZK Push Settings"
SNAPSHOT = "ZK Time Card Snapshot"
REQUEST = "Attendance Request"
WORKFLOW = "Attendance Request Approval"
APPROVER_FIELD = "zk_approver"
STATE_FIELD = "workflow_state"
DRAFT, PENDING_MANAGER, PENDING_HR, APPROVED, REJECTED = "Draft", "Pending Manager", "Pending HR", "Approved", "Rejected"
STATE_STYLES = {DRAFT: "", PENDING_MANAGER: "Warning", PENDING_HR: "Warning", APPROVED: "Success", REJECTED: "Danger"}
SEND, APPROVE, REJECT = "Send for Approval", "Approve", "Reject"
# The reminder on Period End Day waits until the working day has started.
REMINDER_HOUR = 9
# Who gets the justifications the managers did not decide.
HR_ROLES = ("HR Manager", roles.PERIOD_MANAGER)
# What a manager approves. Once sent, only HR may change it (the workflow's allow_edit is enforced in
# the form only; a REST save would otherwise change the days after the manager saw them).
REQUEST_CONTENT = ("employee", "from_date", "to_date", "half_day", "half_day_date", "reason", "explanation",
	"zk_justification", "shift", "include_holidays")  # fmt: skip

CUSTOM_FIELDS = {
	REQUEST: [
		{
			"fieldname": APPROVER_FIELD,
			"label": "Approver",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "explanation",
			"read_only": 1,
			"no_copy": 1,
			"description": "The employee's Reports To, who approves this request. Blank: it goes to HR.",
		},
		# Frappe makes this field when a workflow is saved; made here so turning Manager Approval on
		# does not alter the table (a schema change commits whatever else is in the transaction).
		{
			"fieldname": STATE_FIELD,
			"label": "Workflow State",
			"fieldtype": "Link",
			"options": "Workflow State",
			"hidden": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
		},
	]
}


def settings():
	"""The lock settings, with the field defaults while nobody has saved the form."""
	raw = frappe.db.get_singles_dict(SETTINGS)
	s = frappe._dict(raw)
	for field in ("lock_enabled", "approval_workflow"):
		s[field] = bool(int(raw.get(field) or 0))
	for field in ("locked_through", "last_auto_close", "last_reminder"):
		s[field] = getdate(raw[field]) if raw.get(field) else None
	s.end_day = min(max(int(raw.get("period_end_day") or 16), 1), 28)
	# At least 1: a period closed on its own last day would lose that day (its Attendance comes later).
	s.after_days = max(int(2 if raw.get("lock_after_days") in (None, "") else raw["lock_after_days"]), 1)
	return s


def locked_through():
	"""The last closed day, or None when the lock is off."""
	s = settings()
	return getdate(s.locked_through) if s.lock_enabled and s.locked_through else None


def setup():
	"""After migrate: the roles and fields, and the workflow if Manager Approval is on."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(CUSTOM_FIELDS, update=True)
	setup_workflow(bool(settings().approval_workflow))


def remove():
	"""Before uninstall. The workflow state field stays if another workflow on Attendance Request uses it."""
	frappe.delete_doc("Workflow", WORKFLOW, ignore_missing=True, force=True)
	frappe.delete_doc("Custom Field", f"{REQUEST}-{APPROVER_FIELD}", ignore_missing=True, force=True)
	if not frappe.db.exists("Workflow", {"document_type": REQUEST}):
		frappe.delete_doc("Custom Field", f"{REQUEST}-{STATE_FIELD}", ignore_missing=True, force=True)


# --- Attendance Request -------------------------------------------------------------------------


def approver_for(employee: str) -> str | None:
	"""The user of the employee's Reports To, if they have one and it is not the employee."""
	manager, own_user = frappe.db.get_value("Employee", employee, ["reports_to", "user_id"]) or (None, None)
	user = frappe.db.get_value("Employee", manager, "user_id") if manager else None
	return user if user and user != own_user else None


def check_lock(doc, method=None):
	"""Attendance Request validate / before_cancel / on_trash: refuse touching a closed period."""
	through = locked_through()
	if not through or roles.can_change_closed_period():
		return
	before = None if doc.is_new() else doc.get_doc_before_save()
	starts = [doc.from_date, before.from_date if before else None]
	if any(d and getdate(d) <= through for d in starts):
		frappe.throw(
			_("The attendance period up to {0} is closed. Only HR can change Attendance Requests for those days.").format(
				frappe.format(through, {"fieldtype": "Date"})
			),
			title=_("Period Closed"),
		)


def validate_request(doc, method=None):
	check_lock(doc)
	before = None if doc.is_new() else doc.get_doc_before_save()
	if doc.docstatus == 0 and (before.get(STATE_FIELD) if before else None) in (None, "", DRAFT):
		# Set from Reports To on every save of a draft, including the one that sends it: the field is read
		# only in the form, not on the server, so a value sent by the client must never pick the approver.
		doc.set(APPROVER_FIELD, approver_for(doc.employee))
	elif before:
		doc.set(APPROVER_FIELD, before.get(APPROVER_FIELD))
		if doc.docstatus == 0 and not roles.can_change_closed_period() and any(
			_changed(doc, before, f) for f in REQUEST_CONTENT
		):
			frappe.throw(_("This justification was already sent. Only HR can change it now."), title=_("Not Allowed"))


def _changed(doc, before, field) -> bool:
	"""Whether a sent request's field was changed. cstr: a REST save sends dates and checks as text, the
	saved document has date and int. An empty Shift filled in is not a change: HRMS (from 15.60 or so) fills
	it on every save when the employee has one shift, and checks it is one of theirs."""
	if field == "shift" and not before.get(field):
		return False
	return cstr(doc.get(field)) != cstr(before.get(field))


def on_request_update(doc, method=None):
	"""Tell whoever has to act next."""
	if not doc.has_value_changed(STATE_FIELD) or not doc.get(STATE_FIELD):
		return
	state = doc.get(STATE_FIELD)
	if state == PENDING_MANAGER and doc.get(APPROVER_FIELD):
		frappe.share.add_docshare(REQUEST, doc.name, doc.get(APPROVER_FIELD), read=1, write=1, submit=1,
			flags={"ignore_share_permission": True})  # fmt: skip
		notify([doc.get(APPROVER_FIELD)], _("{0} asks you to approve a justification for {1}").format(
			doc.employee_name, _request_days(doc)), doc)  # fmt: skip
	elif state == PENDING_HR:
		notify(hr_users([doc]), _("Justification of {0} for {1} needs HR's decision").format(
			doc.employee_name, _request_days(doc)), doc)  # fmt: skip
	elif state == REJECTED:
		# Closed like a cancelled request: HRMS refuses a request overlapping any open one, so a rejected
		# draft would stop the employee from sending a new justification for the same days.
		doc.db_set("docstatus", 2)
		notify([_employee_user(doc.employee)], _("Your justification for {0} was rejected").format(_request_days(doc)), doc)


def on_request_submit(doc, method=None):
	if doc.get(STATE_FIELD) == APPROVED:
		notify([_employee_user(doc.employee)], _("Your justification for {0} was approved").format(_request_days(doc)), doc)
	refresh_snapshots(doc)


def on_request_cancel(doc, method=None):
	refresh_snapshots(doc)


def refresh_snapshots(doc):
	"""A request approved or cancelled in a closed period (by HR) changes that period's Attendance: save
	the employee's period again, so the frozen time card shows the decision."""
	through = locked_through()
	if not through or getdate(doc.from_date) > through:
		return
	s = settings()
	end = periods.period_end(getdate(doc.from_date), s.end_day)
	last = min(getdate(doc.to_date), through)
	while end <= periods.period_end(last, s.end_day) and end <= through:
		snapshot(periods.period_start(end), end, employee=doc.employee)
		end = periods.period_end(add_days(end, 1), s.end_day)


def _request_days(doc):
	fmt = {"fieldtype": "Date"}
	if doc.from_date == doc.to_date:
		return frappe.format(doc.from_date, fmt)
	return f"{frappe.format(doc.from_date, fmt)} - {frappe.format(doc.to_date, fmt)}"


def _employee_user(employee):
	return frappe.db.get_value("Employee", employee, "user_id")


# --- Notifications -------------------------------------------------------------------------------


def notify(users, subject, doc=None, body=None, link=None):
	"""In-app notifications ("Alert": shown in the bell, never emailed). Clicking one opens `doc`, or
	`link` (a desk path) for a notification about several requests."""
	for user in sorted({u for u in users if u and u != "Guest"}):
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": user,
				"type": "Alert",
				"subject": subject,
				"email_content": body,
				"document_type": doc.doctype if doc else None,
				"document_name": doc.name if doc else None,
				"link": link,
			}
		).insert(ignore_permissions=True)


def request_list(**filters):
	"""Desk path of the Attendance Request list with these filters."""
	from urllib.parse import urlencode

	return "/app/attendance-request?" + urlencode(filters)


def hr_users(docs=()):
	"""Enabled HR users; given documents, only those who may read at least one (User Permissions can
	limit an HR user to a company, and a notification names the employee)."""
	users = frappe.get_all(
		"Has Role", filters={"role": ("in", HR_ROLES), "parenttype": "User"}, pluck="parent", distinct=True
	)
	users = frappe.get_all("User", filters={"name": ("in", users or [""]), "enabled": 1, "user_type": "System User"},
		pluck="name")  # fmt: skip
	if not docs:
		return users
	return [u for u in users if any(frappe.has_permission(REQUEST, "read", d, user=u) for d in docs)]


def remind(day=None):
	"""On Period End Day: employees with days that still need a justification (One Punch, or Absent),
	and managers with justifications waiting for them, are told before the period closes."""
	s = settings()
	day = getdate(day or today())
	start, end = periods.period_start(day), day
	locks_on = frappe.format(periods.lock_day(end, s.after_days), {"fieldtype": "Date"})
	open_days = frappe.get_all(
		"Attendance",
		filters={"docstatus": 1, "attendance_date": ("between", [start, end])},
		or_filters={"status": "Absent", "zk_one_punch": 1},
		fields=["employee", "attendance_date", "leave_type"],
		order_by="attendance_date",
	)
	waiting = frappe.get_all(
		REQUEST,
		filters={"docstatus": 0, "from_date": ("<=", end), "to_date": (">=", start)},
		fields=["employee", "from_date", "to_date", STATE_FIELD, APPROVER_FIELD],
	)
	# A justification sent and waiting for a decision covers its days; a draft not sent yet does not
	# (without Manager Approval every draft waits for HR to submit it).
	pending = (PENDING_MANAGER, PENDING_HR) if s.approval_workflow else (None, "", DRAFT, PENDING_MANAGER, PENDING_HR)
	sent = [r for r in waiting if r.get(STATE_FIELD) in pending]
	by_employee = {}
	for row in open_days:
		if row.leave_type:
			continue  # half-day leave: HRMS skips leave days, so a justification cannot clear it
		day_ = getdate(row.attendance_date)
		if any(r.employee == row.employee and getdate(r.from_date) <= day_ <= getdate(r.to_date) for r in sent):
			continue  # already justified, waiting for a decision
		by_employee.setdefault(row.employee, set()).add(day_)  # a day with two shifts counts once
	for employee, days in by_employee.items():
		days = sorted(days)
		notify(
			[_employee_user(employee)],
			_("{0} day(s) need a justification before the period closes on {1}").format(len(days), locks_on),
			body=", ".join(frappe.format(d, {"fieldtype": "Date"}) for d in days),
			link="/app/attendance-request/new",
		)
	per_manager = {}
	for r in waiting:
		if r.get(STATE_FIELD) == PENDING_MANAGER and r.get(APPROVER_FIELD):
			per_manager[r.get(APPROVER_FIELD)] = per_manager.get(r.get(APPROVER_FIELD), 0) + 1
	for manager, count in per_manager.items():
		notify(
			[manager],
			_("{0} justification(s) wait for your decision; the period closes on {1}, then they go to HR").format(
				count, locks_on
			),
			link=request_list(**{STATE_FIELD: PENDING_MANAGER, APPROVER_FIELD: manager}),
		)


# --- Closing and reopening -----------------------------------------------------------------------


def run():
	"""Hourly: close the periods whose lock day has come, and send the reminder on Period End Day."""
	s = settings()
	if not s.lock_enabled:
		return
	now = now_datetime()
	target = periods.lock_target(now.date(), s.end_day, s.after_days)
	if not s.last_auto_close or target > getdate(s.last_auto_close):
		if not s.locked_through or target > getdate(s.locked_through):
			close(target)
		frappe.db.set_single_value(SETTINGS, "last_auto_close", target)
	if now.day == s.end_day and now.hour >= REMINDER_HOUR and str(s.last_reminder or "") != str(now.date()):
		remind(now.date())
		frappe.db.set_single_value(SETTINGS, "last_reminder", now.date())


def close(through):
	"""Close every period up to `through` (a period end): send the undecided justifications to HR and
	save the time cards of the periods closed now (only the last one when nothing was closed before)."""
	s = settings()
	through = getdate(through)
	current = getdate(s.locked_through) if s.locked_through else None
	escalate(through)
	for end in periods.ends_between(current, through, s.end_day) if current else [through]:
		snapshot(periods.period_start(end), end)
	_set_locked_through(through, _("Closed through {0}"))


def reopen(through):
	"""Move the lock back to `through` (a period end, or None for nothing closed). The saved time cards
	after it are deleted: the report works those days out from the current data again."""
	through = getdate(through) if through else None
	frappe.db.delete(SNAPSHOT, {"period_to": (">", through)} if through else {})
	_set_locked_through(through, _("Reopened: locked through {0}") if through else _("Reopened: nothing locked"))


def _set_locked_through(through, message):
	frappe.db.set_single_value(SETTINGS, "locked_through", through)
	frappe.get_doc(SETTINGS).add_comment(
		"Info", message.format(frappe.format(through, {"fieldtype": "Date"})) if through else message
	)


@frappe.whitelist(methods=["POST"])
def set_locked_through(date: str | None = None):
	"""Close or reopen periods by hand (Change Locked Through on ZK Push Settings)."""
	frappe.only_for(roles.LOCK_ROLES)
	s = settings()
	if not s.lock_enabled:
		frappe.throw(_("Turn on Lock Closed Periods first."))
	date = getdate(date) if date else None
	if date and date.day != s.end_day:
		frappe.throw(_("Pick a period end: day {0} of the month.").format(s.end_day))
	if date and date >= getdate(today()):
		frappe.throw(_("A period can only be closed after it has ended."))
	current = getdate(s.locked_through) if s.locked_through else None
	if date and (not current or date > current):
		close(date)
		if not s.last_auto_close or date > getdate(s.last_auto_close):
			frappe.db.set_single_value(SETTINGS, "last_auto_close", date)  # not closed again automatically
	elif date != current:
		reopen(date)
	return locked_through()


def escalate(through):
	"""Justifications still waiting for the manager when their period closes go to HR."""
	if not frappe.db.has_column(REQUEST, STATE_FIELD):
		return
	names = frappe.get_all(
		REQUEST,
		filters={"docstatus": 0, STATE_FIELD: PENDING_MANAGER, "from_date": ("<=", through)},
		pluck="name",
	)
	docs = []
	for name in names:
		# Not a workflow transition: nobody acted, the deadline passed. db_set skips the period check.
		doc = frappe.get_doc(REQUEST, name)
		doc.db_set(STATE_FIELD, PENDING_HR)
		doc.add_comment("Workflow", _("{0}: the manager did not decide before the period closed").format(_(PENDING_HR)))
		docs.append(doc)
	# Each HR user hears only of the requests they may read (User Permissions can limit them to a company).
	for user in hr_users():
		count = sum(1 for d in docs if frappe.has_permission(REQUEST, "read", d, user=user))
		if count:
			notify(
				[user],
				_("{0} justification(s) were not decided by the managers before the period closed and need HR's decision").format(
					count
				),
				link=request_list(**{STATE_FIELD: PENDING_HR}),
			)


# --- Frozen time cards ---------------------------------------------------------------------------


def snapshot(period_from, period_to, employee=None):
	"""Save each employee's ZK Time Card inputs for the period (replacing what was saved)."""
	from zk_push.zk_push.report.zk_time_card import zk_time_card as report

	filters = frappe._dict(from_date=getdate(period_from), to_date=getdate(period_to), employee=employee)
	rows = report.attendance_rows(filters, ignore_permissions=True)
	not_marked = report.not_marked_rows(filters, rows, ignore_permissions=True)
	shifts = report.shift_types()
	employees = {}
	for r in rows:
		employees.setdefault(r.employee, ([], []))[0].append(r)
	for r in not_marked:
		employees.setdefault(r["employee"], ([], []))[1].append(r)
	# Every saved card overlapping this period goes, not only one with the same dates: two cards for the
	# same days would show each day twice in the report.
	stale = {"period_from": ("<=", filters.to_date), "period_to": (">=", filters.from_date)}
	if employee:
		stale["employee"] = employee
	frappe.db.delete(SNAPSHOT, stale)
	for name, (attendance, missing) in employees.items():
		used = {r.shift for r in attendance if r.shift}
		frappe.get_doc(
			{
				"doctype": SNAPSHOT,
				"employee": name,
				"company": (attendance or missing)[0]["company"],
				"period_from": filters.from_date,
				"period_to": filters.to_date,
				"attendance": frappe.as_json(attendance),
				"shifts": frappe.as_json({k: v for k, v in shifts.items() if k in used}),
				"not_marked": frappe.as_json(missing),
			}
		).insert(ignore_permissions=True)


class Frozen:
	"""The saved time card inputs for the closed days a report covers."""

	def __init__(self, ranges, attendance, not_marked):
		self.ranges = ranges  # {employee: [(period_from, period_to)]} that have a saved card
		self.attendance = attendance
		self.not_marked = not_marked

	def covers(self, employee, day) -> bool:
		"""Whether the employee's saved card replaces their live rows on `day`. An employee with no saved
		card for a closed day (e.g. periods closed before the lock was switched on) keeps the live rows."""
		day = getdate(day)
		return any(start <= day <= end for start, end in self.ranges.get(employee, ()))


def frozen(filters):
	"""What the ZK Time Card shows for closed days, or None. Only the snapshots the user may read
	(User Permissions on Employee apply), as for the live rows."""
	through = locked_through()
	if not through or filters.from_date > through:
		return None
	last = min(filters.to_date, through)
	conditions = {"period_from": ("<=", last), "period_to": (">=", filters.from_date)}
	if filters.employee:
		conditions["employee"] = filters.employee
	if filters.company:
		conditions["company"] = filters.company
	snaps = frappe.get_list(
		SNAPSHOT,
		filters=conditions,
		fields=["employee", "period_from", "period_to", "attendance", "shifts", "not_marked"],
		limit_page_length=0,
	)
	if not snaps:
		return None
	ranges, attendance, not_marked = {}, [], []
	for snap in snaps:
		ranges.setdefault(snap.employee, []).append((getdate(snap.period_from), getdate(snap.period_to)))
		shifts = {k: _shift(v) for k, v in json.loads(snap.shifts or "{}").items()}
		for raw in json.loads(snap.attendance or "[]"):
			r = _attendance(raw)
			if filters.from_date <= r.attendance_date <= last:
				r.frozen_shift = shifts.get(r.shift)
				attendance.append(r)
		for raw in json.loads(snap.not_marked or "[]"):
			raw["attendance_date"] = getdate(raw["attendance_date"])
			if filters.from_date <= raw["attendance_date"] <= last:
				raw["day"] = _(raw["attendance_date"].strftime("%A"))
				not_marked.append(raw)
	return Frozen(ranges, attendance, not_marked)


def _attendance(raw):
	r = frappe._dict(raw)
	r.attendance_date = getdate(r.attendance_date)
	r.in_time = get_datetime(r.in_time) if r.in_time else None
	r.out_time = get_datetime(r.out_time) if r.out_time else None
	return r


def _shift(raw):
	s = frappe._dict(raw)
	s.start_time = to_timedelta(s.start_time) if s.start_time is not None else None
	s.end_time = to_timedelta(s.end_time) if s.end_time is not None else None
	return s


# --- Workflow ------------------------------------------------------------------------------------


def setup_workflow(active: bool):
	"""Make the approval workflow the first time Manager Approval is on; after that only turn it on or
	off, so changes HR makes to it in the desk stay."""
	if frappe.db.exists("Workflow", WORKFLOW):
		if bool(frappe.db.get_value("Workflow", WORKFLOW, "is_active")) != active:
			wf = frappe.get_doc("Workflow", WORKFLOW)
			wf.is_active = int(active)
			wf.save(ignore_permissions=True)
		return
	if not active:
		return
	for state, style in STATE_STYLES.items():
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state, "style": style}).insert(
				ignore_permissions=True
			)
	for action in (SEND, APPROVE, REJECT):
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)
	employees = [r for r in ("Employee", "Employee Self Service") if frappe.db.exists("Role", r)]
	submitters = [r for r in (*employees, "HR User", "HR Manager") if frappe.db.exists("Role", r)]
	hr = [r for r in roles.LOCK_ROLES if frappe.db.exists("Role", r)]
	states = [{"state": DRAFT, "doc_status": "0", "allow_edit": r} for r in submitters]
	states += [
		{"state": PENDING_MANAGER, "doc_status": "0", "allow_edit": "HR Manager"},
		*({"state": PENDING_HR, "doc_status": "0", "allow_edit": r} for r in hr),
		{"state": APPROVED, "doc_status": "1", "allow_edit": "HR Manager"},
		{"state": REJECTED, "doc_status": "0", "allow_edit": "HR Manager"},
	]
	has_manager, is_manager = f"doc.{APPROVER_FIELD}", f"doc.{APPROVER_FIELD} == frappe.session.user"
	transitions = []
	for role in submitters:
		transitions += [
			{"state": DRAFT, "action": SEND, "next_state": PENDING_MANAGER, "allowed": role, "condition": has_manager},
			{"state": DRAFT, "action": SEND, "next_state": PENDING_HR, "allowed": role, "condition": f"not {has_manager}"},
		]
	for role in employees:  # the manager decides through their own Employee role
		for action, state in ((APPROVE, APPROVED), (REJECT, REJECTED)):
			transitions.append({"state": PENDING_MANAGER, "action": action, "next_state": state, "allowed": role,
				"condition": is_manager, "allow_self_approval": 0})  # fmt: skip
	for action, state in ((APPROVE, APPROVED), (REJECT, REJECTED)):
		transitions.append({"state": PENDING_MANAGER, "action": action, "next_state": state, "allowed": "HR Manager",
			"allow_self_approval": 0})  # fmt: skip
		for role in hr:
			transitions.append({"state": PENDING_HR, "action": action, "next_state": state, "allowed": role,
				"allow_self_approval": 0})  # fmt: skip
	for t in transitions:
		t.setdefault("allow_self_approval", 1)  # sending your own request
	frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": WORKFLOW,
			"document_type": REQUEST,
			"workflow_state_field": STATE_FIELD,
			"is_active": 1,
			"send_email_alert": 0,  # notify() tells the right person; Frappe's alert mails every Employee
			"states": states,
			"transitions": transitions,
		}
	).insert(ignore_permissions=True)
