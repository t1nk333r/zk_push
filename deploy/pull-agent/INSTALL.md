# ZK pull agent

Reads a ZKTeco device's attendance log over the LAN every 2 minutes and sends new punches to an
ERPNext site running zk_push. For devices whose COMM. menu has no *Cloud Server Setting* (ADMS).

Run it on an always-on machine on the same network as the device. It needs to reach the device
(TCP 4370) and the site (HTTPS); nothing needs to reach it.

## Before you start

1. On the device, note the IP (Menu → COMM. → Ethernet) and make it static. Note the Comm Key
   (COMM. → PC Connection) if one is set.
2. On the site, the device appears under **ZK Device** after the agent's first run. Set
   *Ignore Punches Before*, set **Allowed IP Addresses** to the public address of the machine
   running the agent (the site sees the agent, not the device), or tick **Accept from any
   address**, then tick **Enabled**. Until then the agent logs `HTTP 403`.
3. To skip old years entirely, set `SINCE=2026` in `.env` (or `--since 2026`): punches before it
   are never sent. The device's whole log is still read over the LAN each run; only the upload
   is limited.

## Docker package (`zk-pull-agent-<version>-amd64|arm64.tar.gz`)

Use `amd64` for a normal PC or server, `arm64` for a Raspberry Pi 4/5 (64-bit OS).

```bash
tar xzf zk-pull-agent-<version>-<arch>.tar.gz
cd zk-pull-agent-<version>-<arch>
docker load -i image.tar.gz
cp .env.example .env        # set DEVICE_IP, SITE_URL, COMM_KEY
chmod 600 .env              # it holds the Comm Key
docker compose up -d
docker compose logs -f
```

With internet access you can skip the package: copy `compose.yaml` and `.env.example` from the
repository, set `ZK_PULL_IMAGE=ghcr.io/t1nk333r/zk-pull-agent` and `ZK_PULL_TAG=<version>` (for
example `0.3.2`) in `.env`, and `docker compose up -d` pulls the image (amd64 and arm64). `latest`
is the newest release; `edge` is the unreleased main branch, not for production.

It restarts on boot. To update: load the new image, copy your `.env` into the new folder (or keep
using the old one), set `ZK_PULL_TAG`, then `docker compose up -d`. The state (which punches were
sent) is kept in the `<ZK_PULL_NAME>_state` volume, so keep `ZK_PULL_NAME` the same; stop the old
folder's agent first (`docker compose down` there) so two agents never pull the same device. For a
second device, use a separate folder with a different `ZK_PULL_NAME`.

Other tools in the image (they take the Comm Key from `.env` too):

```bash
docker compose run --rm -T --entrypoint python zk-pull /app/backfill_from_device.py <ip> <site> --dry-run
docker compose run --rm -T --entrypoint python zk-pull /app/export_device_users.py <ip> > users.csv
```

## Python package (`zk-pull-agent-<version>-python.zip`), e.g. Windows

Needs Python 3.10+.

```bash
pip install -r requirements.txt
export ZK_COMM_KEY=<n>      # Windows: set ZK_COMM_KEY=<n>
python pull_from_device.py <device_ip> https://erp.example.com --since 2026
```

`--comm-key <n>` works too, but anyone on the machine can see it in the process list; the
`ZK_COMM_KEY` environment variable keeps it out of there.

On Windows, set `ZK_COMM_KEY` as a user environment variable (System Properties → Environment
Variables) for the account that runs the task, rather than putting the key in the task's command
line, then add a Task Scheduler task that runs every 5 minutes:
`python C:\zk-pull\pull_from_device.py <device_ip> https://erp.example.com --since 2026 --once`
(`--once` exits 1 if the pull failed, so failures show in the task history.)
