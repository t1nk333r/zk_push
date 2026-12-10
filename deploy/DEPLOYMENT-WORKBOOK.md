# Deployment workbook: zk_push v0.5.2

A rollout from an older zk_push to v0.5.2 on a test site and a production site that share one bench:
update both, collect punches from the office device with the ESP32 board, and switch on the pay
period lock and manager approval. Every step is done by you; nothing here runs by itself. Tick each
box as you go.

| | Test | Production |
|---|---|---|
| Site | the test site | the production site |
| zk_push now | installed, older version | installed, older version |
| Server | the same server and bench for both | |
| Attendance device | a push-less ZKTeco (tested: MB20-VL) on the office LAN, TCP 4370 | |
| Punches reach the site by | the ESP32 board (Part C), or the Python pull agent | |

Order: the server update (Part A) covers both sites at once. The board (Part C) and the HR workflow
(Part D) go to the test site first, and to production after a day without problems.

Set these once in the shell on the server, with your own values; the commands below use them. The
site names are the folder names under `sites/` (check with `ls sites` in A1), not always the address
in the browser.

```bash
TEST=test.example.com          # the test site
PROD=erp.example.com           # the production site
BENCH_USER=frappe              # the user that owns the bench
cd /home/$BENCH_USER/frappe-bench
```

On frappe_docker, run the `bench` commands as `docker compose exec backend bench …` in the folder of
the sites' `compose.yaml`.

---

## Part A: update the server to v0.5.2

Both sites share `apps/zk_push`: checking out v0.5.2 changes the code of both at once, so migrate
**both** sites straight after (A5). A site running the new code on an old database fails on the new
fields. Do it at a quiet time: the restart takes every site offline for a few seconds; devices and
the board resend what did not get through.

- [ ] **A1. See what runs now.**
  ```bash
  git -C apps/zk_push describe --tags          # the version on disk
  git -C apps/zk_push remote -v                # the remote name: upstream (bench) or origin
  ls sites                                     # the site folder names
  bench --site $TEST list-apps
  bench --site $PROD list-apps
  ```
- [ ] **A2. Back up both sites.**
  ```bash
  bench --site $TEST backup --with-files
  bench --site $PROD backup --with-files
  ```
- [ ] **A3. Remove the old upgrade agent**, if it was ever installed (zk_push no longer upgrades from
  the site; the agent still runs every minute with a sudo rule):
  ```bash
  sudo -u $BENCH_USER crontab -l | grep zk-push-upgrade     # nothing printed: skip the rest of A3
  (sudo -u $BENCH_USER crontab -l | grep -v zk-push-upgrade.sh) | sudo -u $BENCH_USER crontab -
  sudo rm -f /etc/sudoers.d/zk-push-upgrade /home/$BENCH_USER/zk-push-upgrade.sh /home/$BENCH_USER/zk-push-release-signers
  rm -f sites/.zk_push_upgrade_agent sites/.zk_push_upgrade.needs_attention
  ```
- [ ] **A4. Get v0.5.2.** A release is a tag, not a branch (`git branch -a` never shows it), so
  fetch it by name. Use the remote name from A1.
  ```bash
  cd apps/zk_push
  git fetch --depth 1 upstream tag v0.5.2
  git checkout v0.5.2                          # "detached HEAD" is normal for a tag
  cd ../..
  ```
  Docker instead: build an image with the release from the image the sites use now (without an
  older zk_push in it), set it on **every** service, then `docker compose up -d`:
  ```bash
  git clone --depth 1 --branch v0.5.2 https://github.com/t1nk333r/zk_push && cd zk_push
  docker build -f deploy/Containerfile --build-arg BASE_IMAGE=IMAGE -t IMAGE-zkpush-0.5.2 .
  ```
- [ ] **A5. Migrate both sites, then restart.**
  ```bash
  bench --site $TEST migrate
  bench --site $PROD migrate
  sudo supervisorctl restart frappe-bench-web: frappe-bench-workers:     # or: bench restart
  ```
  Docker: the two migrates, then `docker compose restart backend queue-short queue-long scheduler`.
- [ ] **A6. Keep `bench update` away from zk_push** (once):
  ```bash
  bench exclude-app zk_push
  ```
  `bench update` fails on an app checked out at a tag, after it has already put every site in
  maintenance mode. Excluded, it updates the other apps and leaves zk_push to these steps.
- [ ] **A7. Check.**
  ```bash
  bench --site $TEST list-apps                 # zk_push 0.5.2
  bench --site $PROD list-apps                 # zk_push 0.5.2
  curl -s -w "  HTTP %{http_code}\n" https://$TEST/iclock/cdata    # ERROR: invalid SN  HTTP 400
  curl -s -w "  HTTP %{http_code}\n" https://$PROD/iclock/cdata
  ```
  `list-apps` shows what the last finished migrate recorded: an old version there means the migrate
  did not run or failed. A `404` from `curl` means zk_push is not active on that site (or the site's
  address differs from its folder name: use the address there).
- [ ] **A8. Check the desk** on each site. Press **Ctrl + Shift + R** once so the browser drops its
  cached forms. **ZK Push Settings** has an *Attendance Period Lock* section (still off); **ZK Time
  Card** opens; **ZK Push Update** is gone.

If every site shows **503 *Updating*** after an update, an update stopped halfway and left
maintenance mode on. Find where it is set and clear it, then finish the update (A5):

```bash
grep -H maintenance_mode sites/*.json sites/*/site_config.json
bench set-config -g maintenance_mode 0 && bench set-config -g pause_scheduler 0             # whole bench
bench --site $PROD set-maintenance-mode off && bench --site $PROD scheduler resume          # one site
```

---

## Part B: site settings that decide whether punches become Attendance

Once per site (test first). Without these, punches arrive but checkins fail or no Attendance is made.

- [ ] **B1. Shift Types.** On each **Shift Type** staff use:
  - **Enable Auto Attendance** ✓, with *Process Attendance After* set;
  - **Automatically update Last Sync of Checkin** ✓. HRMS only marks shifts that ended before *Last
    Sync of Checkin*. Never type a date into that field by hand: HRMS then marks days before the
    shift is over, and a clock out that arrives later is left out of the day;
  - *Determine Check-in and Check-out*: **Alternating entries** (a wrong key press does not matter).

  Then assign the shift to everyone (Shift Assignment, or Default Shift on the Employee).
- [ ] **B2. Geolocation.** If **HR Settings → Allow Geolocation Tracking** is on, HRMS refuses every
  checkin without coordinates ("Latitude and longitude values are required"). Either untick it, or
  put the office's coordinates on the ZK Device (C4). In Google Maps, right-click the building and
  click the numbers at the top of the menu: latitude first, longitude second.
- [ ] **B3. Map employees.** Set **Employee → Attendance Device ID** to each person's user ID on the
  device, or use **ZK Unmatched Users → Map** once they have punched. Punches of unmapped users wait
  as *Unmatched* and go through as soon as the ID is set.

---

## Part C: the ESP32 board, test site first

The board reads the office device over the LAN and sends new punches to the site every 2 minutes.
It is set up with the **ESP32 setup tool** (no PlatformIO, no `config.h`).

- [ ] **C1. One reader per device.** The device serves one connection at a time. Stop anything else
  reading it: the Python pull agent (`docker compose down` in its folder, or
  `systemctl disable --now zk-pull`), ZKTime software.
- [ ] **C2. Get the setup tool**: `zk-agent-setup-linux.zip` or `-windows.zip` from the release
  [esp32-setup-6](https://github.com/t1nk333r/zk_push/releases/tag/esp32-setup-6). Unzip; keep
  `zk-agent.bin` next to the app.
  - Linux: `chmod +x zk-agent-setup`; your user must be in `uucp` (Arch) or `dialout` (Debian/Ubuntu),
    then log out and in.
  - Windows: SmartScreen warns (unsigned app): More info → Run anyway. No port for the board: install
    the CP210x or CH340 driver; the tool says which.
- [ ] **C3. Fill in the form**, with the board plugged in by a USB **data** cable:

  | Field | Value |
  |---|---|
  | Site address | `https://` and the test site's address, then **Get certificate** (for Let's Encrypt it takes all four roots) |
  | Wi-Fi | the office's **2.4 GHz** network (5 GHz-only networks do not work); the password is filled in if this computer has it saved |
  | Device IP / Port | the device's address (Menu → COMM. → Ethernet) / `4370` |
  | Comm Key | the device's (Menu → COMM. → PC Connection); 0 if none |
  | Send punches from | the first punch date the site should get; older punches are never sent |

  Then **Install firmware + settings**. If it hangs on `Connecting...`, hold the board's **BOOT**
  button until writing starts. The board restarts and its log follows:

  ```
  board: settings: from the setup tool
  board: wifi: connected, IP 192.168.1.77
  board: the site answered 403 (is the ZK Device enabled?)      (first contact: do C4)
  ```

  | Log line | Meaning / fix |
  |---|---|
  | `wifi: not connected` | wrong Wi-Fi name or password, or a 5 GHz-only network |
  | `cannot reach the device (TCP 4370)` | board not on the device's LAN, device off, or another reader connected (C1) |
  | `device did not answer in time` | usually another reader connected (C1) |
  | `device refused the connection` | wrong Comm Key |
  | `the site answered 403 (is the ZK Device enabled?)` | expected on first contact: C4 |
  | `the site answered 404 (is zk_push installed ...)` | Part A not done on this site |
  | `the site answered -1 (not reachable)` | no internet, or the certificates: Get certificate again and **Write settings only** |
  | `could not tell the site (...)` | the device did not answer and the report to the site failed too: see the line before it |
  | `HTTP 200 but not the site's OK` | wrong site address, or a captive portal on the Wi-Fi |

- [ ] **C4. Enable the device on the site.** On first contact the site registers it as *disabled*.
  In the desk, **ZK Device** → the new device (named after its serial number):
  - **Ignore Punches Before**: the first date to import (a second guard after *Send punches from*);
  - **Allowed IP Addresses**: the office's public address. Confirm it yourself (from a computer in
    the office, open a "what is my IP" page): *Last IP* on the form shows the last address that used
    this serial number, and anyone who knows the serial can set it. Or tick **Accept from any
    address**; the site refuses to enable a device without one of the two;
  - **Checkin Log Type**: *From Device Status* sets IN / OUT from the key pressed; *Leave Blank*
    lets the Shift Type alternate;
  - **Latitude / Longitude**: only if geolocation tracking is on (B2);
  - a name and branch; **Enabled** ✓ → Save.

  The next run (within 2 minutes) sends the user list and the punches.
- [ ] **C5. Check.**
  - ZK Device form: **Online**, *last seen* under 2 minutes ago, counts rising.
  - **ZK Device User**: one row per device user, with the names typed on the device.
  - **Live punch**: punch on the device; within 2 minutes it is a **ZK Punch**, *Created* (an Employee
    Checkin) if that user is mapped, *Unmatched* if not, *Error* with the reason otherwise.
- [ ] **C6. Soak for a day.** The device stays **Online** and the day's punches all arrive. Weak
  Wi-Fi shows as long gaps in *last seen*: move the board closer to the access point.
- [ ] **C7. Move the board to production.** In the setup tool: the production site's address, **Get
  certificate**, *Send punches from* the go-live date, **Write settings only**. The board starts over
  for the new site by itself (no erase needed). Then C4 and C5 on production, with *Ignore Punches
  Before* on the go-live date.
- [ ] **C8. Close the test side.** On the test site untick **Enabled** on the ZK Device, so nothing
  else can post as this device there.

---

## Part D: the pay period lock and manager approval, test site first

What it does: justifications (Attendance Requests) go to the employee's manager; the pay period
(17th to 16th) locks two days after the 16th; what the manager has not decided by then goes to HR;
the time card of a closed period is frozen; employees and managers are reminded on the 16th.
Nothing changes until D3.

- [ ] **D1. Users and managers.** Every employee who sends justifications needs a user (Employee →
  **User ID**) and **Reports To** set. Managers need the **Employee** role. An employee without a
  manager with a user goes straight to HR.
- [ ] **D2. Roles** (User → Roles, or from the shell):
  ```bash
  bench --site $PROD execute frappe.utils.user.add_role --args '["hr.person@example.com", "Attendance Period Manager"]'
  ```
  - **Attendance Period Manager**: the HR staff who decide justifications after the lock and may
    close or reopen a period.
  - **IT**: the IT staff; what System Manager and HR Manager may do in the attendance backend.

  The user logs out and in to pick up a new role.
- [ ] **D3. Switch it on.** **ZK Push Settings → Attendance Period Lock**: *Period End Day* 16, *Lock
  After* 2, tick **Manager Approval for Attendance Requests** and **Lock Closed Periods** → Save.
  Within the hour the last finished period locks (its justifications are frozen and its time cards
  saved).
- [ ] **D4. Walk through it once** on the test site with three people: an employee, their manager,
  and an Attendance Period Manager.
  1. Employee: new **Attendance Request** for a working day in the open period → Save (the
     *Approver* is their manager) → **Actions → Send for Approval** → *Pending Manager*.
  2. Manager: the bell shows "… asks you to approve a justification" → open it → **Actions →
     Approve**. The request is *Approved* and the day's Attendance is corrected.
  3. Employee: a request for a day in a closed period is refused ("Period Closed").
  4. Attendance Period Manager: **ZK Push Settings → Change Locked Through** shows the lock; a
     request in *Pending HR* offers Approve / Reject.

  Then the same on production (D1 to D3).

The monthly rhythm once it is on:

| When | What happens |
|---|---|
| Any day | Employees send justifications; managers approve or reject them from the bell |
| 16th, 09:00 | Employees with One Punch or Absent days not yet justified, and managers with requests waiting, get a notification |
| 18th, first hour after midnight | The 17th–16th period locks (the hourly job): undecided requests go to **Pending HR** (HR is notified and the notice opens the list), and each employee's time card is saved |
| After the lock | Only HR Manager, Attendance Period Manager, IT and System Manager can change requests of that period. A request HR approves updates the saved time card |
| Exceptions | **Change Locked Through** (a period end: the 16th) reopens or closes periods by hand. Reopening deletes the saved time cards after it; the next close saves them again |

---

## Part E: rollback

- **Stop uploads at once:** untick **Enabled** on the ZK Device. The board gets 403 and keeps
  retrying; nothing is lost (punches stay on the device and are sent once it is enabled again).
- **Turn off the HR workflow:** untick **Lock Closed Periods** and **Manager Approval** in ZK Push
  Settings. Requests keep their state; without the workflow HR submits them as before.
- **Move the board back:** the previous site address in the setup tool, **Write settings only**. The
  site ignores punches it already has.
- **Undo the update:** restore the A2 backups
  (`bench --site <site> restore <database.sql.gz> --with-public-files … --with-private-files …`),
  check out the previous tag in `apps/zk_push`, and restart.

## Part F: daily operation

- **New employee:** enrol on the device, then set their **Attendance Device ID**, or use **ZK
  Unmatched Users → Map** once they have punched. For the HR workflow also their **User ID** and
  **Reports To** (D1).
- **Punches that arrive late** (board offline, a re-upload): HRMS has already marked the day (Absent,
  or Present without a clock out) and does not change it. Cancel that Attendance, untick *Skip Auto
  Attendance* on the day's checkins, and click **Mark Attendance** on the Shift Type.
- **Board unplugged or power cut:** nothing is lost; it continues where it stopped.
- **Device log cleared or replaced:** the board notices and resends from *Send punches from*; the site
  ignores what it already has.
- **New Wi-Fi password or device IP:** fill in the setup tool, **Write settings only**.
- **Send older punches again:** an earlier *Send punches from*, tick **Send all punches again**,
  **Write settings only**.
- **Next zk_push release:** Part A with the new tag (the README's Update section has the same steps).

## Security

- The device serial number is the only thing the site checks: anyone who knows it can post punches
  as this device. Keep it out of tickets, chats and public repositories; keep **Allowed IP
  Addresses** set and the ZK Device disabled on any site the board does not use (C8).
- The board keeps the Wi-Fi password and Comm Key in its flash in plain text: give it its own or a
  guest Wi-Fi network and mount it where people cannot reach it.
- **IT** and **Attendance Period Manager** can change closed periods; give them only to people you
  would trust with that.
