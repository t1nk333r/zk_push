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
# Edits Attendance Requests in a closed attendance period and closes / reopens periods (attendance_lock).
PERIOD_MANAGER = "Attendance Period Manager"
# What only System Managers could do: custom device commands, device user passwords.
ADMIN_ROLES = ("System Manager", IT)
MANAGER_ROLES = ("System Manager", "HR Manager", IT)
# May change a closed attendance period, and decide the justifications sent to HR.
LOCK_ROLES = ("System Manager", "HR Manager", PERIOD_MANAGER, IT)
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
# Whose read to copy for those: ERPNext gives Designation only to HR User (and Company not to HR Manager).
LOOKUP_SOURCES = (*SOURCE_ROLES, "HR User")
ATTENDANCE_REPORTS = (
	"Monthly Attendance Sheet",
	"Shift Attendance",
	"Employees working on a holiday",
	"Employee Leave Balance",
	"Employee Leave Balance Summary",
)
# The Attendance Period Manager may decide justifications (as HR Manager does) and look at what
# they cover; nothing else in HRMS. Shift Type: the ZK Time Card links to it, and Frappe's report
# runner refuses a report whose linked doctypes the user cannot read. Attendance write and cancel:
# cancelling an approved request cancels its Attendance as the same user.
PERIOD_MANAGER_GRANTS = {
	"Attendance Request": (("HR Manager",), rights),
	"Attendance": (("HR Manager",), (*LOOKUP_RIGHTS, "write", "cancel")),
	"Employee": (("HR Manager",), LOOKUP_RIGHTS),
	"Shift Type": (("HR Manager",), LOOKUP_RIGHTS),
	**{doctype: (LOOKUP_SOURCES, LOOKUP_RIGHTS) for doctype in LOOKUP_DOCTYPES},
}
PERIOD_MANAGER_REPORTS = ("Monthly Attendance Sheet",)


def is_admin(user: str | None = None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(set(ADMIN_ROLES) & set(frappe.get_roles(user)))


def can_change_closed_period(user: str | None = None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(set(LOCK_ROLES) & set(frappe.get_roles(user)))


def setup():
	for role in (IT, PERIOD_MANAGER):
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)
	for doctype in ATTENDANCE_DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			_grant(doctype, rights)
	for doctype in LOOKUP_DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			_grant(doctype, LOOKUP_RIGHTS, sources=LOOKUP_SOURCES)
	for report in ATTENDANCE_REPORTS:
		if frappe.db.exists("Report", report):
			_allow_report(report)
	for doctype, (sources, allowed) in PERIOD_MANAGER_GRANTS.items():
		if frappe.db.exists("DocType", doctype):
			_grant(doctype, allowed, role=PERIOD_MANAGER, sources=sources)
	for report in PERIOD_MANAGER_REPORTS:
		if frappe.db.exists("Report", report):
			_allow_report(report, role=PERIOD_MANAGER)
	# A workspace edited on the site is not re-imported from the app, so its JSON roles would not arrive.
	workspace = frappe.get_doc("Workspace", "ZK Push") if frappe.db.exists("Workspace", "ZK Push") else None
	missing = [r for r in (IT, PERIOD_MANAGER) if workspace and workspace.roles and r not in {x.role for x in workspace.roles}]
	if missing:
		for role in missing:
			workspace.append("roles", {"role": role})
		workspace.save(ignore_permissions=True)


def _grant(doctype: str, allowed: tuple, role: str = IT, sources: tuple = SOURCE_ROLES):
	"""`role` gets the union of `sources`' rights on each permission level, limited to `allowed`."""
	setup_custom_perms(doctype)  # the first custom rule copies the standard ones, as the desk does
	rows = frappe.get_all(
		"Custom DocPerm",
		filters={"parent": doctype, "role": ("in", sources), "if_owner": 0},
		fields=["permlevel", *rights],
	)
	levels = {}
	for row in rows:
		level = levels.setdefault(row.permlevel, dict.fromkeys(rights, 0))
		for right in allowed:
			level[right] = 1 if (level[right] or row[right]) else 0
	for permlevel, values in levels.items():
		name = frappe.db.get_value("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": permlevel, "if_owner": 0})
		if name:
			frappe.db.set_value("Custom DocPerm", name, values, update_modified=False)
		else:
			frappe.get_doc(
				{
					"doctype": "Custom DocPerm",
					"parent": doctype,
					"parenttype": "DocType",
					"parentfield": "permissions",
					"role": role,
					"permlevel": permlevel,
					**values,
				}
			).insert(ignore_permissions=True)
	frappe.clear_cache(doctype=doctype)


def _allow_report(report: str, role: str = IT):
	"""Add `role` to the report's roles. A Custom Role replaces the report's own roles, so keep those."""
	name = frappe.db.get_value("Custom Role", {"report": report})
	doc = frappe.get_doc("Custom Role", name) if name else frappe.new_doc("Custom Role")
	if not name:
		doc.report = report
		doc.ref_doctype = frappe.db.get_value("Report", report, "ref_doctype")
		# Report JSONs are imported without link checks, so they can name roles this site lacks; saving
		# those in a Custom Role would fail the migrate.
		for existing in frappe.get_all("Has Role", filters={"parent": report, "parenttype": "Report"}, pluck="role"):
			if frappe.db.exists("Role", existing):
				doc.append("roles", {"role": existing})
	if role not in {r.role for r in doc.roles}:
		doc.append("roles", {"role": role})
		doc.save(ignore_permissions=True)


def remove():
	"""Before uninstall: take IT and the Attendance Period Manager off what setup() gave them. The roles
	stay, with their users."""
	doctypes = ATTENDANCE_DOCTYPES + LOOKUP_DOCTYPES
	frappe.db.delete("Custom DocPerm", {"role": ("in", (IT, PERIOD_MANAGER)), "parent": ("in", doctypes)})
	for name in frappe.get_all("Custom Role", filters={"report": ("in", ATTENDANCE_REPORTS)}, pluck="name"):
		frappe.db.delete("Has Role", {"parent": name, "parenttype": "Custom Role", "role": ("in", (IT, PERIOD_MANAGER))})
	frappe.clear_cache()
