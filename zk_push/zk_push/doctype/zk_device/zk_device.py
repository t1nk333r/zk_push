# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

import frappe
from frappe import _
from frappe.model.document import Document

from zk_push import protocol, timezones

# Written by the device exchange with update_modified=False, so Frappe's "document was modified"
# check never fires. Always keep the stored values, so saving a form opened earlier cannot roll
# them back (an old att_stamp makes the device resend its log).
SERVER_FIELDS = ("last_seen", "last_ip", "push_version", "device_info", "att_stamp", "agent_error", "agent_error_at")


class ZKDevice(Document):
	def validate(self):
		self.serial_no = (self.serial_no or "").strip()
		if not protocol.is_valid_sn(self.serial_no):
			frappe.throw(_("Serial Number must be 6-32 letters or digits."))
		if not self.is_new():
			self.update(frappe.db.get_value("ZK Device", self.name, SERVER_FIELDS, as_dict=True) or {})
		if not self.device_name:
			self.device_name = self.serial_no
		self.time_zone = timezones.check(self.time_zone)
		if self.enabled:
			self.auto_registered = 0
			if not protocol.has_allowed_ips(self.allowed_ips) and not self.accept_any_ip:
				frappe.throw(
					_(
						"Fill in Allowed IP Addresses, or tick Accept from any address: the serial number alone "
						"is no password."
					)
				)

	def on_update(self):
		if self.has_value_changed("allowed_ips") or self.has_value_changed("accept_any_ip"):
			# A password or card number queued for the old addresses must not go to whoever polls from the
			# new ones (HR Managers may change the addresses, but not queue these commands).
			from zk_push.zk_push.doctype.zk_device_command.zk_device_command import CREDENTIAL_RE

			for name, command in frappe.get_all(
				"ZK Device Command", filters={"device": self.name, "status": "Pending"}, fields=["name", "command"],
				as_list=True,
			):  # fmt: skip
				if CREDENTIAL_RE.search(command or ""):
					frappe.db.set_value("ZK Device Command", name, {"status": "Failed",
						"response": "Not sent: the device's allowed addresses changed. Queue it again."})  # fmt: skip
