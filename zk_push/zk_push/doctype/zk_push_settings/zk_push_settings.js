// Copyright (c) 2026 Abdulrahman Aloqayli
// SPDX-License-Identifier: MIT
frappe.ui.form.on("ZK Push Settings", {
	refresh(frm) {
		// The time zone names Frappe knows, as the field's choices (as in System Settings).
		frappe
			.xcall("zk_push.timezones.names")
			.then((names) => frm.set_df_property("device_time_zone", "options", names));

		// The roles zk_push.attendance_lock.set_locked_through allows (roles.LOCK_ROLES).
		const lock_roles = ["System Manager", "HR Manager", "Attendance Period Manager", "IT"];
		if (frm.doc.lock_enabled && frappe.user.has_role(lock_roles)) {
			frm.add_custom_button(__("Change Locked Through"), () => change_locked_through(frm));
		}
	},
});

function change_locked_through(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Change Locked Through"),
		fields: [
			{
				fieldname: "date",
				fieldtype: "Date",
				label: __("Locked Through"),
				default: frm.doc.locked_through,
				description: __(
					"A period end (day {0} of the month). A later date closes the periods up to it: their justifications go to HR and their time cards are saved. An earlier date, or blank, reopens the periods after it: their saved time cards are deleted.",
					[frm.doc.period_end_day]
				),
			},
		],
		primary_action_label: __("Save"),
		primary_action({ date }) {
			frappe
				.xcall("zk_push.attendance_lock.set_locked_through", { date: date || null })
				.then(() => {
					dialog.hide();
					frm.reload_doc();
				});
		},
	});
	dialog.show();
}
