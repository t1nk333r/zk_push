// Copyright (c) 2026 Abdulrahman Aloqayli
// SPDX-License-Identifier: MIT
// The desk does not send filters that are 0 or unticked; the server reads a missing number as 0.
frappe.query_reports["ZK Time Card"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.month_start(),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.get_today(),
			on_change: zk_fill_salary,
		},
		{ fieldname: "employee", label: __("Employee"), fieldtype: "Link", options: "Employee", on_change: zk_fill_salary },
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company" },
		{ fieldname: "overtime_after", label: __("OT Starts After (min)"), fieldtype: "Int", default: 60 },
		{ fieldname: "missing_punch", label: __("Missing Punch Counts As (min)"), fieldtype: "Int", default: 60 },
		{ fieldname: "in_minutes", label: __("Show Durations in Minutes"), fieldtype: "Check" },
		{
			fieldname: "not_marked",
			label: __("Count Days Not Marked (Absent, holidays from the employee's Holiday List)"),
			fieldtype: "Check",
			default: 1,
		},
		{
			fieldname: "monthly_salary",
			label: __("Monthly Salary (basic + allowances)"),
			fieldtype: "Currency",
			description: __("Filled in from the employee's Salary Structure when there is one; you can change it."),
			depends_on: "employee",
		},
		{
			fieldname: "gosi_wage",
			label: __("GOSI Wage: basic + housing (blank: the salary)"),
			fieldtype: "Currency",
			depends_on: "monthly_salary",
		},
		{
			fieldname: "gosi_percent",
			label: __("GOSI Share % (9.75 / 10.75 for new since Jul 2024 / 0 non-Saudi)"),
			fieldtype: "Float",
			default: 9.75,
			depends_on: "monthly_salary",
		},
		{
			fieldname: "hours_per_day",
			label: __("Hours per Day (for the hourly rate)"),
			fieldtype: "Float",
			default: 8,
			depends_on: "monthly_salary",
		},
		{
			fieldname: "deduct_late_early",
			label: __("Deduct Late / Early Minutes"),
			fieldtype: "Check",
			default: 1,
			depends_on: "monthly_salary",
		},
		{
			fieldname: "pay_overtime",
			label: __("Pay OT (Labor Law: hourly wage + 50% of basic)"),
			fieldtype: "Check",
			depends_on: "monthly_salary",
		},
		{
			fieldname: "basic_salary",
			label: __("Basic Salary for OT (blank: the salary)"),
			fieldtype: "Currency",
			depends_on: "pay_overtime",
		},
	],
	// Tick rows for Selected -> Export / Excel Time Card.
	get_datatable_options(options) {
		return Object.assign(options, { checkboxColumn: true });
	},
	onload(report) {
		const excel = (employees) =>
			// Same filters as on screen; one sheet per employee, ready to print.
			open_url_post("/api/method/zk_push.zk_push.report.zk_time_card.time_card_excel.download", {
				filters: JSON.stringify(report.get_filter_values()),
				...(employees ? { employees: JSON.stringify(employees) } : {}),
			});
		report.page.add_inner_button(__("Excel Time Card"), () => excel());
		report.page.add_inner_button(__("Export"), () => zk_export_selected(report), __("Selected"));
		report.page.add_inner_button(
			__("Excel Time Card"),
			() => {
				// The whole period of each employee with a ticked row.
				const employees = [...new Set(zk_checked_indexes(report).map((i) => report.data[i].employee))];
				if (employees.length) excel(employees);
				else frappe.msgprint(__("Tick a row of each employee to include first."));
			},
			__("Selected")
		);
	},
	formatter(value, row, column, data, default_formatter) {
		// Days flagged for review (one punch, short hours, no shift): status and notice in orange. A day an
		// approved Attendance Request corrected only shows its justification.
		if (["status", "notice"].includes(column.fieldname) && data && (data.review ?? data.notice)) {
			const text = frappe.utils.escape_html(data[column.fieldname] || "");
			const mark = column.fieldname === "status" ? " ⚠" : "";
			return `<span style="color: var(--orange-600); font-weight: 600">${text}${mark}</span>`;
		}
		// The notice can hold an employee's Explanation: always text, never HTML.
		if (column.fieldname === "notice") return frappe.utils.escape_html(value || "");
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "actual_attended" && data && data.actual_attended) return `<b>${value}</b>`;
		if (["late", "early"].includes(column.fieldname) && data && data[column.fieldname]) {
			return `<span style="color: var(--red-500)">${value}</span>`;
		}
		return value;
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

const ZK_SALARY_FIELDS = ["monthly_salary", "basic_salary", "gosi_wage"];

// The pay estimate's salary fields from the employee's Salary Structure Assignment (on To Date). A value
// the user typed stays; one filled in here for another employee or date is replaced, or cleared when
// this employee has none.
function zk_fill_salary(report) {
	const employee = report.get_filter_value("employee");
	const on_date = report.get_filter_value("to_date");
	const request = (report.zk_salary_request = (report.zk_salary_request || 0) + 1);
	const lookup = employee && on_date
		? frappe.xcall("zk_push.zk_push.report.zk_time_card.zk_time_card.salary_from_structure", { employee, on_date })
		: Promise.resolve({});
	lookup
		.catch(() => ({}))
		.then((salary) => {
			if (request !== report.zk_salary_request) return;  // a newer change is on its way
			salary = salary || {};
			const filled = (report.zk_salary_filled = report.zk_salary_filled || {});
			const updates = [];
			report._no_refresh = true;  // set them without a refresh each, then refresh once
			for (const field of ZK_SALARY_FIELDS) {
				const current = report.get_filter_value(field) || "";
				const value = salary[field] || "";
				if (current && current !== filled[field]) continue;  // typed by the user
				filled[field] = value;
				if (current !== value) updates.push(report.set_filter_value(field, value));
			}
			return Promise.all(updates).finally(() => {
				report._no_refresh = false;
				if (salary.assignment && updates.length) {
					frappe.show_alert({ message: __("Salary filled in from {0}", [salary.assignment]), indicator: "green" });
				}
				report.refresh();
			});
		});
}
