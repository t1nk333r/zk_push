# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

app_name = "zk_push"
app_title = "ZK Push"
app_publisher = "Abdulrahman Aloqayli"
app_description = "Receive ZKTeco ADMS (iclock) push attendance directly into ERPNext / HRMS"
app_email = "35288751+t1nk333r@users.noreply.github.com"
app_license = "mit"

required_apps = ["hrms"]

# Serve /iclock/* (the path ZKTeco devices push to) without any nginx rewrite.
page_renderer = ["zk_push.iclock.IclockRenderer"]

# Idempotent; makes sure the composite indexes exist even if the DocType was not re-imported.
after_migrate = [
	"zk_push.zk_push.doctype.zk_punch.zk_punch.on_doctype_update",
	"zk_push.zk_push.doctype.zk_device_user.zk_device_user.on_doctype_update",
	"zk_push.zk_push.doctype.zk_time_card_snapshot.zk_time_card_snapshot.on_doctype_update",
	"zk_push.attendance.setup_fields",
	"zk_push.roles.setup",
	"zk_push.attendance_lock.setup",
]

# Remove the scheduled jobs, which would otherwise keep failing against the dropped tables.
after_install = ["zk_push.attendance.after_install", "zk_push.roles.setup", "zk_push.attendance_lock.setup"]
before_uninstall = "zk_push.install.before_uninstall"

# Attendance Request: fills in the employee's shift (zk_push.attendance.request_shift).
# Attendance: an Absent or One Punch day gets a button that opens a request for it.
doctype_js = {
	"Attendance Request": "public/js/attendance_request.js",
	"Attendance": "public/js/attendance.js",
}

# Commands that set a device user's password are for System Managers and IT only (HR Managers may
# read the other commands).
permission_query_conditions = {
	"ZK Device Command": "zk_push.zk_push.doctype.zk_device_command.zk_device_command.get_permission_query_conditions",
}
has_permission = {
	"ZK Device Command": "zk_push.zk_push.doctype.zk_device_command.zk_device_command.has_permission",
}

doc_events = {
	"Employee": {
		"on_update": "zk_push.processing.on_employee_update",
	},
	"Attendance": {
		"validate": "zk_push.attendance.validate",
		"on_submit": "zk_push.attendance.on_submit",
	},
	# Period lock and manager approval: zk_push.attendance_lock.
	"Attendance Request": {
		# The period lock first: a request in a closed period is refused for that, not for what it lacks.
		"validate": [
			"zk_push.attendance_lock.validate_request",
			"zk_push.attendance.prepare_request",
			"zk_push.attendance.validate_justification",
		],
		"before_cancel": "zk_push.attendance_lock.check_lock",
		"on_trash": "zk_push.attendance_lock.check_lock",
		"on_update": "zk_push.attendance_lock.on_request_update",
		"on_submit": ["zk_push.attendance.on_attendance_request_submit", "zk_push.attendance_lock.on_request_submit"],
		"on_cancel": ["zk_push.attendance.on_attendance_request_cancel", "zk_push.attendance_lock.on_request_cancel"],
	},
	"Leave Application": {
		"on_submit": "zk_push.attendance.on_leave_application_submit",
	},
}

# Safety net: pick up punches whose background job was lost (e.g. worker restart).
scheduler_events = {
	"cron": {
		"*/5 * * * *": ["zk_push.processing.enqueue_processing", "zk_push.processing.expire_commands"],
	},
	"hourly": ["zk_push.attendance.flag_half_day_leave", "zk_push.attendance_lock.run"],
	"daily": ["zk_push.processing.cleanup"],
}
