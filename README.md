# ZK Push

ZK Push is a Frappe app that receives attendance from ZKTeco devices straight into ERPNext / HRMS.
It uses the device's built-in ADMS ("Cloud Server") push protocol.

The device connects out to ERPNext, so you open no ports at the office and need no PC, Raspberry Pi,
ZKBio Time or Windows server. One site can take any number of devices and branches.

```
[ZKTeco device] --HTTP(S)--> [ERPNext /iclock/*] --> ZK Punch --> Employee Checkin
```

Tested on Frappe 15.126, ERPNext 15.93 and HRMS 15.54 with a ZKTeco MB20-VL (ZMM510_TFT, firmware
Ver 6.60). The app needs HRMS.

For HR staff, managers and employees there are photo guides, in English and Arabic (PDF and
PowerPoint next to them): the ZK Push attendance screens
([English](docs/guide/attendance-guide.en.md), [Arabic](docs/guide/attendance-guide.ar.md)) and the
Frappe HR mobile app at `/hrms` ([English](docs/hr-guide/frappe-hr-guide.en.md),
[Arabic](docs/hr-guide/frappe-hr-guide.ar.md)).

## Contents

- [What it does](#what-it-does)
- [Install](#install)
- [Update](#update)
- [Migrate](#migrate)
- [Reinstall](#reinstall)
- [Uninstall](#uninstall)
- [Move to another server](#move-to-another-server)
- [Set up the device](#set-up-the-device)
- [Map employees](#map-employees)
- [Devices that cannot push (pull mode)](#devices-that-cannot-push-pull-mode)
- [Daily attendance](#daily-attendance)
- [ZK Time Card report](#zk-time-card-report)
- [Reference](#reference)
- [Troubleshooting](#troubleshooting)
- [Security](#security)
- [Development](#development)

## What it does

- A new device registers itself as disabled. The site accepts nothing from it until you tick
  **Enabled**.
- Retries and re-uploads never make a second checkin. A history of 12,000+ punches becomes Employee
  Checkins in about a minute.
- Punches from device users with no matching employee wait as *Unmatched*, and go through as soon as
  you set that employee's Attendance Device ID.
- The device and punch forms show what happened and why, and **ZK Request Log** keeps each raw
  exchange for 7 days.
- You can send device commands (re-upload punches, reboot, users, fingerprints, open door) from the
  ZK Device form.
- The **ZK Time Card** report lays out Attendance like the ZKTeco Time Card, with an optional
  monthly pay estimate.

## Install

For a full rollout (test site, then production, then the ESP32 agent), follow
[deploy/DEPLOYMENT-WORKBOOK.md](deploy/DEPLOYMENT-WORKBOOK.md).

### 1. Add the app

On a bench:

```bash
cd ~/frappe-bench
bench get-app https://github.com/t1nk333r/zk_push          # add --branch v0.4.0 for a fixed release
bench --site <your-site> install-app zk_push
bench restart
```

A graceful `HUP` reload is not enough after a first install. Gunicorn runs with `--preload` and
loads a new app only on a full restart. The restart takes every site on the bench offline for a few
seconds. The app is active only on sites where you ran `install-app`.

On frappe_docker, add `{"url": "https://github.com/t1nk333r/zk_push", "branch": "main"}` to
`apps.json` and rebuild your image. Or layer the app onto the image you use now:

```bash
git clone https://github.com/t1nk333r/zk_push && cd zk_push
docker build -f deploy/Containerfile --build-arg BASE_IMAGE=my-erpnext:v15 -t my-erpnext:v15-zkpush .
```

Set the new image on every service, then add the app to the bench's app list (it lives on the `sites`
volume, which keeps its old copy) and install it:

```bash
docker compose up -d
docker compose exec backend sh -c 'grep -qx zk_push sites/apps.txt || echo zk_push >> sites/apps.txt'
docker compose exec backend bench --site <your-site> install-app zk_push
docker compose restart backend queue-short queue-long scheduler
```

### 2. Let `/iclock/` through on plain HTTP

Many ZKTeco firmwares, the MB20-VL's included, push only over plain HTTP and do not follow
redirects. If your site redirects HTTP to HTTPS, exempt `/iclock/`. If the device supports HTTPS,
use port 443 and skip this step.

For bench-generated nginx, edit the port-80 block of your site in
`/etc/nginx/conf.d/frappe-bench.conf`:

```nginx
server {
	listen 80;
	server_name erp.example.com;

	location /iclock/ {
		proxy_pass http://frappe-bench-frappe;      # upstream defined at the top of the file
		proxy_set_header Host $host;
		proxy_set_header X-Frappe-Site-Name erp.example.com;
		proxy_set_header X-Forwarded-For $remote_addr;
		proxy_set_header X-Forwarded-Proto $scheme;
		proxy_read_timeout 120s;
		client_max_body_size 20m;
	}

	location / {
		return 301 https://$host$request_uri;
	}
}
```

If one port-80 block lists several sites, give this site its own block so the others keep their
redirect. `bench setup nginx` and `bench setup lets-encrypt` rewrite this file, so re-apply the
change after running them.

For Caddy:

```caddy
http://erp.example.com {
	handle /iclock/* {
		reverse_proxy 127.0.0.1:8000
	}
	handle {
		redir https://{host}{uri} permanent
	}
}
```

### 3. Check the endpoint

```bash
curl -i "http://erp.example.com/iclock/getrequest?SN=TEST0000001"   # expect 403 ERROR: device not enabled
python tools/simulate_device.py http://erp.example.com --sn TEST0000001
```

A `404` means the app is not active on the site. Delete the `TEST0000001` ZK Device afterwards.

Then [set up the device](#set-up-the-device) and [map employees](#map-employees).

## Update

Back up first:

```bash
bench --site <your-site> backup --with-files
```

On a bench, move the app to the newest release, migrate, and restart:

```bash
cd ~/frappe-bench/apps/zk_push
git fetch --tags upstream || git fetch --tags origin
git checkout "$(git tag --sort=-v:refname | head -1)"     # or a release you choose, e.g. v0.4.0
cd ../..
bench --site <your-site> migrate                           # repeat for each site with zk_push
bench restart
```

Use `git checkout` rather than `git pull`, because an app on a release tag is not on a branch. All
sites on the bench share the app code, so every site with zk_push needs the migrate. `<your-site>` is
the site's folder under `sites/` (`ls sites`), which is not always the address in the browser:
`www.example.com` and `example.com` can be one site.

Check that it took: `bench --site <your-site> list-apps` shows the new zk_push version. It shows what
the last finished migrate recorded, so an old version there means the migrate did not run or failed.

Once zk_push is on a release tag, run `bench exclude-app zk_push`. `bench update` follows branches:
on an app checked out at a tag it fails, after it has already put every site on the bench in
maintenance mode (see [Troubleshooting](#troubleshooting)). Excluded, `bench update` updates the other
apps and leaves zk_push to the steps above.

On frappe_docker, build an image with the new release (as in [Install](#1-add-the-app), with
`git clone --branch <release>`). Build it from an image that does not already contain zk_push. Set it
on every service, then:

```bash
docker compose up -d
docker compose exec backend bench --site <your-site> migrate
docker compose restart backend queue-short queue-long scheduler
```

### Remove the upgrade agent

zk_push no longer upgrades from the site: the **ZK Push Update** page is gone and the migrate deletes
it. If you installed its upgrade agent on the server, remove it. It does nothing any more, but it
still runs every minute as the bench user with a sudo rule to restart the bench:

```bash
(sudo -u <bench-user> crontab -l | grep -v zk-push-upgrade.sh) | sudo -u <bench-user> crontab -
sudo rm /etc/sudoers.d/zk-push-upgrade /home/<bench-user>/zk-push-upgrade.sh /home/<bench-user>/zk-push-release-signers
rm -f ~/frappe-bench/sites/.zk_push_upgrade_agent ~/frappe-bench/sites/.zk_push_upgrade.needs_attention
```

## Migrate

Run `bench --site <your-site> migrate` after every update, for each site that has zk_push, then
`bench restart`. It applies new fields, permissions, indexes and data patches. On frappe_docker,
prefix it with `docker compose exec backend`.

If a field is missing or a form does not open after an update, run the migrate and restart before
anything else, then press Ctrl + Shift + R once in the browser to drop cached forms.

## Reinstall

Reinstalling deletes all ZK Push data on the site: devices, punches, device users, logs and
settings. Employee Checkins, Attendance and each employee's Attendance Device ID stay. To repair an
install, try [Migrate](#migrate) first.

```bash
bench --site <your-site> backup --with-files
bench --site <your-site> uninstall-app zk_push
bench --site <your-site> install-app zk_push
bench restart
```

After the reinstall, each device registers again as disabled. Open it, set *Ignore Punches Before*,
re-enter its Allowed IP Addresses, and tick **Enabled**. If a device uploads its history again,
punches that already have a checkin become *Duplicate*, so no checkin is made twice.

## Uninstall

1. Stop the devices first, so they do not keep posting to the site. On each device, turn off
   **COMM. → Cloud Server Setting** (or point it at another server). Stop any pull agent:
   `docker compose down` in its folder, or `sudo systemctl disable --now zk-pull`.

2. Remove the app from the site:

   ```bash
   bench --site <your-site> backup --with-files
   bench --site <your-site> uninstall-app zk_push
   ```

   This deletes the ZK Push doctypes and their data, the *One Punch* field on Attendance, and the
   app's scheduled jobs. Employee Checkins and Attendance stay.

3. Remove the code from the bench, once no site uses it (`remove-app` refuses while a site still has
   the app), then restart:

   ```bash
   bench remove-app zk_push
   bench restart
   ```

   On frappe_docker, run step 2 with `docker compose exec backend`, then switch every service back to
   an image without zk_push and run `docker compose up -d`.

4. Clean up the server. Remove the `/iclock/` exception from nginx or Caddy and reload it, and the
   [upgrade agent](#remove-the-upgrade-agent) if an older release had it installed.

## Move to another server

1. Install zk_push on the new bench at the same release or newer, and add the
   [`/iclock/` exception](#2-let-iclock-through-on-plain-http).
2. Take a backup on the old server (`bench --site <site> backup --with-files`) and restore it on the
   new one.
3. Run `bench --site <site> migrate` and `bench restart` on the new server.
4. Point the devices at the new server. If the domain stays the same, changing DNS is enough.
   Otherwise change **Server Address** on each device and `SITE_URL` on each pull agent.

Devices resend what did not get through during the move, and the site ignores punches it already has.

## Set up the device

On the terminal, open **Menu → COMM. → Cloud Server Setting**:

| Setting | Value |
|---|---|
| Server Mode | ADMS |
| Enable Domain Name | ON |
| Server Address | `erp.example.com` |
| Server Port | `80`, or `443` with HTTPS |
| HTTPS | ON if available |
| Enable Proxy Server | OFF |

Make sure **COMM. → Ethernet** has a DNS server. Within a minute the device appears under
**ZK Device** as *New - Not Enabled*. Then on the site:

1. Open the device and set **Ignore Punches Before**. Do this before enabling it, because the device
   uploads its whole history on first connect.
2. Set **Allowed IP Addresses** (the addresses the device connects from), or tick
   **Accept from any address**.
3. Set a name and branch, and tick **Enabled**.

Finally, set a **Comm Key** on the device (COMM. → PC Connection). Push mode does not use it, and it
stops anyone on the LAN from reading or wiping the device over TCP 4370.

## Map employees

Set **Employee → Attendance Device ID** to the person's user ID on the device. Or open the
**ZK Unmatched Users** report and click **Map**, which also processes their waiting punches.
To map many at once, tick them and use **Selected → Map**: pick an employee on each row (an employee
whose name matches the name on the device is filled in), and rows left blank are skipped. A row that
cannot be mapped is listed, and the rest still go through. **Selected → Export** downloads the ticked
rows.

The site matches on Attendance Device ID, not the Employee ID, so the two can differ. Device user IDs
must be unique across all devices, because ERPNext has one Attendance Device ID per employee. For a
new branch, enrol people in a separate range, such as 2001 and up.

ZK Unmatched Users shows the name typed on the device next to each user ID. Pull agents send the user
list on every run. A push device sends only punches, so for push devices get the names from
`backfill_from_device.py` or this CSV export:

```bash
pip install pyzk
ZK_COMM_KEY=1234 python tools/export_device_users.py 192.168.1.201 device_users.csv
```

### Backfill history from the LAN

A device uploads its own history on first connect. To copy a device's log without its push
connection (for a staging site, or a device not yet pointed at the server), run
`tools/backfill_from_device.py`. It reads the log over the LAN (read-only) and posts it as the device
would. The ZK Device must exist and be enabled on the site. Re-running it is safe.

```bash
pip install pyzk
python tools/backfill_from_device.py 192.168.1.201 https://erp.example.com --dry-run
python tools/backfill_from_device.py 192.168.1.201 https://erp.example.com --since 2026
```

If the device has a Comm Key, set `ZK_COMM_KEY=<n>`. You can pass `--comm-key <n>` instead, but then
anyone on the machine can read it in the process list.

## Devices that cannot push (pull mode)

Some models have no *Cloud Server Setting* (ADMS) under COMM. For these, run a pull agent on an
always-on machine on the device's LAN. Every 2 minutes it reads the log over TCP 4370 (read-only) and
posts new punches to `/iclock/cdata` as a push device would. It needs outbound access to the site;
nothing has to reach it from outside.

Pick one:

- **Docker or Python package** for a PC, server, Raspberry Pi or Windows machine. Build them with
  `make -C deploy/pull-agent pkg` (amd64, arm64, and a Python zip). Each contains
  [INSTALL.md](deploy/pull-agent/INSTALL.md).
- **ESP32 board** instead of a PC: see [deploy/esp32](deploy/esp32/README.md) and its setup tool.
- **The script directly**:

  ```bash
  pip install pyzk
  ZK_COMM_KEY=1234 python tools/pull_from_device.py 192.168.1.201 https://erp.example.com --since 2026
  ```

  `--since` takes a year, month or day (`2026`, `2026-03`, `2026-03-15`). Punches before it are never
  sent. Leave it out to send the whole log once. The last sent punch time is kept in
  `tools/zk_pull_<ip>.json`. On Windows, run it with `--once` from Task Scheduler every few minutes.

On its first run the device appears under **ZK Device** as *New - Not Enabled*, and the agent logs
HTTP 403 until you enable it. Set *Ignore Punches Before*, set **Allowed IP Addresses** to the public
address of the machine running the agent (or tick **Accept from any address**), tick **Enabled**, and
the next run sends the history.

Compared with push, punches arrive every `--interval` seconds (default 120), the device shows online
only while the agent runs, and device commands are not delivered.

<details>
<summary>Run the script as a Linux service</summary>

Install pyzk in a virtual environment the service user can read. Current Debian and Ubuntu refuse a
`pip install` as root, and one as your own user is not visible to the service.

```bash
sudo python3 -m venv /opt/zk_push/venv
sudo /opt/zk_push/venv/bin/pip install --require-hashes -r /opt/zk_push/deploy/pull-agent/requirements.txt
sudo install -m 600 /dev/null /etc/zk-pull.env && echo ZK_COMM_KEY=1234 | sudo tee /etc/zk-pull.env
```

```ini
# /etc/systemd/system/zk-pull.service
[Unit]
Description=ZK Push pull agent
After=network-online.target

[Service]
ExecStart=/opt/zk_push/venv/bin/python /opt/zk_push/tools/pull_from_device.py 192.168.1.201 https://erp.example.com --since 2026 --state /var/lib/zk-pull/state.json
# The Comm Key (ZK_COMM_KEY=...), readable by root only.
EnvironmentFile=/etc/zk-pull.env
Restart=always
User=nobody
# Creates /var/lib/zk-pull, writable by the service user, for the state file.
StateDirectory=zk-pull
WorkingDirectory=/opt/zk_push/tools

[Install]
WantedBy=multi-user.target
```

Then `sudo systemctl enable --now zk-pull`.

</details>

## Daily attendance

ZK Push creates Employee Checkins. HRMS turns them into Attendance, with late entry, early exit and
working hours. On each **Shift Type**, set:

| Setting | Value |
|---|---|
| Enable Auto Attendance | On, with *Process Attendance After* set |
| Automatically update Last Sync of Checkin | On. HRMS only marks shifts that ended before *Last Sync of Checkin*. Left off, it never moves and HRMS makes no new Attendance |
| Determine Check-in and Check-out | *Alternating entries* is safer, because a wrong key press does not matter. *Strictly based on Log Type* uses the device keys, with Checkin Log Type *From Device Status* |

Then assign employees to the shift, with a Shift Assignment or a Default Shift on the Employee.

### Punches that arrive late

HRMS marks each shift once it is past, from the checkins it has by then, whether all the punches have
arrived or not. If punches for that day arrive later (device offline, a re-upload, a backfill), ZK
Push still creates the checkins, but HRMS skips them and the day stays as it was marked: Absent, or
Present with a clock in and no clock out. To fix such days:

1. Cancel the Attendance for those dates.
2. Untick *Skip Auto Attendance* on the affected Employee Checkins.
3. Click **Mark Attendance** on the Shift Type, or wait for the hourly run.

### One Punch days

HRMS marks a day with only a clock in, or only a clock out, as **Absent**. ZK Push ticks
**One Punch** on that Attendance and comments *"One punch: only one clock in/out. HR needs to check
this day."* HR filters the Attendance list on **One Punch = Yes**. If the employee worked, approve an
**Attendance Request** for the day; it turns Present and the flag clears. An Absent or One Punch
Attendance has a **Request Attendance** button: it opens a new request for that day (employee, date
and shift filled in), or the request already made for it.

Every Attendance Request needs a **Justification**: *Forgot to Punch In*, *Forgot to Punch Out*,
*Device Not Working* or *Other*. With *Other*, **Explanation** is required too. The server checks
both while the request is a draft, so a REST or mobile app save cannot skip them. Requests made before
the field existed can still be approved without one.

A request is for whole days: ZK Push hides **Half Day** (a half day off is a Leave Application). When
the employee has only one shift for those days (each day's Shift Assignment, including one that has
ended, else their Default Shift, as HRMS works it out), **Shift** is filled in, so the Attendance HRMS makes from the
request has a shift and the time card can work out its figures. With several shifts they pick.

### Pay period lock and manager approval

Both are off until you turn them on in **ZK Push Settings → Attendance Period Lock**.

**Manager Approval for Attendance Requests.** An employee writes the justification (forgot to
punch, business trip) as an Attendance Request and clicks **Send for Approval**. It goes to the
employee's **Reports To**, who gets a notification and clicks **Approve** or **Reject**. Approved, it
is submitted and HRMS corrects the day; rejected, it is closed like a cancelled request, so the
employee can send a new one for the same days. Without a Reports To (or one without a user) it goes
straight to HR (*Pending HR*). Employees need a user (Employee → User ID), and managers the Employee
role. Nobody approves their own request.

**Lock Closed Periods.** A pay period ends on the *Period End Day* (16: the 17th to the 16th) and
locks at midnight *Lock After* days later (2: from the start of the 18th). Then:

- Attendance Requests dated in it cannot be created, changed, approved, cancelled or deleted, except
  by HR Manager, Attendance Period Manager, IT and System Manager.
- Requests still waiting for the manager go to *Pending HR*, and HR is notified.
- The ZK Time Card of the period is saved per employee (**ZK Time Card Snapshot**: their Attendance,
  the days not marked and their shifts as they were) and the report shows that from then on, so a
  later shift change or Attendance edit does not change the closed period. An Attendance Request HR
  approves or cancels in a closed period updates that employee's saved period.

On the Period End Day, from 09:00, employees with One Punch or Absent days not yet justified, and
managers with requests waiting, get an in-app notification (never an email).

To close or reopen by hand, use **Change Locked Through** on ZK Push Settings (HR Manager,
Attendance Period Manager, IT, System Manager). Reopening deletes the saved time cards after the new
date; the next automatic close (or closing by hand) saves them again. A period reopened by hand is
not closed again automatically until the next period's lock day.

The lock covers Attendance Requests only. Attendance, Leave Applications and checkins in a closed
period can still be changed by those with the rights, but the saved time card does not follow them.

## ZK Time Card report

The report shows Attendance like the ZKTeco software's Time Card, one row per day, with totals. Users
see only the Attendance they may read.

- **Late and Early** count from on or off duty once past the Shift Type's grace period. 08:18 with
  15 minutes grace is 00:18 late. They never exceed the shift.
- **OT Time** is time after off duty, counted in full once it reaches *OT Starts After* (default 60
  minutes). Leaving at 17:45 gives no OT; leaving at 18:18 gives 01:18. Arriving early is not
  overtime.
- **Work Time** is the part of the shift attended. **ATT Time** is clock in to clock out.
  **Actual ATT** is Work Time plus OT Time, the time to pay.
- **One punch** days show as Present ⚠ with a notice that names the missing punch and the
  justification of the Attendance Request covering the day, and its state: *One punch: no clock
  out: Forgot to Punch Out (justification pending)*, *(approved)* or *(not justified)*. For *Other*
  the notice shows the Explanation. Other days a request covers show its justification too. An
  approved day is not orange. The missing punch counts as *Missing Punch
  Counts As* minutes (default 60) of Late or Early, unless an approved Attendance Request covers the
  day.
- A day whose Attendance has no shift uses the employee's only shift that day (see One Punch days); with
  several, the notice asks for one.
- A Present or Work From Home day with no punches (marked by HR or by an Attendance Request) counts
  as the whole shift. A Half Day counts as half.
- On a Half Day with leave, the leave half is neither Late nor Early.
- With *Count Days Not Marked* (on by default), a working day up to yesterday with no Attendance
  shows as Absent. Each employee's Holiday List (or the company's) decides their weekly offs.
- *Show Durations in Minutes* shows 01:18 as 78.

The **Excel Time Card** button downloads the same rows as a print-ready workbook, one sheet per
employee, landscape on A4 with signature lines. Tick rows and use **Selected → Export** for just
those rows as Excel or CSV, or **Selected → Excel Time Card** for the whole period of each ticked
employee.

**Pay estimate.** Select one Employee, a *Monthly Salary* and at most 31 days (one pay month), and
the totals add a rough estimate of that month's pay. It deducts:

- the GOSI employee share of the *GOSI Wage* (basic plus housing, default the salary), limited to
  between 1,500 and 45,000. The default share is 9.75% for Saudis registered before 3 July 2024,
  10.75% for those registered since (rising each July), and 0 for non-Saudis.
- absent days and Leave Without Pay at salary / 30, half for a Half Day.
- late and early minutes at one day per *Hours per Day* (default 8), if *Deduct Late / Early* is
  ticked.

With *Pay OT* ticked, it adds OT at the hourly wage plus 50% of the basic hourly wage (Labor Law,
Art. 107). It is not a payroll. It leaves out penalties, loans, other deductions, work on holidays and
Ramadan hours.

When the employee has a monthly **Salary Structure Assignment** in force on *To Date*, the salary
fields fill in by themselves: *Monthly Salary* is the month's earnings as HRMS computes them (formulas
included, before any deduction for days not worked), *Basic Salary for OT* the earnings whose
component name contains "Basic" (or أساس), and *GOSI Wage* that basic plus the "Housing" (سكن)
earnings. A value you type stays; users who may not read the employee's salary structure type it in.

## Reference

### How a request is handled

| Device request | What ZK Push does |
|---|---|
| `GET /iclock/cdata` (handshake) | Replies with push options (real-time attendance logs only) |
| `POST /iclock/cdata?table=ATTLOG` | Stores each line as a ZK Punch (Pending), replies `OK: n` |
| `GET /iclock/getrequest` | Updates device status and hands out the next queued command |
| `POST /iclock/devicecmd` | Stores the command result |
| Background job | Turns Pending punches into Employee Checkins |

### Punch status

| Status | Meaning |
|---|---|
| Pending | Received, waiting for the background job |
| Created | Employee Checkin created |
| Duplicate | A checkin at that time already existed, or the punch came within *Ignore Repeat Punches Within* of another (a double tap) |
| Unmatched | No employee has this Attendance Device ID yet |
| Skipped | Older than the device's *Ignore Punches Before* |
| Error | HRMS rejected the checkin; the punch shows why |

### ZK Device fields

| Field | Notes |
|---|---|
| Enabled | The site accepts punches only from enabled devices |
| Branch | Copied onto each punch |
| Ignore Punches Before | Older punches are stored as Skipped. Retry them after changing the date |
| Discard Instead of Skipping | Drop older punches instead of storing them. You can recover dropped punches only from the device |
| Time Zone | The device clock's time zone, when it differs from the site's and from ZK Push Settings. Checkin times are converted; the ZK Punch keeps the device's time |
| Checkin Log Type | *From Device Status* (default) sets IN/OUT from the key pressed. *Leave Blank* lets the Shift Type alternate |
| Latitude / Longitude | Needed only with HR Settings → *Allow Geolocation Tracking* |
| Allowed IP Addresses | Addresses or networks the device connects from, such as `203.0.113.7, 10.0.0.0/24`. The site refuses requests from anywhere else |
| Accept from any address | For a device without fixed addresses. Anyone who knows its serial number can then send punches for it, and the site never sends it passwords or card numbers |
| Debug Logging | Record every request in ZK Request Log. Turn it off once the device works |
| Agent Problem | Pull mode: why the board (or pull agent) could not read the device on its last try, such as `cannot reach the device (TCP 4370)`. The form then shows *Board online, device not answering* instead of *Offline*. Cleared when the device is read again |

### ZK Push Settings

| Field | Notes |
|---|---|
| Device Time Zone | The devices' clock time zone, when it differs from the site's. Converts punch times when the checkin is made; existing checkins do not change. A ZK Device can override it |
| Ignore Repeat Punches Within | Seconds, default 60. A punch this soon after the same employee's last one is a double tap and stored as Duplicate. 0 ignores only the same second |
| Lock Closed Periods, Period End Day, Lock After, Locked Through | See [Pay period lock and manager approval](#pay-period-lock-and-manager-approval) |
| Manager Approval for Attendance Requests | The approval workflow *Attendance Request Approval*, made the first time it is turned on; turning it off deactivates it. Changes HR makes to the workflow in the desk stay |

### Roles

| Role | In the attendance backend |
|---|---|
| System Manager | Everything in ZK Push, including device commands that change data on the device and commands carrying device user passwords |
| HR Manager | Devices, punches, mapping, the safe device commands and the reports; Attendance, checkins, shifts and leave in HRMS |
| HR User | Reads punches and the ZK Time Card |
| IT | Both of the first two: what System Manager may do in ZK Push, and what System Manager or HR Manager may do on Employee, Employee Checkin, Attendance, Attendance Request, Employee Attendance Tool, Shift Type, Shift Assignment, Shift Request, Shift Location, Leave Application, Leave Allocation, Leave Type, Leave Period, Holiday List and HR Settings, plus the HRMS attendance and leave reports. Company, Branch, Department, Designation, Employment Type and Employee Grade are read only |
| Attendance Period Manager | Decides and cancels Attendance Requests (as HR Manager), including those sent to HR after a period closed; changes and reopens closed periods; reads employees and the ZK Time Card, and reads and cancels Attendance (cancelling an approved request cancels its Attendance) |

Tick **IT** on a user (User → Roles) to give it to them; the migrate creates the role. Each migrate
sets IT's rights on those HRMS doctypes again from what System Manager and HR Manager have there, so
it keeps up when HRMS changes them. Those doctypes then use custom permissions, as after an edit in
the Role Permission Manager (HRMS already does that for most of them).

### Device commands

The **Device Commands** menu on the ZK Device form works for push devices only. The device picks up
the command on its next poll, and the result appears in ZK Device Command. Not every firmware
supports every command.

| Command | Sends | Who |
|---|---|---|
| Request Device Info | `INFO` | HR Manager |
| Upload New Punches | `LOG` | HR Manager |
| Re-read Options (CHECK) | `CHECK` | HR Manager |
| Re-upload Punches for Dates | `DATA QUERY ATTLOG StartTime=..\tEndTime=..` | HR Manager |
| Reboot Device | `REBOOT` | HR Manager |
| Add / Update User on Device | `DATA UPDATE USERINFO PIN=..\tName=..` | System Manager, IT |
| Enroll Fingerprint | `ENROLL_FP PIN=..\tFID=..` | System Manager, IT |
| Delete User from Device | `DATA DELETE USERINFO PIN=..` | System Manager, IT |
| Open Door | `AC_UNLOCK` (access-control models) | System Manager, IT |
| Clear Attendance Log | `CLEAR LOG` | System Manager, IT |

The form also has *View Punches*, *Unmatched Users*, *Retry Unmatched / Error Punches* and
*Reset Log Stamp + Re-upload*.

## Troubleshooting

| Symptom | Check |
|---|---|
| No ZK Device appears | The device's DNS and gateway, the `/iclock/` exception, and the [endpoint check](#3-check-the-endpoint) |
| Device stays *Offline* | The device's network. Turn on *Debug Logging* and read ZK Request Log |
| *Board online, device not answering* | Pull mode: the board reaches the site but not the attendance device. The headline says why. Check the device's power and network cable, its IP, and that no other program (ZKTime) is connected to it |
| Punches stay *Pending* | Are the background workers running? |
| Punches *Unmatched* | Set the Attendance Device ID, or use ZK Unmatched Users → Map |
| Punches *Error* | Open the punch. Common causes are an inactive employee, a shift *Strictly based on Log Type* with a blank log type, or geolocation tracking without device coordinates. Fix it, then click Retry |
| No new Attendance | Turn on *Automatically update Last Sync of Checkin* on the Shift Type |
| Every site shows 503 *Updating* | An update stopped halfway and left maintenance mode on: `bench update` turns it on for the whole bench and off only at the end. Find where it is set with `grep -H maintenance_mode sites/*.json sites/*/site_config.json`. For the whole bench run `bench set-config -g maintenance_mode 0` and `bench set-config -g pause_scheduler 0`; for one site, `bench --site <your-site> set-maintenance-mode off` and `bench --site <your-site> scheduler resume`. Then finish the update: migrate and restart |
| `list-apps` shows the old zk_push version | The migrate did not run or failed: run it again and read its output. If `grep __version__ apps/zk_push/zk_push/__init__.py` also shows the old version, the checkout did not change: fetch and check out the release again |

## Security

- The site accepts only enabled serial numbers and keeps at most 20 new devices waiting.
- The serial number is printed on the device, so it is not a secret. That is why a device needs
  **Allowed IP Addresses**, or **Accept from any address** ticked on purpose, before you can enable
  it. Employee Checkins show the device's name, not its serial number.
- Behind a proxy, the proxy must overwrite `X-Forwarded-For`
  (`proxy_set_header X-Forwarded-For $remote_addr;`), otherwise a client can forge it.
- The site refuses uploads over 8 MB (413), and the device keeps the data.
- ZK Request Log masks passwords, card numbers and fingerprint templates. Only System Managers, HR
  Managers and IT see card numbers on ZK Device User.
- Commands that change data on the device, open a door, or are typed by hand need System Manager or
  IT. Give IT only to people you would make System Manager for attendance.
- Over plain HTTP, punch data travels unencrypted and someone could observe and replay the serial
  number. Use HTTPS when the firmware offers it.
- Never expose the device itself to the internet (TCP 4370, and the hidden SSH on 3718 some models
  run). ZK Push does not need it.

## Development

```bash
python -m unittest zk_push.tests.test_protocol         # protocol tests, no Frappe needed
python -m unittest zk_push.tests.test_time_card        # time card and pay rules, no Frappe needed
bench --site <test-site> run-tests --app zk_push       # full suite (needs ERPNext, HRMS, allow_tests)
```

## License

MIT. Copyright (c) 2026 Abdulrahman Aloqayli. See [license.txt](license.txt).
