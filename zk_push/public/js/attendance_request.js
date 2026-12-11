// Copyright (c) 2026 Abdulrahman Aloqayli
// SPDX-License-Identifier: MIT
// An employee with one shift gets it filled in; with several they pick. The server does the same on
// save (zk_push.attendance.prepare_request).
frappe.ui.form.on("Attendance Request", {
	// The form object is reused for the next request opened: forget what was filled in for this one.
	onload(frm) {
		frm.zk_filled_shift = null;
	},
	employee: fill_shift,
	from_date: fill_shift,
	to_date: fill_shift,
});

function fill_shift(frm) {
	const doc = frm.doc;
	// Leave a shift the user picked; replace one filled in here for other dates or another employee.
	if (doc.docstatus !== 0 || (doc.shift && doc.shift !== frm.zk_filled_shift)) return;
	if (!doc.employee || !doc.from_date) return;
	frappe
		.call("zk_push.attendance.request_shift", {
			employee: doc.employee,
			from_date: doc.from_date,
			to_date: doc.to_date || doc.from_date,
		})
		.then((r) => {
			if (frm.doc.shift && frm.doc.shift !== frm.zk_filled_shift) return;
			frm.zk_filled_shift = r.message || null;
			frm.set_value("shift", r.message || "");
		});
}
