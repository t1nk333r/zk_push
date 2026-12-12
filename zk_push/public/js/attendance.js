// Copyright (c) 2026 Abdulrahman Aloqayli
// SPDX-License-Identifier: MIT
// An Absent or One Punch day gets "Request Attendance": it opens the request already sent for that
// day, or a new one for it (HRMS refuses a second request overlapping an open one).
frappe.ui.form.on("Attendance", {
	refresh(frm) {
		const doc = frm.doc;
		const needs_request = doc.status === "Absent" || doc.zk_one_punch;
		if (doc.docstatus !== 1 || !needs_request || doc.attendance_request) return;
		if (!frappe.model.can_create("Attendance Request")) return;
		frm.add_custom_button(__("Request Attendance"), () => open_request(frm)).addClass("btn-primary");
	},
});

function open_request(frm) {
	const doc = frm.doc;
	frappe.db
		.get_list("Attendance Request", {
			filters: {
				employee: doc.employee,
				from_date: ["<=", doc.attendance_date],
				to_date: [">=", doc.attendance_date],
				docstatus: ["<", 2],
			},
			fields: ["name"],
			limit: 1,
		})
		.then((open) => {
			if (open.length) {
				frappe.show_alert({ message: __("A request for this day already exists"), indicator: "blue" });
				frappe.set_route("Form", "Attendance Request", open[0].name);
				return;
			}
			frappe.new_doc("Attendance Request", {
				employee: doc.employee,
				company: doc.company,
				from_date: doc.attendance_date,
				to_date: doc.attendance_date,
				shift: doc.shift,
				// A missed punch or an absence while at work: On Duty makes the day Present (HRMS's first
				// option, Work From Home, would mark it Work From Home). The employee can change it.
				reason: "On Duty",
			});
		});
}
