# ESP32 pull agent firmware (prototype)

Every 2 minutes: read the attendance device's new records over the LAN and post them to the site's
`/iclock/cdata`, like `tools/pull_from_device.py`. The settings live in the board's `zkcfg` flash
partition, written by the setup tool (`../flasher`), so one image (`zk-agent.bin`, built by CI)
serves every site. There is no Ethernet or OTA yet. Design and findings: `../README.md`.

Board: any ESP32-WROOM-32 DevKit (e.g. ESP32-DevKitC) with a USB data cable.

## Build and flash

To set up boards, use the setup tool (`../flasher/README.md`). To develop, compile the settings in:
`include/config.h` is used while the board's `zkcfg` partition is empty (a board the setup tool
wrote keeps using its settings; erase it first: `pio run -e esp32dev -t erase`).

```bash
python3 -m venv ~/.venvs/pio && ~/.venvs/pio/bin/pip install platformio   # once
cd deploy/esp32/firmware
cp include/config.example.h include/config.h    # Wi-Fi, device IP, Comm Key, site URL, since
~/.venvs/pio/bin/pio run -e esp32dev -t upload   # board on USB; first build downloads the toolchain
~/.venvs/pio/bin/pio device monitor              # serial log, 115200
```

If the board is not found, try another USB cable (many are charge-only) and check that your user
can open `/dev/ttyUSB0`: add it to the `uucp` group (Arch) or `dialout` group (Debian/Ubuntu),
then log out and in.

A healthy log:

```
zk pull agent: device 192.168.1.201 -> https://erp.example.com every 120s
wifi: connected, IP 192.168.1.77
sync: sent 7 punch(es)
```

## Site and HTTPS

- The site must be reachable from the office Wi-Fi.
- Use `https://`: over `http://` the device serial number, the only thing the site checks, travels
  in clear text.
- With `config.h`, set `SITE_ROOT_CA` to the site's root certificate (PEM; the setup tool fetches it itself). To see which root the site uses:
  `openssl s_client -connect erp.example.com:443 -showcerts </dev/null`. Include every root it may
  move to (for Let's Encrypt: "ISRG Root X1", "ISRG Root X2", "Root YE" and "Root YR" from
  letsencrypt.org/certificates, concatenated): without OTA, a missing root means reflashing over USB.
- The ZK Device must exist and be enabled on the site; until then the log shows
  `the site answered 403 (is the ZK Device enabled?)`.

## How it works

- `src/settings.*`: the settings, from the `zkcfg` partition (`partitions.csv`) or `config.h`. Keys
  and types must match `../flasher/zk_flasher.py` (`settings_image`); bump `SETTINGS_VERSION` in both
  when they change.

- `lib/zk_protocol`: protocol maths (checksum, Comm Key, time, line format); unit-tested on a PC
  with values from `../zk_reference.py`: `pio test -e native`.
- `src/zk_device.*`: the TCP conversation with the device; reads records by index, in 4000-byte
  chunks.
- `src/sync.*`: sends records after the last sent one; its index and fingerprint are kept in NVS
  flash, so it resumes after a power cut, follows the log when a full device drops old records,
  and starts over when the log was cleared. It also sends the device's user list (OPERLOG USER
  lines, so the site shows the names typed on the device) after boot, when the user count changes
  and every 30 runs. `../zk_reference.py --sync` runs the same algorithm from a PC
  (`--users` prints the user list).
- `src/site.*`: heartbeat GET, ATTLOG and OPERLOG POSTs, and the report sent when the device cannot be
  read (`/iclock/agentstatus?ID=<serial>&error=...`; the serial is kept in NVS so the report also works
  right after a restart). The site then shows *Board online, device not answering* with the reason.
- `src/main.cpp`: settings, Wi-Fi, the 2-minute loop, a restart after 30 runs in a row without network
  (Wi-Fi down, the site unreachable, or no TCP answer from the attendance device; other failures
  don't trigger restarts), and a restart every 6 hours whatever happens (between runs, so nothing is
  lost; the log shows `restarting: every 6 hours`). A watchdog restarts the board if a run makes no
  progress for 15 minutes (no data from the device, no answer from the site).
