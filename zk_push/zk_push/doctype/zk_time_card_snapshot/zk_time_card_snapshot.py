# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

import frappe
from frappe.model.document import Document


class ZKTimeCardSnapshot(Document):
	pass


def on_doctype_update():
	frappe.db.add_index("ZK Time Card Snapshot", ["employee", "period_to"])
