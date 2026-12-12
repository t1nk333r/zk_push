# Frappe HR app: photo guide

By **Abdulrahman Aloqayli**

The Frappe HR app is the mobile web app of HRMS, at **`https://<your-site>/hrms`**. Employees use it on
their phone to check in, request leave, claim expenses and read their salary slips. Managers use it to
approve their team's requests. It uses the same login as the ERPNext desk.

Screens are from the test site; names, dates and amounts are demo data.

| Part | For |
|---|---|
| [1. Open the app](#1-open-the-app) | Everyone |
| [2. Home](#2-home) | Everyone |
| [3. Check in and out](#3-check-in-and-out) | Everyone |
| [4. Attendance and shifts](#4-attendance-and-shifts) | Everyone |
| [5. Leaves](#5-leaves) | Everyone |
| [6. Expenses and advances](#6-expenses-and-advances) | Everyone |
| [7. Salary slips](#7-salary-slips) | Everyone |
| [8. Notifications and profile](#8-notifications-and-profile) | Everyone |
| [9. Managers: approve team requests](#9-managers-approve-team-requests) | Managers (leave and expense approvers) |
| [10. HR: what each screen needs](#10-hr-what-each-screen-needs) | HR |

---

## 1. Open the app

Open `https://<your-site>/hrms` in the phone's browser and log in with your email and password.

The app offers to install itself. Tap **Install** to add a Frappe HR icon to the home screen; it then
opens like a normal app. On an iPhone, use Safari's **Share → Add to Home Screen** instead.

<p>
<img src="img/e-00-login.png" alt="Login" width="280">
<img src="img/e-01-install-prompt.png" alt="Install prompt" width="280">
</p>

The tabs at the bottom open the five sections: **Home**, **Attendance**, **Leaves**, **Expenses** and
**Salary**. The bell at the top opens your notifications, and the circle with your initial your
profile.

## 2. Home

The home screen has the **Check In** button, **Quick Links** to every request form, and your requests.

Under **My Requests** you see your latest leave applications, expense claims and attendance requests,
with their status. Tap one to open it.

<p>
<img src="img/e-02-home.png" alt="Home" width="280">
<img src="img/e-03-home-requests.png" alt="My Requests" width="280">
</p>

## 3. Check in and out

1. Tap **Check In**. A sheet shows the current time.
2. Tap **Confirm Check In**.
3. The home screen shows *Last check-in was at …* and the button becomes **Check Out**. Do the same
   when you leave.

<p>
<img src="img/e-04-checkin-modal.png" alt="Confirm Check In" width="280">
<img src="img/e-05-checked-in.png" alt="Checked in" width="280">
</p>

**View List** next to the last check-in opens your check-in history.

<img src="img/e-12-checkin-list.png" alt="Employee Checkin History" width="280">

If the site asks for your location, allow it in the browser: without it the check-in is refused.
Punches on the fingerprint device count as check-ins too (see the
[ZK Push attendance guide](../guide/attendance-guide.en.md)).

## 4. Attendance and shifts

The **Attendance** tab shows the month's calendar: green Present, yellow Half Day, red Absent, blue On
Leave, grey your days off. The totals are under it. Use the arrows to change month.

Further down are your attendance requests, your current shift (**Upcoming Shifts**) and your shift
requests.

<p>
<img src="img/e-06-attendance-dashboard.png" alt="Attendance calendar" width="280">
<img src="img/e-07-attendance-dashboard-shifts.png" alt="Shifts" width="280">
</p>

### Request attendance

For a day you worked but that shows Absent or is missing a punch (work outside the office, forgot to
punch):

1. Tap **Request Attendance**.
2. Fill in **From Date** and **To Date** (whole days: for half a day off, request a leave), choose the
   **Reason** (*On Duty* or *Work From Home*) and the **Justification** (required): *Forgot to Punch
   In*, *Forgot to Punch Out*, *Device Not Working* or *Other*. Write an **Explanation**; it is
   required with *Other*.
3. Tap **Save**. The request is saved as **Draft**; **Shift** is filled in when you have one shift, and
   **Approver** shows your manager.
4. Tap **Actions → Send for Approval**. It goes to your manager (*Pending Manager*).

<p>
<img src="img/e-08-attendance-request-form.png" alt="New Attendance Request" width="280">
<img src="img/e-09-attendance-request-saved.png" alt="Draft request" width="280">
<img src="img/e-10-attendance-request-actions.png" alt="Send for Approval" width="280">
</p>

### Request a shift

To work a different shift for some days: **Request a Shift**, choose the **Shift Type**, the
**Approver** and the dates, then **Save**.

<img src="img/e-11-shift-request-form.png" alt="New Shift Request" width="280">

## 5. Leaves

The **Leaves** tab shows the balance of each leave type (days left of the days allocated), your
recent leaves and the upcoming holidays and days off.

<p>
<img src="img/e-13-leaves-dashboard.png" alt="Leave balance" width="280">
<img src="img/e-14-leaves-dashboard-2.png" alt="Upcoming holidays" width="280">
</p>

### Request a leave

1. Tap **Request a Leave**.
2. Choose the **Leave Type** and the **From Date** and **To Date**. Tick **Half Day** for half a day.
   The app shows **Total Leave Days** and your **Leave Balance Before Application**.
3. Write the **Reason**. **Leave Approver** is filled with your manager.
4. Attach a document if needed (a medical report for sick leave), then tap **Save**.

The application is now **Open** and your manager is notified. You get a notification when it is
approved or rejected.

<p>
<img src="img/e-15-leave-form.png" alt="New Leave Application" width="280">
<img src="img/e-16-leave-saved.png" alt="Leave saved" width="280">
</p>

**View Leave History** lists all your applications and their status.

<img src="img/e-17-leave-list.png" alt="Leave History" width="280">

## 6. Expenses and advances

The **Expenses** tab shows what you claimed: pending, approved and rejected amounts, your recent
claims, and your advance balance.

<p>
<img src="img/e-18-expenses-dashboard.png" alt="Expense Claims" width="280">
<img src="img/e-19-expenses-dashboard-2.png" alt="Advance balance" width="280">
</p>

### Claim an expense

1. Tap **Claim an Expense**.
2. Tap **+** next to **Expenses**. Fill in the **Expense Date**, the **Expense Claim Type** (Travel,
   Food, Calls, Medical, Others), a **Description** and the **Amount**, then **Add Expense**. Repeat
   for each receipt.
3. Under **Attachments**, upload photos of the receipts.
4. Tap **Save**. The claim goes to your **Expense Approver** as *Draft*.

<p>
<img src="img/e-20-expense-item.png" alt="New Expense Item" width="280">
<img src="img/e-21-expense-claim-form.png" alt="New Expense Claim" width="280">
<img src="img/e-22-expense-claim-saved.png" alt="Claim saved" width="280">
</p>

Once approved, the claim shows *Approved & Unpaid* until finance pays it.

### Request an advance

Before a trip or a purchase: **Request an Advance**, fill in the **Purpose** and the **Advance
Amount**, then **Save**. Finance pays it, and you settle it later against your expense claims.

<img src="img/e-23-advance-form.png" alt="New Employee Advance" width="280">

## 7. Salary slips

The **Salary** tab shows the year-to-date net pay and one row per month: gross and net pay. Tap a month
to open the slip.

The slip has tabs: **Details**, **Earnings & Deductions** (basic, allowances, GOSI and other
deductions), **Net Pay Info** and more. **Download PDF** saves the slip.

<p>
<img src="img/e-24-salary-dashboard.png" alt="Salary Slips" width="280">
<img src="img/e-25-salary-slip.png" alt="Salary slip details" width="280">
<img src="img/e-26-salary-slip-earnings.png" alt="Earnings and deductions" width="280">
</p>

## 8. Notifications and profile

The bell lists what happened to your requests (approved, rejected) and reminders. **Mark all as
read** clears the dot.

Tap the circle with your initial for your profile: your employee, company, contact and salary
details, and **Log Out**.

<p>
<img src="img/e-27-notifications.png" alt="Notifications" width="280">
<img src="img/e-28-profile.png" alt="Profile" width="280">
</p>

---

## 9. Managers: approve team requests

On **Home**, tap **Team Requests**. It lists the leave applications and expense claims waiting for you,
and the attendance requests of your team.

<img src="img/m-01-team-requests.png" alt="Team Requests" width="280">

1. Tap a request. A sheet shows the details: for a leave, the dates, total days, the employee's
   balance and the reason.
2. Tap **Approve** or **Reject**. The employee is notified.

<p>
<img src="img/m-02-leave-action-sheet.png" alt="Leave request" width="280">
<img src="img/m-03-leave-approved.png" alt="Approved" width="280">
<img src="img/m-04-expense-action-sheet.png" alt="Expense claim" width="280">
</p>

Expense claims work the same way: check the lines and the total, then **Approve** or **Reject**.

Attendance requests (*Pending Manager*) too: tap one, then **Approve** or **Reject**.

---

## 10. HR: what each screen needs

Each screen of the app shows what is set up in the desk. When an employee sees an empty screen or an
error, check the line for it:

| Screen | Set up in the desk |
|---|---|
| Login | **Employee → User ID** set to the person's user, and the user has the **Employee** role |
| Check In | **HR Settings → Allow Employee Checkin from Mobile App**. With **Allow Geolocation Tracking** on, the phone must share its location |
| Attendance calendar | Attendance records: made from check-ins by the Shift Type's auto attendance, or marked by HR |
| Upcoming Shifts | A **Shift Assignment**, or **Default Shift** on the employee |
| Request a Shift | **Shift Request Approver** on the employee |
| Leave balance | A **Leave Allocation** for each leave type (or a **Leave Policy Assignment** that makes them) |
| Request a Leave | **Leave Approver** on the employee (required on this site) |
| Upcoming holidays | The employee's **Holiday List** (or the company's) |
| Claim an Expense | **Expense Approver** on the employee; on each **Expense Claim Type**, a default account for the company; the company's **Default Expense Claim Payable Account** |
| Request an Advance | The company's **Default Employee Advance Account**, of type *Receivable* |
| Salary slips | Submitted **Salary Slips**, and a **Payroll Period** covering the year (the screen filters by it; without one it shows no slips) |
