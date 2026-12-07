# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

"""The IT role: what System Manager and HR Manager may do in the attendance backend, for whoever has it.

zk_push's own doctypes, reports and pages list IT next to those roles in their JSON; the code checks
use ADMIN_ROLES / MANAGER_ROLES. For the HRMS and ERPNext doctypes attendance depends on, setup()
(run on every migrate) gives IT, on each permission level, every right System Manager or HR Manager
has there, so it keeps up when HRMS changes those roles' rights. Those doctypes then use Custom
DocPerm, as when someone edits them in the Role Permission Manager (HRMS already does this for most).
"""

import frappe
from frappe.permissions import rights, setup_custom_perms

IT = "IT"
# What only System Managers could do: custom device commands, device user passwords, app upgrades.
ADMIN_ROLES = ("System Manager", IT)
MANAGER_ROLES = ("System Manager", "HR Manager", IT)
SOURCE_ROLES = ("System Manager", "HR Manager")

# Attendance and what feeds it: employees and their Attendance Device ID, checkins, shifts, leave,
# holidays, and the justifications (Attendance Request, Leave Application).
ATTENDANCE_DOCTYPES = (
	"Employee",
	"Employee Checkin",
	"Attendance",
	"Attendance Request",
	"Employee Attendance Tool",
	"Shift Type",
	"Shift Assignment",
	"Shift Request",
	"Shift Location",
	"Leave Application",
	"Leave Allocation",
	"Leave Type",
	"Leave Period",
	"Holiday List",
	"HR Settings",
)
# Looked up from those forms (link fields, filters): read only, not System Manager's full rights.
LOOKUP_DOCTYPES = ("Company", "Branch", "Department", "Designation", "Employment Type", "Employee Grade")
LOOKUP_RIGHTS = ("select", "read", "report")
ATTENDANCE_REPORTS = (
	"Monthly Attendance Sheet",
	"Shift Attendance",
	"Employees working on a holiday",
	"Employee Leave Balance",
	"Employee Leave Balance Summary",
)


def is_admin(user: str | None = None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(set(ADMIN_ROLES) & set(frappe.get_roles(user)))


def setup():
	if not frappe.db.exists("Role", IT):
		frappe.get_doc({"doctype": "Role", "role_name": IT, "desk_access": 1}).insert(ignore_permissions=True)
	for doctype in ATTENDANCE_DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			_grant(doctype, rights)
	for doctype in LOOKUP_DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			_grant(doctype, LOOKUP_RIGHTS)
	for report in ATTENDANCE_REPORTS:
		if frappe.db.exists("Report", report):
			_allow_report(report)
	# A workspace edited on the site is not re-imported from the app, so its JSON roles would not arrive.
	workspace = frappe.get_doc("Workspace", "ZK Push") if frappe.db.exists("Workspace", "ZK Push") else None
	if workspace and workspace.roles and IT not in {r.role for r in workspace.roles}:
		workspace.append("roles", {"role": IT})
		workspace.save(ignore_permissions=True)


def _grant(doctype: str, allowed: tuple):
	"""IT gets the union of SOURCE_ROLES' rights on each permission level, limited to `allowed`."""
	setup_custom_perms(doctype)  # the first custom rule copies the standard ones, as the desk does
	rows = frappe.get_all(
		"Custom DocPerm",
		filters={"parent": doctype, "role": ("in", SOURCE_ROLES), "if_owner": 0},
		fields=["permlevel", *rights],
	)
	levels = {}
	for row in rows:
		level = levels.setdefault(row.permlevel, dict.fromkeys(rights, 0))
		for right in allowed:
			level[right] = 1 if (level[right] or row[right]) else 0
	for permlevel, values in levels.items():
		name = frappe.db.get_value("Custom DocPerm", {"parent": doctype, "role": IT, "permlevel": permlevel, "if_owner": 0})
		if name:
			frappe.db.set_value("Custom DocPerm", name, values, update_modified=False)
		else:
			frappe.get_doc(
				{
					"doctype": "Custom DocPerm",
					"parent": doctype,
					"parenttype": "DocType",
					"parentfield": "permissions",
					"role": IT,
					"permlevel": permlevel,
					**values,
				}
			).insert(ignore_permissions=True)
	frappe.clear_cache(doctype=doctype)


def _allow_report(report: str):
	"""Add IT to the report's roles. A Custom Role replaces the report's own roles, so keep those."""
	name = frappe.db.get_value("Custom Role", {"report": report})
	doc = frappe.get_doc("Custom Role", name) if name else frappe.new_doc("Custom Role")
	if not name:
		doc.report = report
		doc.ref_doctype = frappe.db.get_value("Report", report, "ref_doctype")
		for role in frappe.get_all("Has Role", filters={"parent": report, "parenttype": "Report"}, pluck="role"):
			doc.append("roles", {"role": role})
	if IT not in {r.role for r in doc.roles}:
		doc.append("roles", {"role": IT})
		doc.save(ignore_permissions=True)


def remove():
	"""Before uninstall: take IT off what setup() gave it. The role stays, with its users."""
	frappe.db.delete("Custom DocPerm", {"role": IT, "parent": ("in", ATTENDANCE_DOCTYPES + LOOKUP_DOCTYPES)})
	for name in frappe.get_all("Custom Role", filters={"report": ("in", ATTENDANCE_REPORTS)}, pluck="name"):
		frappe.db.delete("Has Role", {"parent": name, "parenttype": "Custom Role", "role": IT})
	frappe.clear_cache()
