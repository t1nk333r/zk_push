# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

"""Integration tests. Run on a bench with ERPNext + HRMS:  bench --site <site> run-tests --app zk_push"""

from datetime import datetime
from unittest.mock import patch
from urllib.parse import urlencode

import frappe
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.tests.utils import FrappeTestCase
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from zk_push import iclock, processing

SN = "ZKTEST000001"


def device_request(endpoint, method="GET", body=None, remote_addr="127.0.0.1", **params):
	builder = EnvironBuilder(
		path=f"/iclock/{endpoint}",
		method=method,
		query_string=urlencode({"SN": SN, **params}),
		data=body,
		content_type="text/plain",
		environ_base={"REMOTE_ADDR": remote_addr},
	)
	response = iclock.handle(endpoint, Request(builder.get_environ()))
	return response.status_code, response.get_data(as_text=True)


class TestIclock(FrappeTestCase):
	def setUp(self):
		frappe.db.delete("ZK Punch", {"device": SN})
		frappe.db.delete("ZK Request Log", {"device": SN})
		frappe.db.delete("ZK Device Command", {"device": SN})
		frappe.db.delete("ZK Device User", {"device": SN})
		frappe.db.delete("ZK Device", {"name": SN})
		frappe.cache.delete_keys("zk_push:registrations:")  # every test registers SN from 127.0.0.1
		self.delete_error_logs()
		self.employee = make_employee("zk_push_test@example.com", company="_Test Company")
		frappe.db.set_value("Employee", self.employee, "attendance_device_id", "7001")
		frappe.db.delete("Employee Checkin", {"employee": self.employee})

	def tearDown(self):
		self.delete_error_logs()

	def delete_error_logs(self):
		# Error Log is MyISAM, so the test rollback does not remove them; deleting them also means the
		# assertions only see logs written by the test itself.
		frappe.db.delete("Error Log", {"method": ("like", f"%{SN}%")})

	def enable_device(self, **values):
		frappe.db.set_value("ZK Device", SN, {"enabled": 1, "accept_any_ip": 1, **values})

	def test_agent_reports_an_unreachable_device_without_marking_it_online(self):
		device_request("cdata")
		self.enable_device(last_seen=None)
		error = "cannot reach the device (TCP 4370)"
		# The serial in ID, not SN: a site without this endpoint refuses it as an invalid SN.
		self.assertEqual(device_request("agentstatus", SN="", ID=SN, error=error), (200, "OK"))
		device = frappe.db.get_value("ZK Device", SN, ["agent_error", "agent_error_at", "last_seen"], as_dict=True)
		self.assertEqual(device.agent_error, error)
		self.assertTrue(device.agent_error_at)
		self.assertIsNone(device.last_seen)
		# The device answers again: the problem is cleared.
		self.assertEqual(device_request("cdata", options="all")[0], 200)
		self.assertFalse(frappe.db.get_value("ZK Device", SN, "agent_error"))
		# A report never registers a device.
		self.assertEqual(device_request("agentstatus", SN="", ID="ZKTEST999999", error=error)[0], 403)
		self.assertFalse(frappe.db.exists("ZK Device", "ZKTEST999999"))

	def test_unknown_device_is_registered_disabled(self):
		status, _text = device_request("cdata", options="all")
		self.assertEqual(status, 403)
		device = frappe.get_doc("ZK Device", SN)
		self.assertFalse(device.enabled)
		self.assertTrue(device.auto_registered)
		self.assertTrue(device.last_seen)

	def test_invalid_sn_rejected(self):
		builder = EnvironBuilder(path="/iclock/cdata", query_string="SN=../x")
		self.assertEqual(iclock.handle("cdata", Request(builder.get_environ())).status_code, 400)

	def test_handshake(self):
		device_request("cdata")
		self.enable_device(att_stamp="555")
		status, text = device_request("cdata", options="all", pushver="2.4.1")
		self.assertEqual(status, 200)
		self.assertIn(f"GET OPTION FROM: {SN}", text)
		self.assertIn("ATTLOGStamp=555", text)
		self.assertEqual(frappe.db.get_value("ZK Device", SN, "push_version"), "2.4.1")

	def test_punch_creates_checkin_and_ignores_resend(self):
		device_request("cdata")
		self.enable_device(device_name="Front door")
		body = "7001\t2026-11-05 08:00:00\t0\t1\t0\n9999\t2026-11-05 08:01:00\t0\t1\t0\nbroken line\n"

		status, text = device_request("cdata", "POST", body, table="ATTLOG", Stamp="100")
		self.assertEqual((status, text), (200, "OK: 3"))
		self.assertEqual(frappe.db.get_value("ZK Device", SN, "att_stamp"), "100")

		processing.process_pending()

		created = frappe.get_doc("ZK Punch", f"{SN}-7001-20261105080000")
		self.assertEqual(created.status, "Created")
		checkin = frappe.get_doc("Employee Checkin", created.employee_checkin)
		self.assertEqual(checkin.employee, self.employee)
		self.assertEqual(checkin.time, datetime(2026, 11, 5, 8, 0, 0))
		self.assertEqual(checkin.device_id, "Front door")  # the name, not the serial: employees see it
		self.assertEqual(checkin.log_type, "IN")  # new devices default to From Device Status

		self.assertEqual(frappe.db.get_value("ZK Punch", f"{SN}-9999-20261105080100", "status"), "Unmatched")

		# Device resends the same batch: nothing new is created.
		device_request("cdata", "POST", body, table="ATTLOG", Stamp="100")
		processing.process_pending()
		self.assertEqual(frappe.db.count("Employee Checkin", {"employee": self.employee}), 1)
		self.assertEqual(frappe.db.count("ZK Punch", {"device": SN}), 2)

	def test_disabled_device_punches_rejected(self):
		device_request("cdata")
		status, _ = device_request("cdata", "POST", "7001\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		self.assertEqual(status, 403)
		self.assertEqual(frappe.db.count("ZK Punch", {"device": SN}), 0)

	def test_import_from_and_log_type_mode(self):
		device_request("cdata")
		self.enable_device(import_from="2026-11-01 00:00:00", log_type_mode="From Device Status")
		body = "7001\t2026-10-01 08:00:00\t0\t1\n7001\t2026-11-05 17:00:00\t1\t1\n"
		device_request("cdata", "POST", body, table="ATTLOG")
		processing.process_pending()

		self.assertEqual(frappe.db.get_value("ZK Punch", f"{SN}-7001-20261001080000", "status"), "Skipped")
		punch = frappe.get_doc("ZK Punch", f"{SN}-7001-20261105170000")
		self.assertEqual(punch.status, "Created")
		self.assertEqual(frappe.db.get_value("Employee Checkin", punch.employee_checkin, "log_type"), "OUT")

		self.enable_device(log_type_mode="Leave Blank")
		device_request("cdata", "POST", "7001\t2026-11-06 08:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()
		punch = frappe.get_doc("ZK Punch", f"{SN}-7001-20261106080000")
		self.assertFalse(frappe.db.get_value("Employee Checkin", punch.employee_checkin, "log_type"))

	def test_discard_before_import(self):
		device_request("cdata")
		self.enable_device(import_from="2026-01-01 00:00:00", discard_before_import=1)
		body = "7001\t2024-06-01 08:00:00\t0\t1\n7001\t2026-01-01 00:00:00\t0\t1\n7001\t2026-11-05 08:00:00\t0\t1\n"
		# Every line is acknowledged, so the device does not resend the discarded ones.
		self.assertEqual(device_request("cdata", "POST", body, table="ATTLOG"), (200, "OK: 3"))
		self.assertFalse(frappe.db.exists("ZK Punch", f"{SN}-7001-20240601080000"))
		self.assertEqual(frappe.db.count("ZK Punch", {"device": SN}), 2)

		# Without the flag, older punches are kept as Skipped.
		frappe.db.set_value("ZK Device", SN, "discard_before_import", 0)
		device_request("cdata", "POST", body, table="ATTLOG")
		self.assertEqual(frappe.db.get_value("ZK Punch", f"{SN}-7001-20240601080000", "status"), "Skipped")

	def test_mapping_employee_later_requeues_unmatched(self):
		device_request("cdata")
		self.enable_device()
		device_request("cdata", "POST", "8001\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()
		name = f"{SN}-8001-20261105080000"
		self.assertEqual(frappe.db.get_value("ZK Punch", name, "status"), "Unmatched")

		employee = frappe.get_doc("Employee", self.employee)
		employee.attendance_device_id = "8001"
		employee.save()  # on_update hook requeues (runs immediately in tests)

		self.assertEqual(frappe.db.get_value("ZK Punch", name, "status"), "Created")

	def test_getrequest_stores_info(self):
		device_request("cdata")
		self.enable_device()
		status, text = device_request("getrequest", INFO="Ver 6.60,27,30,12767")
		self.assertEqual((status, text), (200, "OK"))
		self.assertEqual(frappe.db.get_value("ZK Device", SN, "device_info"), "Ver 6.60,27,30,12767")

	def test_existing_checkin_is_duplicate_not_error(self):
		# Regression: blank log_type is stored as '' and must still be detected.
		frappe.get_doc(
			{"doctype": "Employee Checkin", "employee": self.employee, "time": "2026-11-05 09:00:00"}
		).insert(ignore_permissions=True)
		device_request("cdata")
		self.enable_device()
		device_request("cdata", "POST", "7001\t2026-11-05 09:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()
		punch = frappe.get_doc("ZK Punch", f"{SN}-7001-20261105090000")
		self.assertEqual(punch.status, "Duplicate")
		self.assertEqual(punch.attempts, 1)
		self.assertTrue(punch.processed_at)
		self.assertTrue(punch.employee_name)

	def test_double_tap_is_duplicate(self):
		device_request("cdata")
		self.enable_device()
		body = "7001\t2026-11-05 08:00:01\t0\t1\n7001\t2026-11-05 08:00:04\t0\t1\n7001\t2026-11-05 17:00:00\t1\t1\n"
		device_request("cdata", "POST", body, table="ATTLOG")
		processing.process_pending()
		statuses = dict(frappe.get_all("ZK Punch", filters={"device": SN}, fields=["name", "status"], as_list=True))
		self.assertEqual(
			statuses,
			{
				f"{SN}-7001-20261105080001": "Created",
				f"{SN}-7001-20261105080004": "Duplicate",  # a double tap, not the clock out
				f"{SN}-7001-20261105170000": "Created",
			},
		)

	def test_device_time_zone(self):
		from zk_push import timezones

		device_request("cdata")
		zone = "Pacific/Auckland"  # far from any test site's time zone
		self.enable_device(time_zone=zone)
		device_request("cdata", "POST", "7001\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()
		punch = frappe.get_doc("ZK Punch", f"{SN}-7001-20261105080000")
		checkin_time = frappe.db.get_value("Employee Checkin", punch.employee_checkin, "time")
		self.assertEqual(checkin_time, timezones.to_site_time(datetime(2026, 11, 5, 8, 0), zone))
		self.assertNotEqual(checkin_time, datetime(2026, 11, 5, 8, 0))
		self.assertEqual(punch.punch_time, datetime(2026, 11, 5, 8, 0))  # as the device sent it

	def test_device_commands_round_trip(self):
		device_request("cdata")
		self.enable_device()
		from zk_push import api

		name = api.queue_command(SN, "INFO")
		_status, text = device_request("getrequest")
		self.assertEqual(text, f"C:{name}:INFO\n")
		self.assertEqual(frappe.db.get_value("ZK Device Command", name, "status"), "Sent")
		self.assertEqual(device_request("getrequest")[1], "OK")  # nothing else queued

		body = f"ID={name}&Return=0&CMD=INFO\n~DeviceName=MB20-VL\nUserCount=27\n"
		self.assertEqual(device_request("devicecmd", "POST", body), (200, "OK"))
		command = frappe.get_doc("ZK Device Command", name)
		self.assertEqual((command.status, command.return_code), ("Done", 0))
		self.assertIn("UserCount=27", command.response)

		reupload = api.queue_device_command(
			SN, "reupload", from_time="2026-10-01 00:00:00", to_time="2026-10-31 23:59:59"
		)
		self.assertEqual(
			device_request("getrequest")[1],
			f"C:{reupload}:DATA QUERY ATTLOG StartTime=2026-10-01 00:00:00\tEndTime=2026-10-31 23:59:59\n",
		)
		with self.assertRaises(frappe.ValidationError):
			api.queue_device_command(SN, "delete_user", pin="22\nCLEAR DATA")

		failed = api.queue_command(SN, "REBOOT")
		device_request("getrequest")
		device_request("devicecmd", "POST", f"ID={failed}&Return=-1002&CMD=REBOOT\n")
		self.assertEqual(frappe.db.get_value("ZK Device Command", failed, "status"), "Failed")

	def test_invalid_stamp_is_not_stored(self):
		device_request("cdata")
		self.enable_device(att_stamp="100")
		for stamp in ("1\nTransFlag=None", "x" * 200):
			status, _ = device_request("cdata", "POST", "7001\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG", Stamp=stamp)
			self.assertEqual(status, 200)
		self.assertEqual(frappe.db.get_value("ZK Device", SN, "att_stamp"), "100")

	def test_unreadable_lines_log_is_capped(self):
		device_request("cdata")
		self.enable_device()
		limit = iclock.MAX_LOGGED_INVALID_LINES
		body = "".join(f"bad line {i}\n" for i in range(limit + 5))
		self.assertEqual(device_request("cdata", "POST", body, table="ATTLOG"), (200, f"OK: {limit + 5}"))
		log = self.last_error_log(f"%unreadable ATTLOG%{SN}%")
		self.assertIn(f"bad line {limit - 1}\n", log.error)
		self.assertNotIn(f"bad line {limit}\n", log.error)
		self.assertIn("... and 5 more line(s) not shown", log.error)

	def test_sent_command_cannot_be_reset(self):
		device_request("cdata")
		self.enable_device()
		from zk_push import api

		name = api.queue_command(SN, "REBOOT")
		device_request("getrequest")
		command = frappe.get_doc("ZK Device Command", name)
		command.status = "Pending"
		with self.assertRaises(frappe.ValidationError):
			command.save()
		self.assertEqual(device_request("getrequest")[1], "OK")

	def test_multiline_command_is_failed_not_sent(self):
		device_request("cdata")
		self.enable_device()
		name = frappe.get_doc({"doctype": "ZK Device Command", "device": SN, "command": "CHECK"}).insert().name
		frappe.db.set_value("ZK Device Command", name, "command", "CHECK\nC:99:CLEAR LOG")
		self.assertEqual(device_request("getrequest")[1], "OK")
		self.assertEqual(frappe.db.get_value("ZK Device Command", name, "status"), "Failed")

	def test_stale_form_save_keeps_server_fields(self):
		device_request("cdata")
		self.enable_device(att_stamp="100")
		stale = frappe.get_doc("ZK Device", SN)
		device_request("cdata", "POST", "7001\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG", Stamp="500")
		stale.device_name = "Front door"
		stale.save()
		self.assertEqual(frappe.db.get_value("ZK Device", SN, "att_stamp"), "500")

	def test_serial_number_cannot_change(self):
		# Frappe keeps a field:-named field in sync with the name; set_only_once also locks it in the form.
		device_request("cdata")
		device = frappe.get_doc("ZK Device", SN)
		device.serial_no = "ZKTEST000002"
		device.save()
		self.assertEqual(frappe.db.get_value("ZK Device", SN, "serial_no"), SN)
		self.assertFalse(frappe.db.exists("ZK Device", "ZKTEST000002"))

	def test_reset_log_stamp(self):
		device_request("cdata")
		self.enable_device(att_stamp="500")
		from zk_push import api

		name = api.reset_log_stamp(SN)
		self.assertFalse(frappe.db.get_value("ZK Device", SN, "att_stamp"))
		self.assertEqual(frappe.db.get_value("ZK Device Command", name, "command"), "CHECK")
		self.assertIn("ATTLOGStamp=None", device_request("cdata", options="all")[1])

	def test_custom_command_requires_system_manager(self):
		# An HR Manager may queue commands (doctype permission), but only the safe ones.
		device_request("cdata")
		user = self.make_user("zk_push_hr@example.com", "HR Manager")
		frappe.set_user(user)
		try:
			frappe.get_doc({"doctype": "ZK Device Command", "device": SN, "command": "INFO"}).insert()
			with self.assertRaisesRegex(frappe.ValidationError, "System Managers"):
				frappe.get_doc({"doctype": "ZK Device Command", "device": SN, "command": "CLEAR LOG"}).insert()
			# Re-uploading punches is allowed, but nothing may ride along on it.
			reupload = "DATA QUERY ATTLOG StartTime=2026-10-01 00:00:00\tEndTime=2026-10-31 23:59:59"
			frappe.get_doc({"doctype": "ZK Device Command", "device": SN, "command": reupload}).insert()
			with self.assertRaisesRegex(frappe.ValidationError, "System Managers"):
				frappe.get_doc(
					{"doctype": "ZK Device Command", "device": SN, "command": reupload + "\tPIN=1"}
				).insert()

			from zk_push import api

			self.assertTrue(api.queue_device_command(SN, "info"))
			# frappe.only_for is skipped in tests; the command's own validate still refuses it.
			with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
				api.queue_device_command(SN, "delete_user", pin="22")
		finally:
			frappe.set_user("Administrator")

	def test_it_role_has_system_and_hr_manager_rights(self):
		from zk_push import roles
		from zk_push.zk_push.doctype.zk_device_command.zk_device_command import get_permission_query_conditions

		roles.setup()  # what migrate runs
		device_request("cdata")
		self.enable_device(allowed_ips="127.0.0.1")
		user = self.make_user("zk_push_it@example.com", roles.IT)
		frappe.set_user(user)
		try:
			# Device commands only System Managers could send, and the commands carrying passwords.
			frappe.get_doc({"doctype": "ZK Device Command", "device": SN, "command": "CLEAR LOG"}).insert()
			secret = frappe.get_doc(
				{"doctype": "ZK Device Command", "device": SN, "command": "DATA UPDATE USERINFO PIN=9\tPasswd=1"}
			).insert()
			self.assertTrue(frappe.has_permission("ZK Device Command", "read", secret))
			self.assertEqual(get_permission_query_conditions(user), "")
			self.assertTrue(frappe.has_permission("ZK Push Settings", "write"))
			# The attendance backend in HRMS, at HR Manager level.
			for doctype, ptype in (
				("Attendance", "submit"),
				("Attendance", "cancel"),
				("Attendance Request", "submit"),
				("Leave Application", "cancel"),
				("Employee Checkin", "delete"),
				("Shift Type", "write"),
				("Employee", "write"),
				("HR Settings", "write"),
			):
				self.assertTrue(frappe.has_permission(doctype, ptype), f"{doctype} {ptype}")
			# Looked-up doctypes are read only.
			self.assertTrue(frappe.has_permission("Company", "read"))
			self.assertFalse(frappe.has_permission("Company", "write"))
			self.assertTrue(frappe.get_doc("Report", "Monthly Attendance Sheet").is_permitted())
		finally:
			frappe.set_user("Administrator")

	def test_it_role_setup_keeps_report_roles(self):
		from frappe.core.doctype.custom_role.custom_role import get_custom_allowed_roles

		from zk_push import roles

		roles.setup()
		roles.setup()  # every migrate runs it again
		allowed = get_custom_allowed_roles("report", "Monthly Attendance Sheet")
		self.assertIn(roles.IT, allowed)
		self.assertIn("HR Manager", allowed)
		self.assertEqual(len(allowed), len(set(allowed)))
		self.assertEqual(
			frappe.db.count("Custom DocPerm", {"parent": "Attendance", "role": roles.IT, "permlevel": 0}), 1
		)

	def test_allowed_ips(self):
		device_request("cdata")
		self.enable_device(allowed_ips="10.0.0.0/24, 192.0.2.9")
		frappe.local.request_ip = None  # the test uses REMOTE_ADDR
		status, text = device_request("cdata", "POST", "7001\t2026-11-05 08:00:00\t0\t1\n", "203.0.113.5", table="ATTLOG")
		self.assertEqual((status, text), (403, "ERROR: address not allowed"))
		self.assertEqual(frappe.db.count("ZK Punch", {"device": SN}), 0)
		self.assertNotEqual(frappe.db.get_value("ZK Device", SN, "last_ip"), "203.0.113.5")

		status, _text = device_request("cdata", "POST", "7001\t2026-11-05 08:00:00\t0\t1\n", "10.0.0.7", table="ATTLOG")
		self.assertEqual(status, 200)
		self.assertEqual(frappe.db.get_value("ZK Device", SN, "last_ip"), "10.0.0.7")
		self.assertEqual(device_request("getrequest", remote_addr="192.0.2.9")[0], 200)

	def test_enabled_without_addresses_is_refused(self):
		device_request("cdata")
		frappe.db.set_value("ZK Device", SN, "enabled", 1)  # enabled outside the form
		self.assertEqual(device_request("getrequest"), (403, "ERROR: no allowed addresses"))
		device = frappe.get_doc("ZK Device", SN)
		with self.assertRaises(frappe.ValidationError):
			device.save()
		device = frappe.get_doc("ZK Device", SN)  # the failed save left a new "modified" on the object
		device.accept_any_ip = 1
		device.save()
		self.assertEqual(device_request("getrequest")[0], 200)

	def test_oversized_upload_is_refused(self):
		device_request("cdata")
		self.enable_device()
		with patch.object(iclock, "MAX_BODY_BYTES", 20):
			status, _text = device_request("cdata", "POST", "7001\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		self.assertEqual(status, 413)  # not 200: the device keeps the punches and can send them in parts
		self.assertEqual(frappe.db.count("ZK Punch", {"device": SN}), 0)

	def test_late_reply_does_not_reopen_a_failed_command(self):
		device_request("cdata")
		self.enable_device()
		from zk_push import api

		name = api.queue_command(SN, "REBOOT")
		device_request("getrequest")
		frappe.db.set_value("ZK Device Command", name, "status", "Failed")  # e.g. by the daily cleanup
		device_request("devicecmd", "POST", f"ID={name}&Return=0&CMD=REBOOT\n")
		self.assertEqual(frappe.db.get_value("ZK Device Command", name, "status"), "Failed")

	def test_request_log_hides_device_secrets(self):
		device_request("cdata")
		self.enable_device(debug_logging=1)
		body = "USER PIN=5\tName=Ali\tPri=0\tPasswd=1234\tCard=10648000\nFP PIN=5\tFID=0\tTMP=QUJDREVG\n"
		device_request("cdata", "POST", body, table="OPERLOG")
		logged = frappe.get_all(
			"ZK Request Log", filters={"device": SN, "method": "POST"}, pluck="request_body", limit=1
		)[0]
		self.assertIn("Passwd=***\tCard=***", logged)
		self.assertIn("TMP=***", logged)
		self.assertNotIn("10648000", logged)
		self.assertNotIn("1234", logged)

	def test_pin_mapped_while_a_job_ran_is_picked_up(self):
		device_request("cdata")
		self.enable_device()
		device_request("cdata", "POST", "9001\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()
		name = f"{SN}-9001-20261105080000"
		self.assertEqual(frappe.db.get_value("ZK Punch", name, "status"), "Unmatched")
		# Set without the Employee hook, as when the punch was held by a running job at the time.
		frappe.db.set_value("Employee", self.employee, "attendance_device_id", "9001")
		processing.process_pending()
		self.assertEqual(frappe.db.get_value("ZK Punch", name, "status"), "Created")

	def test_device_users_are_stored_and_shown_when_mapping(self):
		from zk_push.zk_push.report.zk_unmatched_users.zk_unmatched_users import execute

		device_request("cdata")
		self.enable_device()
		body = "USER PIN=8003\tName=Esra\tPri=14\tCard=123\nUSER PIN=8004\tName=Khalid\tPri=0\n"
		self.assertEqual(device_request("cdata", "POST", body, table="OPERLOG"), (200, "OK"))
		users = frappe.get_all("ZK Device User", {"device": SN}, ["name", "pin", "user_name", "is_admin"], order_by="pin")
		self.assertEqual(
			[(u.name, u.pin, u.user_name, u.is_admin) for u in users],
			[(f"{SN}-8003", "8003", "Esra", 1), (f"{SN}-8004", "8004", "Khalid", 0)],
		)

		# A rename on the device updates the row; resending the same list changes nothing.
		device_request("cdata", "POST", "USER PIN=8003\tName=Esra A\tPri=14\tCard=123\n", table="OPERLOG")
		self.assertEqual(frappe.db.get_value("ZK Device User", f"{SN}-8003", "user_name"), "Esra A")
		self.assertEqual(frappe.db.count("ZK Device User", {"device": SN}), 2)

		device_request("cdata", "POST", "8003\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()
		rows = [r for r in execute({"device": SN})[1] if r["pin"] == "8003"]
		self.assertEqual(rows[0]["user_name"], "Esra A")

	def test_unanswered_command_fails_after_a_day(self):
		device_request("cdata")
		self.enable_device()
		name = frappe.get_doc({"doctype": "ZK Device Command", "device": SN, "command": "INFO"}).insert().name
		self.assertEqual(device_request("getrequest")[1], f"C:{name}:INFO\n")
		frappe.db.set_value("ZK Device Command", name, "sent_at", frappe.utils.add_days(frappe.utils.now_datetime(), -2))
		processing.cleanup()
		self.assertEqual(frappe.db.get_value("ZK Device Command", name, "status"), "Failed")

	def test_stale_pending_commands_expire(self):
		device_request("cdata")
		self.enable_device()
		door = frappe.get_doc({"doctype": "ZK Device Command", "device": SN, "command": "AC_UNLOCK"}).insert()
		info = frappe.get_doc({"doctype": "ZK Device Command", "device": SN, "command": "INFO"}).insert().name
		an_hour_ago = frappe.utils.add_to_date(frappe.utils.now_datetime(), hours=-1)
		frappe.db.set_value("ZK Device Command", {"name": ("in", (door.name, info))}, "creation", an_hour_ago)
		processing.expire_commands(SN)
		self.assertEqual(frappe.db.get_value("ZK Device Command", door.name, "status"), "Failed")
		self.assertEqual(device_request("getrequest")[1], f"C:{info}:INFO\n")  # a day for the others

	def test_device_passwords_are_for_system_managers(self):
		device_request("cdata")
		frappe.db.set_value("ZK Device", SN, "allowed_ips", "127.0.0.1")
		from zk_push.zk_push.doctype.zk_device_command import zk_device_command

		secret = frappe.get_doc(
			{"doctype": "ZK Device Command", "device": SN, "command": "DATA UPDATE USERINFO PIN=1\tPasswd=1234"}
		).insert()
		info = frappe.get_doc({"doctype": "ZK Device Command", "device": SN, "command": "INFO"}).insert()
		user = self.make_user("zk_push_hr@example.com", "HR Manager")
		self.assertTrue(frappe.has_permission("ZK Device Command", "read", info, user=user))
		self.assertFalse(frappe.has_permission("ZK Device Command", "read", secret, user=user))
		self.assertTrue(frappe.has_permission("ZK Device Command", "read", secret, user="Administrator"))
		condition = zk_device_command.get_permission_query_conditions(user)
		visible = frappe.db.sql_list(
			f"select name from `tabZK Device Command` where device = %s and {condition}", SN
		)
		self.assertEqual(visible, [info.name])
		# The result fields are the device's, not editable.
		info = frappe.get_doc("ZK Device Command", info.name)
		info.response = "forged"
		with self.assertRaises(frappe.ValidationError):
			info.save()

	def test_hr_user_cannot_read_device_users(self):
		# Not even with a filter on the card number, which permlevel does not hide.
		user = self.make_user("zk_push_hr_user@example.com", "HR User")
		self.assertFalse(frappe.has_permission("ZK Device User", "read", user=user))

	def test_device_users_differing_only_in_case(self):
		device_request("cdata")
		self.enable_device()
		body = "USER PIN=ab1\tName=First\tPri=0\nUSER PIN=AB1\tName=Second\tPri=0\n"
		self.assertEqual(device_request("cdata", "POST", body, table="OPERLOG"), (200, "OK"))
		self.assertEqual(frappe.get_all("ZK Device User", {"device": SN}, pluck="user_name"), ["First"])

	def test_lock_timeout_leaves_punch_pending(self):
		device_request("cdata")
		self.enable_device()
		name = f"{SN}-7001-20261105080000"
		busy = frappe.QueryTimeoutError("Lock wait timeout exceeded")
		with patch.object(processing, "_evaluate", side_effect=busy):  # the upload processes it at once
			device_request("cdata", "POST", "7001\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		punch = frappe.db.get_value("ZK Punch", name, ["status", "attempts", "error"], as_dict=True)
		self.assertEqual((punch.status, punch.attempts), ("Pending", 1))
		self.assertIn("Lock wait timeout", punch.error)

		frappe.db.set_value("ZK Punch", name, "attempts", processing.MAX_TRANSIENT_ATTEMPTS - 1)
		with patch.object(processing, "_evaluate", side_effect=busy):
			processing.process_pending()
		self.assertEqual(frappe.db.get_value("ZK Punch", name, "status"), "Error")

	def last_error_log(self, method):
		# Not get_last_doc: loading an Error Log document marks it seen and commits.
		return frappe.get_all(
			"Error Log", {"method": ("like", method)}, ["method", "error"], order_by="creation desc", limit=1
		)[0]

	def make_user(self, email, role):
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "ZK Test", "send_welcome_email": 0, "roles": [{"role": role}]}
			).insert(ignore_permissions=True)
		return email

	def test_device_text_is_escaped(self):
		device_request("cdata")
		device_request("getrequest", INFO="<img src=x onerror=alert(1)>")
		self.assertNotIn("<img", frappe.db.get_value("ZK Device", SN, "device_info"))

	def test_request_log_only_when_debugging_or_failed(self):
		device_request("cdata")
		self.enable_device()
		device_request("getrequest")
		self.assertEqual(frappe.db.count("ZK Request Log", {"device": SN}), 0)

		frappe.db.set_value("ZK Device", SN, "debug_logging", 1)
		device_request("cdata", "POST", "7001\t2026-11-05 10:00:00\t0\t1\n", table="ATTLOG")
		log = frappe.get_last_doc("ZK Request Log", filters={"device": SN})
		self.assertEqual((log.method, log.endpoint, log.response_status, log.punches), ("POST", "cdata", 200, 1))
		self.assertIn("7001", log.request_body)
		self.assertEqual(log.response_body, "OK: 1")

	def test_failed_request_answers_500_and_is_logged(self):
		device_request("cdata")
		self.enable_device()
		# handle() rolls back the whole transaction on failure; here only back to this savepoint, so
		# nothing is committed (the test's data stays in the transaction rolled back at the end).
		frappe.db.savepoint("zk_test_request")
		self.addCleanup(frappe.db.delete, "Error Log", {"method": "ZK Push: /iclock/cdata failed", "error": ("like", "%boom%")})
		rollback = frappe.db.rollback
		with (
			patch.object(frappe.db, "rollback", lambda **kw: rollback(save_point="zk_test_request")),
			patch("zk_push.processing.store_punches", side_effect=Exception("boom")),
		):
			status, text = device_request("cdata", "POST", "7001\t2026-11-05 10:00:00\t0\t1\n", table="ATTLOG")
		self.assertEqual((status, text), (500, "ERROR"))  # not OK: the device keeps the punch and retries
		self.assertEqual(frappe.db.count("ZK Punch", {"device": SN}), 0)
		log = frappe.get_last_doc("ZK Request Log", filters={"device": SN})
		self.assertEqual(log.response_status, 500)
		self.assertIn("boom", log.error)

	def test_map_pin(self):
		device_request("cdata")
		self.enable_device()
		device_request("cdata", "POST", "8002\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()

		with self.assertRaises(frappe.ValidationError):  # employee already has 7001
			processing.map_pin(SN, "8002", self.employee)

		self.assertEqual(processing.map_pin(SN, "8002", self.employee, overwrite=True), 1)
		self.assertEqual(frappe.db.get_value("ZK Punch", f"{SN}-8002-20261105080000", "status"), "Created")

		other = make_employee("zk_push_test2@example.com", company="_Test Company")
		with self.assertRaises(frappe.ValidationError):  # pin already used by first employee
			processing.map_pin(SN, "8002", other)

	def test_map_pins(self):
		device_request("cdata")
		self.enable_device()
		device_request("cdata", "POST", "8003\t2026-11-05 08:00:00\t0\t1\n8004\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()
		other = make_employee("zk_push_test3@example.com", company="_Test Company")

		result = processing.map_pins(
			[
				{"device": SN, "pin": "8003", "employee": other},
				{"device": SN, "pin": "8004", "employee": self.employee},  # already has 7001: not overwritten
				{"device": SN, "pin": "8005", "employee": ""},  # left blank: skipped
			]
		)
		self.assertEqual((result["mapped"], result["punches"]), (1, 1))
		self.assertEqual([e["pin"] for e in result["errors"]], ["8004"])
		self.assertEqual(frappe.db.get_value("Employee", other, "attendance_device_id"), "8003")
		self.assertEqual(frappe.db.get_value("Employee", self.employee, "attendance_device_id"), "7001")

		# One employee for two device users: neither is mapped.
		third = make_employee("zk_push_test4@example.com", company="_Test Company")
		result = processing.map_pins(
			[{"device": SN, "pin": "8004", "employee": third}, {"device": SN, "pin": "8006", "employee": third}]
		)
		self.assertEqual((result["mapped"], len(result["errors"])), (0, 2))

	def test_summary_and_report(self):
		device_request("cdata")
		self.enable_device()
		device_request("cdata", "POST", "7001\t2026-11-05 08:00:00\t0\t1\n9101\t2026-11-05 08:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()

		from zk_push import api
		from zk_push.zk_push.report.zk_unmatched_users.zk_unmatched_users import execute

		summary = api.device_summary(SN)
		self.assertTrue(summary["online"])
		self.assertEqual(summary["counts"], {"Created": 1, "Unmatched": 1})
		self.assertEqual(summary["unmatched_users"], 1)

		_columns, data = execute({"device": SN})
		self.assertEqual([(r.pin, r.punches) for r in data], [("9101", 1)])

	def test_retry_selected_and_skipped(self):
		device_request("cdata")
		self.enable_device(import_from="2026-11-01 00:00:00")
		device_request("cdata", "POST", "7001\t2026-10-01 08:00:00\t0\t1\n", table="ATTLOG")
		processing.process_pending()
		name = f"{SN}-7001-20261001080000"
		self.assertEqual(frappe.db.get_value("ZK Punch", name, "status"), "Skipped")

		frappe.db.set_value("ZK Device", SN, "import_from", None)
		from zk_push import api

		self.assertEqual(api.retry_punches(names=[name]), 1)
		self.assertEqual(frappe.db.get_value("ZK Punch", name, "status"), "Created")
		self.assertEqual(api.retry_punches(names=[name]), 0)  # Created punches are never redone
