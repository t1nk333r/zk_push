# Attendance with ZK Push: photo guide

By **Abdulrahman Aloqayli**

How attendance works on the site, screen by screen: from the fingerprint device to the monthly time
card. Each part is for one group of people:

| Part | For | What they do |
|---|---|---|
| [A. HR](#a-hr) | HR Manager, Attendance Period Manager, IT | Connect devices, map employees, set shifts, check the days, close the pay period, read the time card |
| [B. Managers](#b-managers) | The employee's **Reports To** | Approve or reject their team's justifications |
| [C. Employees](#c-employees) | Everyone who punches | Check their days and justify the missing ones |

The numbers in red on each screenshot match the numbered steps under it. Screens are from the test
site; the names and dates there are demo data.

**How a punch becomes a day of attendance**

1. The employee punches on the device. ZK Push stores it as a **ZK Punch**.
2. A background job turns the punch into an **Employee Checkin** for the employee whose
   *Attendance Device ID* matches the user ID on the device.
3. Every hour HRMS turns the checkins of each finished shift into **Attendance**: Present, Half Day or
   Absent, with late entry and early exit.
4. A day with only one punch is marked Absent and flagged **One Punch**. The employee opens that day,
   clicks **Request Attendance** and says why; their manager approves it and the day turns Present.
5. Two days after the pay period ends, the period locks and the **ZK Time Card** of that period is
   saved.

**The month at a glance** (with the default settings: period from the 17th to the 16th)

| When | What happens |
|---|---|
| Any day | Employees send justifications; managers approve or reject them |
| 16th, from 09:00 | Employees with days to justify, and managers with requests waiting, get a notification |
| 18th, first hour | The period from the 17th to the 16th locks. Requests the manager did not decide go to HR (*Pending HR*). Each employee's time card is saved |
| After the lock | Only HR Manager, Attendance Period Manager, IT and System Manager can change requests of that period |

---

## A. HR

### A1. The ZK Push workspace

Open **ZK Push** in the sidebar. The links at the top show what needs attention: punches waiting,
punches no employee is mapped to, and failed punches.

![ZK Push workspace](img/hr-01-workspace.png)

### A2. Connect a device

When a device is pointed at the site, it appears under **ZK Device** as *New - Not Enabled* within a
minute. After that the list shows *Online*, *Offline* or *Disabled*.

![ZK Device list](img/hr-02-device-list.png)

Open the device and fill in, in this order:

1. **Ignore Punches Before**: the date to start from. Set it **before** enabling the device, because
   the device uploads its whole history on the first connection. Older punches are kept as
   *Skipped*.
2. **Allowed IP Addresses**: the addresses the device connects from. Or tick **Accept from any
   address** for a device without a fixed address.
3. **Enabled**, and the **Branch**. Then **Save**.

![ZK Device settings](img/hr-03-device-settings.png)

The top of the form shows the last punch, how many device users are not mapped yet, and buttons to
open the device's punches and its unmapped users.

![ZK Device form](img/hr-03-device-form.png)

**Device Commands** sends a command the next time the device checks in (push devices only): re-upload
punches for some dates, reboot, add or delete a user, and more.

![Device Commands menu](img/hr-04-device-commands.png)

### A3. Punches

**ZK Punch** lists every punch received. Click **Unmatched Users** (1) to map the people who punched
but are not linked to an employee yet.

![ZK Punch list](img/hr-05-punch-list.png)

| Status | Meaning |
|---|---|
| Pending | Received, waiting for the background job (a few seconds) |
| Created | Employee Checkin made |
| Duplicate | Already had a checkin at that time, or a double tap within a minute |
| Unmatched | No employee has this Attendance Device ID yet |
| Skipped | Older than the device's *Ignore Punches Before* |
| Error | HRMS refused the checkin; the punch shows why |

An unmatched punch says which device user ID it is for. **Map to Employee** (1) links that ID to an
employee and processes all their waiting punches.

![Unmatched punch](img/hr-06-punch-unmatched.png)

### A4. Map employees

**ZK Unmatched Users** lists every device user ID that has punches but no employee, with the name typed
on the device and how many punches wait. Click **Map** (1) on a row.

To map many at once, tick them and use **Selected → Map** (2): pick an employee on each row (an
employee whose name matches the name on the device is filled in), and rows left blank are skipped.
**Selected → Export** downloads the ticked rows.

![ZK Unmatched Users report](img/hr-07-unmatched-users.png)

Pick the employee and click **Map and Process Punches**. Their waiting punches become checkins right
away.

![Map dialog](img/hr-08-map-dialog.png)

You can also set it on the employee: **Employee → Attendance & Leaves**:

1. **Attendance Device ID**: the person's user ID on the device. It must be unique across all
   devices.
2. **Holiday List**: their weekly days off and holidays.
3. **Default Shift**: the shift they work, unless you use Shift Assignments.

![Employee: Attendance Device ID](img/hr-09-employee-device-id.png)

For the manager approval (A8), each employee also needs, on the **Overview** tab:

1. **User ID**: their login, so they can send justifications.
2. **Reports to**: their manager, who approves them. Without one, requests go straight to HR.

![Employee: User ID and Reports To](img/hr-10-employee-user-reports-to.png)

### A5. Shift settings

HRMS makes Attendance only from shifts set up for it. On each **Shift Type** staff use:

1. **Enable Auto Attendance**, with **Process Attendance After** set.
2. **Automatically update Last Sync of Checkin**: on. Never type a date into *Last Sync of Checkin*
   by hand.
3. **Determine Check-in and Check-out**: *Alternating entries as IN and OUT during the same shift*,
   so a wrong key press on the device does not matter.
4. **Late Entry / Early Exit Grace Period**: minutes allowed before a day counts as late or early.

![Shift Type](img/hr-11-shift-type.png)

### A6. Check the days

**Employee Checkin** shows the checkins made from the punches, IN and OUT.

![Employee Checkin list](img/hr-13-checkin-list.png)

**One Punch days.** A day with only a clock in or only a clock out is marked Absent and flagged. In
**Attendance**, tick **One Punch** (1) in the filter bar to list them.

![Attendance filtered on One Punch](img/hr-15-attendance-one-punch-list.png)

The Attendance shows **Status** Absent (1), **One Punch** ticked (2), and a comment saying which punch
is missing. If the employee worked, they click **Request Attendance** (3) on that day (part C); once
the request is approved the day turns Present and the flag clears. HR can click it too, to make the
request for an employee, for example after the period closed. The button shows on an Absent or One
Punch day that no request has corrected yet; if a request already covers the day, it opens that
request.

![One Punch Attendance](img/hr-16-attendance-one-punch-form.png)

### A7. Punches that arrive late

HRMS marks each shift once, when it ends. If the device was offline and its punches arrive later, the
day stays as it was marked. To fix those days:

1. Cancel the Attendance for those dates.
2. On the day's Employee Checkins, untick **Skip Auto Attendance** (2).

   ![Skip Auto Attendance](img/hr-14-checkin-skip-auto.png)

3. On the Shift Type, click **Mark Attendance** (1), or wait for the hourly run.

   ![Mark Attendance](img/hr-12-shift-mark-attendance.png)

### A8. Manager approval and pay period lock

Both are in **ZK Push Settings → Attendance Period Lock**:

1. **Manager Approval for Attendance Requests**: requests go to the employee's *Reports To*.
2. **Lock Closed Periods**: closed periods can no longer be changed except by HR.
3. **Period End Day** (16: the period runs from the 17th to the 16th) and **Lock After** (2: locks
   from the start of the 18th).
4. **Locked Through**: the last day closed so far.
5. **Change Locked Through**: close or reopen periods by hand.

![ZK Push Settings](img/hr-17-settings.png)

**Change Locked Through** takes a period end (the 16th). A later date closes the periods up to it; an
earlier date, or blank, reopens the periods after it and deletes their saved time cards. The next
close saves them again.

![Change Locked Through](img/hr-18-change-locked-through.png)

### A9. Requests that need HR

**Attendance Request** shows every justification and its state:

| State | Meaning |
|---|---|
| Draft | Saved by the employee, not sent yet |
| Pending Manager | Waiting for the employee's manager |
| Pending HR | The employee has no manager with a user, or the period closed before the manager decided |
| Approved | Approved and submitted; the day is corrected |
| Rejected | Closed; the employee can send a new one for the same days |

![Attendance Request list](img/hr-21-attendance-request-list.png)

When a period locks with requests still undecided, HR gets a notification.

![HR notification](img/hr-22-hr-notifications.png)

Open the request: it shows **Pending HR**, with the employee's **Justification** and **Explanation**.
Click **Actions → Approve** (1) or **Reject** (2). Nobody can approve their own request.

![Pending HR request](img/hr-23-pending-hr.png)

### A10. ZK Time Card

**ZK Time Card** shows attendance like the ZKTeco software, one row per day with totals. HR Manager,
HR User, Attendance Period Manager, IT and System Manager can open it.

1. Filters: dates, employee (blank: everyone), overtime and missing punch minutes.
2. Totals for the dates: Actual ATT (time to pay), OT, Work Time, Late, Early, and the days by status.
3. **Excel Time Card**: a print-ready workbook, one sheet per employee, with signature lines.
4. **Selected**: tick rows, then **Export** for just those rows (Excel or CSV), or **Excel Time Card**
   for the whole period of each ticked employee.

![ZK Time Card](img/hr-19-time-card.png)

Each row shows the shift, clock in and out, Late, Early, OT and work time. A One Punch day shows
*Present ⚠* with a notice that names the missing punch and the employee's justification, for example
*One punch: no clock out: Forgot to Punch Out (justification pending)*, or *(not justified)* when
there is none. Once approved the day is no longer orange. The missing punch counts as 60 minutes (by default) of Late or Early, unless an approved
request covers the day. After the period locks, the report shows the saved time card, so later edits
do not change a closed period.

![ZK Time Card rows](img/hr-19b-time-card-rows.png)

**Pay estimate.** Select one employee and at most one month. The totals add GOSI, the absence and
late/early deductions, and an estimated net pay. It is an estimate, not a payroll.

When the employee has a monthly **Salary Structure Assignment**, the salary fields (1) fill in by
themselves from it: **Monthly Salary** is the month's earnings, **GOSI Wage** the "Basic" plus
"Housing" earnings, and **Basic Salary for OT** (shown when *Pay OT* is ticked) the "Basic" earnings.
A value you type stays. Without one, or without access to the employee's salary structure, type the
salary in.

![Pay estimate](img/hr-20-pay-estimate.png)

---

## B. Managers

You approve the justifications of the employees who have you as **Reports To**.

### B1. See what is waiting

The bell shows "*… asks you to approve a justification for …*". On the 16th you also get a reminder
of the requests still waiting.

![Manager notifications](img/mgr-01-notifications.png)

### B2. Approve or reject

Click the notification (or open **Attendance Request**). The request shows **Pending Manager**, the
days, the reason, the employee's **Justification** and **Explanation** (3), and any attachment. Click
**Actions**, then:

1. **Approve**: the request is submitted and the day's attendance is corrected.
2. **Reject**: the request is closed; the employee can send a new one.

![Approve or Reject](img/mgr-02-approve-reject.png)

Decide before the period locks (the 18th). After that, the requests you did not decide go to HR.

---

## C. Employees

### C1. Check your days

Open **Attendance**. You see only your own days. Look for **Absent** days, and tick **One Punch** (1)
to see the days with only one punch. Click a day to open it (2).

![My attendance](img/emp-01-my-attendance.png)

### C2. Justify a day

On an Absent or One Punch day, click **Request Attendance** (1). If you already sent a request for
that day, it opens that request instead.

![Request Attendance button](img/emp-01b-request-attendance-button.png)

A new Attendance Request opens for that day:

1. Already filled in: your name, **From Date** and **To Date** (the day), your **Shift**, and
   **Reason** *On Duty*. Change the reason to *Work From Home* if you worked from home.
2. **Justification** (required): *Forgot to Punch In*, *Forgot to Punch Out*, *Device Not Working* or
   *Other*.
3. **Explanation**: what happened. Required when the justification is *Other*. You can attach a
   document with the paperclip in the sidebar.
4. **Save**.

![New Attendance Request](img/emp-02-new-request.png)

The request is saved as **Draft**. **Approver** (1) shows your manager, who will decide it.

![Draft request](img/emp-03-request-draft.png)

Click **Actions → Send for Approval** (2). The request becomes **Pending Manager** and your manager is
notified. After sending you can no longer change it.

![Send for Approval](img/emp-04-send-for-approval.png)

A request is for whole days. For half a day off, use a Leave Application.

**Several days at once.** Open **Attendance Request** and click **Add Attendance Request** (see C3).
Pick yourself as **Employee**, the **From Date** and **To Date**, then fill in **Reason**,
**Justification** and **Explanation** as above. **Shift** is filled in when you have only one shift;
with several, pick the one for those days.

### C3. Follow your requests

The **Attendance Request** list shows the state of each of your requests. **Add Attendance Request**
(1) makes a request for several days.

![My requests](img/emp-06-my-requests.png)

The bell tells you when a request is approved or rejected. On the 16th it reminds you of days still
to justify before the period closes.

![Employee notifications](img/emp-07-notifications.png)

If a request is rejected, send a new one for the same day with a better explanation, or talk to your
manager.

### C4. After the period closes

Justify your days before the period locks. After that, the site refuses new requests for those days;
only HR can still change them.

![Period Closed](img/emp-05-period-closed.png)
