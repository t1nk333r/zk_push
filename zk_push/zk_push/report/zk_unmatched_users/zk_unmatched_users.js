// Copyright (c) 2026 Abdulrahman Aloqayli
// SPDX-License-Identifier: MIT
frappe.query_reports["ZK Unmatched Users"] = {
	filters: [
		{ fieldname: "device", label: __("Device"), fieldtype: "Link", options: "ZK Device" },
		{
			fieldname: "from_date",
			label: __("Punched Since"),
			fieldtype: "Date",
			description: __("Hide users who left long ago"),
		},
	],
	formatter(value, row, column, data, default_formatter) {
		if (column.fieldname === "action" && data && data.pin) {
			return `<button class="btn btn-xs btn-primary zk-map-pin" data-device="${frappe.utils.escape_html(
				data.device
			)}" data-pin="${frappe.utils.escape_html(data.pin)}" data-name="${frappe.utils.escape_html(
				data.user_name || ""
			)}">${__("Map")}</button>`;
		}
		if (column.fieldname === "pin" && data && data.pin) {
			const url = `/app/zk-punch?device=${encodeURIComponent(data.device)}&pin=${encodeURIComponent(data.pin)}`;
			return `<a href="${url}">${frappe.utils.escape_html(data.pin)}</a>`;
		}
		return default_formatter(value, row, column, data);
	},
	// Tick rows for Selected -> Export / Map.
	get_datatable_options(options) {
		return Object.assign(options, { checkboxColumn: true });
	},
	onload(report) {
		report.page.add_inner_button(__("All Punches"), () => frappe.set_route("List", "ZK Punch"));
		report.page.add_inner_button(__("Export"), () => zk_export_selected(report), __("Selected"));
		report.page.add_inner_button(__("Map"), () => zk_map_selected(report), __("Selected"));
		$(report.page.wrapper)
			.off("click", ".zk-map-pin")
			.on("click", ".zk-map-pin", (e) => {
				const { device, pin, name } = e.currentTarget.dataset;
				const dialog = new frappe.ui.Dialog({
					title: name
						? __("Map device user {0} ({1}) to an employee", [pin, name])
						: __("Map device user {0} to an employee", [pin]),
					fields: [
						{
							fieldname: "employee",
							fieldtype: "Link",
							options: "Employee",
							label: __("Employee"),
							reqd: 1,
							// The name typed on the device, usually part of the employee's name.
							description: name ? __("Name on the device: {0}", [name]) : "",
						},
						{
							fieldname: "overwrite",
							fieldtype: "Check",
							label: __("Overwrite the employee's existing Attendance Device ID"),
						},
					],
					primary_action_label: __("Map and Process Punches"),
					primary_action(values) {
						frappe.call({
							method: "zk_push.api.map_pin",
							args: { device, pin, employee: values.employee, overwrite: values.overwrite ? 1 : 0 },
							freeze: true,
							callback(r) {
								dialog.hide();
								frappe.show_alert({
									message: __("Mapped. {0} punches queued for processing.", [r.message || 0]),
									indicator: "green",
								});
								setTimeout(() => report.refresh(), 3000);
							},
						});
					},
				});
				dialog.show();
			});
	},
};

// zk_checked_indexes and zk_export_selected are the same in ZK Time Card and ZK Unmatched Users: keep
// them in step (report scripts load as globals).
// The rows ticked in the report, as indexes into report.data.
function zk_checked_indexes(report) {
	return (report.datatable?.rowmanager.getCheckedRows() || [])
		.map(Number)
		.filter((i) => Number.isInteger(i) && report.data[i]);
}

// The desk's Export, limited to the ticked rows (export_query's visible_idx).
function zk_export_selected(report) {
	const visible_idx = zk_checked_indexes(report);
	if (!visible_idx.length) {
		frappe.msgprint(__("Tick the rows to export first."));
		return;
	}
	const dialog = frappe.report_utils.get_export_dialog(
		__(report.report_name),
		[],
		({ file_format, export_in_background, csv_delimiter, csv_quoting }) => {
			report.make_access_log("Export", file_format);
			const filters = report.get_filter_values(true);
			const args = {
				cmd: "frappe.desk.query_report.export_query",
				report_name: report.report_name,
				custom_columns: [],
				file_format_type: file_format,
				filters,
				applied_filters: report.get_applied_filters(filters),
				visible_idx,
				csv_delimiter,
				csv_quoting,
				export_in_background,
			};
			if (export_in_background) frappe.call({ method: args.cmd, args });
			else open_url_post(frappe.request.url, args);
			dialog.hide();
		}
	);
	dialog.show();
}

// Map every ticked device user in one dialog; employees whose name matches the device's are filled in.
function zk_map_selected(report) {
	const rows = zk_checked_indexes(report).map((i) => report.data[i]).filter((r) => r.pin);
	if (!rows.length) {
		frappe.msgprint(__("Tick the device users to map first."));
		return;
	}
	frappe.call({
		method: "zk_push.api.suggest_employees",
		args: { names: rows.map((r) => r.user_name || "") },
		callback(r) {
			const suggested = r.message || {};
			const key = (name) => (name || "").split(/\s+/).filter(Boolean).join(" ").toLowerCase();
			const dialog = new frappe.ui.Dialog({
				title: __("Map {0} device users to employees", [rows.length]),
				size: "large",
				fields: [
					{
						fieldname: "mappings",
						fieldtype: "Table",
						label: __("Device Users"),
						cannot_add_rows: true,
						in_place_edit: true,
						data: rows.map((row) => ({
							device: row.device,
							pin: row.pin,
							user_name: row.user_name || "",
							employee: suggested[key(row.user_name)] || "",
						})),
						fields: [
							{ fieldname: "device", fieldtype: "Data", label: __("Device"), read_only: 1, in_list_view: 1 },
							{ fieldname: "pin", fieldtype: "Data", label: __("Device User ID"), read_only: 1, in_list_view: 1 },
							{ fieldname: "user_name", fieldtype: "Data", label: __("Name on Device"), read_only: 1, in_list_view: 1 },
							{ fieldname: "employee", fieldtype: "Link", options: "Employee", label: __("Employee"), in_list_view: 1 },
						],
						description: __("Rows left without an Employee are skipped."),
					},
					{
						fieldname: "overwrite",
						fieldtype: "Check",
						label: __("Overwrite the employees' existing Attendance Device ID"),
					},
				],
				primary_action_label: __("Map and Process Punches"),
				primary_action(values) {
					const mappings = (values.mappings || [])
						.filter((m) => m.employee)
						.map(({ device, pin, employee }) => ({ device, pin, employee }));
					if (!mappings.length) {
						frappe.msgprint(__("Pick an Employee for at least one device user."));
						return;
					}
					frappe.call({
						method: "zk_push.api.map_pins",
						args: { mappings, overwrite: values.overwrite ? 1 : 0 },
						freeze: true,
						callback(res) {
							dialog.hide();
							const { mapped = 0, punches = 0, errors = [] } = res.message || {};
							const done = __("Mapped {0} device users. {1} punches queued for processing.", [mapped, punches]);
							if (errors.length) {
								const list = errors
									.map((e) => `<li>${frappe.utils.escape_html(`${e.pin} → ${e.employee}: ${e.error}`)}</li>`)
									.join("");
								frappe.msgprint({
									title: __("Some device users were not mapped"),
									indicator: "orange",
									message: `${frappe.utils.escape_html(done)}<ul>${list}</ul>`,
								});
							} else {
								frappe.show_alert({ message: done, indicator: "green" });
							}
							setTimeout(() => report.refresh(), 3000);
						},
					});
				},
			});
			dialog.show();
		},
	});
}
