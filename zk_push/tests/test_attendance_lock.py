# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

"""Attendance period lock and manager approval. Run on a bench with ERPNext + HRMS:
bench --site <site> run-tests --module zk_push.tests.test_attendance_lock"""

from datetime import date, datetime
from unittest.mock import patch

import frappe
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.model.workflow import apply_workflow
from frappe.tests.utils import FrappeTestCase

from zk_push import attendance_lock as lock
from zk_push import roles
from zk_push.zk_push.report.zk_time_card.zk_time_card import execute

COMPANY = "_Test Company"
EMPLOYEE_USER = "zk_lock_employee@example.com"
MANAGER_USER = "zk_lock_manager@example.com"
PERIOD_MANAGER_USER = "zk_lock_period@example.com"
SHIFT = "_ZK Lock Test Shift"


def clear_workflow_cache():
	# The class rollback removes the workflow, but not Frappe's cached name for it.
	frappe.cache.hdel("workflow", lock.REQUEST)
	frappe.clear_cache(doctype=lock.REQUEST)


class TestAttendanceLock(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.addClassCleanup(clear_workflow_cache)  # runs before the class rollback
		roles.setup()
		lock.setup()

	def setUp(self):
		frappe.set_user("Administrator")
		self.employee = make_employee(EMPLOYEE_USER, company=COMPANY)
		self.manager = make_employee(MANAGER_USER, company=COMPANY)
		frappe.db.set_value("Employee", self.employee, {"reports_to": self.manager, "holiday_list": None})
		if not frappe.db.exists("User", PERIOD_MANAGER_USER):
			frappe.get_doc(
				{"doctype": "User", "email": PERIOD_MANAGER_USER, "first_name": "Period", "send_welcome_email": 0,
					"roles": [{"role": roles.PERIOD_MANAGER}]}
			).insert(ignore_permissions=True)  # fmt: skip
		for doctype in ("Attendance Request", "Attendance"):
			for name in frappe.get_all(doctype, {"employee": self.employee}, pluck="name"):
				frappe.db.delete(doctype, name)
		frappe.db.delete(lock.SNAPSHOT, {"employee": self.employee})
		frappe.db.delete("Notification Log", {"for_user": ("in", [EMPLOYEE_USER, MANAGER_USER, PERIOD_MANAGER_USER])})
		settings = frappe.get_doc(lock.SETTINGS)
		settings.update({"lock_enabled": 1, "period_end_day": 16, "lock_after_days": 2, "approval_workflow": 1})
		settings.save()
		frappe.db.set_single_value(lock.SETTINGS, {"locked_through": None, "last_auto_close": None, "last_reminder": None})

	def tearDown(self):
		frappe.set_user("Administrator")

	def request(self, day, user=EMPLOYEE_USER):
		frappe.set_user(user)
		try:
			return frappe.get_doc(
				{"doctype": lock.REQUEST, "employee": self.employee, "company": COMPANY, "from_date": day,
					"to_date": day, "reason": "On Duty", "explanation": "forgot to punch", "zk_justification": "Forgot to Punch Out", "include_holidays": 1}
			).insert()  # fmt: skip
		finally:
			frappe.set_user("Administrator")

	def act(self, doc, action, user):
		frappe.set_user(user)
		try:
			return apply_workflow(frappe.get_doc(lock.REQUEST, doc.name), action)
		finally:
			frappe.set_user("Administrator")

	def notified(self, user, text):
		return frappe.get_all("Notification Log", {"for_user": user, "subject": ("like", f"%{text}%")}, pluck="subject")

	def link_of(self, user, text):
		links = frappe.get_all("Notification Log", {"for_user": user, "subject": ("like", f"%{text}%")}, pluck="link")
		return links[0] if links else None

	def test_closed_period_is_only_for_hr(self):
		lock.close(date(2026, 10, 16))
		with self.assertRaisesRegex(frappe.ValidationError, "closed"):
			self.request("2026-10-10")
		self.request("2026-10-20")  # the next period is open
		self.request("2026-10-11", user=PERIOD_MANAGER_USER)

	def test_manager_decides_and_the_lock_sends_the_rest_to_hr(self):
		approved = self.request("2026-10-20")
		self.assertEqual(approved.get(lock.APPROVER_FIELD), MANAGER_USER)
		self.act(approved, lock.SEND, EMPLOYEE_USER)
		self.assertEqual(frappe.db.get_value(lock.REQUEST, approved.name, lock.STATE_FIELD), lock.PENDING_MANAGER)
		self.assertTrue(self.notified(MANAGER_USER, "asks you to approve"))
		self.act(approved, lock.APPROVE, MANAGER_USER)
		self.assertEqual(frappe.db.get_value(lock.REQUEST, approved.name, "docstatus"), 1)
		self.assertTrue(self.notified(EMPLOYEE_USER, "was approved"))

		waiting = self.request("2026-10-21")
		self.act(waiting, lock.SEND, EMPLOYEE_USER)
		lock.close(date(2026, 11, 16))
		self.assertEqual(frappe.db.get_value(lock.REQUEST, waiting.name, lock.STATE_FIELD), lock.PENDING_HR)
		# HR's notice covers several requests: it opens the list of those waiting for HR.
		self.assertEqual(self.link_of(PERIOD_MANAGER_USER, "need HR's decision"), "/app/attendance-request?workflow_state=Pending+HR")
		# After the lock the manager can no longer decide; HR can.
		with self.assertRaises(frappe.ValidationError):
			self.act(waiting, lock.APPROVE, MANAGER_USER)
		self.act(waiting, lock.APPROVE, PERIOD_MANAGER_USER)
		self.assertEqual(frappe.db.get_value(lock.REQUEST, waiting.name, "docstatus"), 1)

	def test_after_a_rejection_the_employee_can_send_a_new_request(self):
		rejected = self.request("2026-10-23")
		self.act(rejected, lock.SEND, EMPLOYEE_USER)
		self.act(rejected, lock.REJECT, MANAGER_USER)
		self.assertEqual(frappe.db.get_value(lock.REQUEST, rejected.name, [lock.STATE_FIELD, "docstatus"]), (lock.REJECTED, 2))
		self.assertTrue(self.notified(EMPLOYEE_USER, "was rejected"))
		again = self.request("2026-10-23")  # HRMS refuses requests overlapping an open one
		self.act(again, lock.SEND, EMPLOYEE_USER)
		self.assertEqual(frappe.db.get_value(lock.REQUEST, again.name, lock.STATE_FIELD), lock.PENDING_MANAGER)

	def test_manager_decides_a_request_sent_before_the_justification_list(self):
		# Sent before the update: no justification, a half day, no shift though the employee has one now.
		shift = "_ZK Lock Test Shift"
		if not frappe.db.exists("Shift Type", shift):
			frappe.get_doc({"doctype": "Shift Type", "name": shift, "start_time": "08:00:00", "end_time": "17:00:00"}).insert()
		for day in ("2026-10-24", "2026-10-25"):
			old = self.request(day)
			self.act(old, lock.SEND, EMPLOYEE_USER)
			frappe.db.set_value(lock.REQUEST, old.name, {"zk_justification": None, "half_day": 1, "half_day_date": day})
			frappe.db.set_value("Employee", self.employee, "default_shift", shift)
			# Neither the reset of Half Day nor the shift filled in may count as changing what was sent.
			action = lock.REJECT if day == "2026-10-24" else lock.APPROVE
			self.act(old, action, MANAGER_USER)
			self.assertEqual(frappe.db.get_value(lock.REQUEST, old.name, "half_day"), 1)
			frappe.db.set_value("Employee", self.employee, "default_shift", None)
		self.assertEqual(frappe.db.get_value(lock.REQUEST, {"from_date": "2026-10-25", "employee": self.employee}, "docstatus"), 1)

	def test_no_manager_goes_straight_to_hr(self):
		frappe.db.set_value("Employee", self.employee, "reports_to", None)
		doc = self.request("2026-10-22")
		self.assertFalse(doc.get(lock.APPROVER_FIELD))
		self.act(doc, lock.SEND, EMPLOYEE_USER)
		self.assertEqual(frappe.db.get_value(lock.REQUEST, doc.name, lock.STATE_FIELD), lock.PENDING_HR)

	def test_closed_period_time_card_is_frozen(self):
		if not frappe.db.exists("Shift Type", SHIFT):
			frappe.get_doc({"doctype": "Shift Type", "name": SHIFT, "start_time": "08:00:00", "end_time": "17:00:00"}).insert()
		frappe.db.set_value("Shift Type", SHIFT, {"start_time": "08:00:00", "enable_late_entry_marking": 1,
			"late_entry_grace_period": 0})  # fmt: skip
		frappe.get_doc(
			{"doctype": "Attendance", "employee": self.employee, "company": COMPANY, "attendance_date": "2026-10-05",
				"status": "Present", "shift": SHIFT, "in_time": "2026-10-05 08:30:00", "out_time": "2026-10-05 17:00:00"}
		).submit()  # fmt: skip

		def late():
			filters = {"employee": self.employee, "from_date": "2026-10-01", "to_date": "2026-10-10", "overtime_after": 60}
			return [r["late"] for r in execute(filters)[1] if r.get("attendance")]

		self.assertEqual(late(), ["00:30"])
		lock.close(date(2026, 10, 16))
		frappe.db.set_value("Shift Type", SHIFT, "start_time", "08:15:00")
		self.assertEqual(late(), ["00:30"])  # closed: the shift as it was
		lock.reopen(date(2026, 9, 16))
		self.assertFalse(frappe.db.exists(lock.SNAPSHOT, {"employee": self.employee}))
		self.assertEqual(late(), ["00:15"])

	def test_period_manager_opens_the_time_card_of_an_employee_with_a_shift(self):
		from frappe.desk.query_report import run

		if not frappe.db.exists("Shift Type", SHIFT):
			frappe.get_doc({"doctype": "Shift Type", "name": SHIFT, "start_time": "08:00:00", "end_time": "17:00:00"}).insert()
		frappe.get_doc(
			{"doctype": "Attendance", "employee": self.employee, "company": COMPANY, "attendance_date": "2026-10-09",
				"status": "Present", "shift": SHIFT, "in_time": "2026-10-09 08:00:00", "out_time": "2026-10-09 17:00:00"}
		).submit()  # fmt: skip
		frappe.set_user(PERIOD_MANAGER_USER)
		try:
			# Through the report runner, as the desk calls it: it checks read access to the linked doctypes.
			result = run("ZK Time Card", filters={"employee": self.employee, "from_date": "2026-10-09", "to_date": "2026-10-09"})
		finally:
			frappe.set_user("Administrator")
		self.assertEqual([r["shift"] for r in result["result"] if r.get("attendance")], [SHIFT])

	def test_hr_decision_after_the_lock_reaches_the_frozen_time_card(self):
		frappe.get_doc(
			{"doctype": "Attendance", "employee": self.employee, "company": COMPANY, "attendance_date": "2026-10-07",
				"status": "Absent"}
		).submit()  # fmt: skip
		lock.close(date(2026, 10, 16))
		doc = self.request("2026-10-07", user="Administrator")
		frappe.db.set_value(lock.REQUEST, doc.name, lock.STATE_FIELD, lock.PENDING_HR)  # as after the lock
		self.act(doc, lock.APPROVE, PERIOD_MANAGER_USER)
		statuses = [r["status"] for r in execute({"employee": self.employee, "from_date": "2026-10-07",
			"to_date": "2026-10-07"})[1]]  # fmt: skip
		self.assertEqual(statuses, ["Present"])

	def test_reminder_on_period_end_day(self):
		frappe.get_doc(
			{"doctype": "Attendance", "employee": self.employee, "company": COMPANY, "attendance_date": "2026-10-06",
				"status": "Absent"}
		).submit()  # fmt: skip
		waiting = self.request("2026-10-08")
		self.act(waiting, lock.SEND, EMPLOYEE_USER)
		lock.remind(date(2026, 10, 16))
		self.assertTrue(self.notified(EMPLOYEE_USER, "need a justification"))
		self.assertEqual(
			self.link_of(MANAGER_USER, "wait for your decision"),
			"/app/attendance-request?workflow_state=Pending+Manager&zk_approver=zk_lock_manager%40example.com",
		)

	def test_hourly_run_closes_once_and_respects_a_reopen(self):
		with patch.object(lock, "now_datetime", return_value=datetime(2026, 10, 17, 23, 0)):
			lock.run()
		self.assertEqual(lock.locked_through(), date(2026, 9, 16))  # 16 Oct + 2 days: not before the 18th
		with patch.object(lock, "now_datetime", return_value=datetime(2026, 10, 18, 0, 5)):
			lock.run()
			self.assertEqual(lock.locked_through(), date(2026, 10, 16))
			lock.reopen(date(2026, 9, 16))
			lock.run()
		self.assertEqual(lock.locked_through(), date(2026, 9, 16))  # HR reopened it: not closed again

	def test_manual_close_takes_period_ends_only(self):
		with self.assertRaisesRegex(frappe.ValidationError, "period end"):
			lock.set_locked_through("2026-10-15")
		self.assertEqual(lock.set_locked_through("2026-10-16"), date(2026, 10, 16))
		self.assertIsNone(lock.set_locked_through(None))

	def test_requester_cannot_pick_the_approver_or_change_a_sent_request(self):
		from frappe.client import save, submit

		doc = self.request("2026-10-24")
		frappe.set_user(EMPLOYEE_USER)
		try:
			# A REST save that sends it with the employee as their own approver.
			forged = {**frappe.get_doc(lock.REQUEST, doc.name).as_dict(), lock.STATE_FIELD: lock.PENDING_MANAGER,
				lock.APPROVER_FIELD: EMPLOYEE_USER}  # fmt: skip
			save(frappe.as_json(forged))
			self.assertEqual(frappe.db.get_value(lock.REQUEST, doc.name, lock.APPROVER_FIELD), MANAGER_USER)
			with self.assertRaises(frappe.PermissionError):
				submit(frappe.get_doc(lock.REQUEST, doc.name).as_dict())
			with self.assertRaisesRegex(frappe.ValidationError, "already sent"):
				save(frappe.as_json({**frappe.get_doc(lock.REQUEST, doc.name).as_dict(), "to_date": "2026-10-25"}))
		finally:
			frappe.set_user("Administrator")
		self.act(doc, lock.APPROVE, MANAGER_USER)
		self.assertEqual(frappe.db.get_value(lock.REQUEST, doc.name, "docstatus"), 1)

	def test_frozen_time_card_keeps_live_rows_of_employees_without_a_saved_card(self):
		attendance = {"doctype": "Attendance", "company": COMPANY, "status": "Present"}
		frappe.get_doc({**attendance, "employee": self.employee, "attendance_date": "2026-10-05"}).submit()
		lock.close(date(2026, 10, 16))
		# Entered after the close (a late onboarding): nobody saved a card for them. An employee who
		# existed at the close has a card even without Attendance (the days not marked).
		late = make_employee("zk_lock_late@example.com", company=COMPANY, date_of_joining="2026-10-01")
		frappe.get_doc({**attendance, "employee": late, "attendance_date": "2026-10-06"}).submit()
		rows = execute({"company": COMPANY, "from_date": "2026-10-01", "to_date": "2026-10-10"})[1]
		days = {(r["employee"], str(r["attendance_date"])) for r in rows if r.get("attendance")}
		self.assertIn((self.employee, "2026-10-05"), days)
		self.assertIn((late, "2026-10-06"), days)

	def test_period_settings_that_would_break_saved_cards_are_refused(self):
		settings = frappe.get_doc(lock.SETTINGS)
		settings.lock_after_days = 0  # would close a period while its last day is still going
		with self.assertRaisesRegex(frappe.ValidationError, "1 to 27"):
			settings.save()
		lock.close(date(2026, 10, 16))
		settings = frappe.get_doc(lock.SETTINGS)
		settings.period_end_day = 20  # new periods would overlap the saved cards
		with self.assertRaisesRegex(frappe.ValidationError, "Reopen"):
			settings.save()
