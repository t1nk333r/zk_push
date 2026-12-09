# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

import frappe
from frappe import _
from frappe.model.document import Document

from zk_push import attendance_lock, timezones


class ZKPushSettings(Document):
	def validate(self):
		self.device_time_zone = timezones.check(self.device_time_zone)
		if (self.repeat_punch_seconds or 0) < 0:
			frappe.throw(_("Ignore Repeat Punches Within cannot be negative."))
		if not 1 <= (self.period_end_day or 0) <= 28:
			frappe.throw(_("Period End Day must be 1 to 28, so every month has it."))
		if not 1 <= (self.lock_after_days or 0) <= 27:
			frappe.throw(_("Lock After must be 1 to 27 days: a period cannot close before its last day is over."))
		if self.locked_through and self.has_value_changed("period_end_day"):
			# The saved time cards cover the old periods; new periods would overlap them.
			frappe.throw(
				_("Periods are closed through {0}. Reopen them first (Change Locked Through, leave the date empty), then change Period End Day.").format(
					frappe.format(self.locked_through, "Date")
				)
			)

	def on_update(self):
		if self.has_value_changed("approval_workflow"):
			attendance_lock.setup_workflow(bool(self.approval_workflow))
