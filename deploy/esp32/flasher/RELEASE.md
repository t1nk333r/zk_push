Setup tool for the ESP32 pull agent: flashes a board with the firmware and its settings (site, Wi-Fi, attendance device) from a window. One firmware image (`zk-agent.bin`, included) serves every site.

**Download** `zk-agent-setup-windows.zip` (Windows) or `zk-agent-setup-linux.zip` (Linux), unzip, and keep `zk-agent.bin` next to the app. Instructions: `README.md` in the zip.

**New in version 6**
- New board firmware: when the board reaches the site but not the attendance device, it tells the site why (for example `cannot reach the device (TCP 4370)`). With zk_push 0.5.3 or later the ZK Device form then shows *Board online, device not answering* and the reason, instead of a plain *Offline*. Older sites ignore the report. Run **Install firmware + settings** once on each board.

**New in version 5**
- New board firmware: the board restarts itself every 6 hours (between two runs, so no punch is lost), and a watchdog restarts it if a run is stuck for 15 minutes. A board that stopped sending until someone unplugged it now recovers on its own. To get it, run **Install firmware + settings** once on each board.

**New in version 4**
- A saved Wi-Fi password with `:` or `\` in it is filled in correctly on Linux (version 3 wrote it to the board with extra `\` characters, so the board could not join the network).
- Refuses a Wi-Fi password longer than 63 bytes (Arabic and other non-English letters take 2 or more bytes each), a site address written `HTTPS://` in capitals (the board would not use HTTPS), certificate files too large for the board, and a cut-short `zk-agent.bin` (version 3 flashed it and reported success, leaving a board that does not start).

**New in version 3**
- Linux: *Get certificate* and *Check for updates* work on Arch, Fedora, openSUSE and other distributions that are not Debian or Ubuntu. Version 2 failed there with `CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate`, because the app's built-in OpenSSL looked for this computer's trusted certificates only where Debian keeps them. Version 2 cannot download version 3 on those systems for the same reason: replace it by hand, or start it once as `SSL_CERT_FILE=/etc/ssl/cert.pem ./zk-agent-setup` and use *Check for updates*.

**New in version 2**
- The app updates itself: it looks for a newer version when it starts (or on *Check for updates*), asks, checks the download against the release's checksums, and restarts. Version 1 has no updater: replace it by hand once.
- A board plugged in after the window opened shows up by itself (the first time on a PC, Windows takes a minute to install the USB driver).
- With no port on Windows, the app says why: the board's driver is missing (with its download), or Windows sees no board (usually a charge-only cable).
- Version and copyright in the window and in the .exe's properties.

Windows: the app is not signed, so SmartScreen warns: More info → Run anyway.

This is not a zk_push app release.

Copyright (c) 2026 Abdulrahman Aloqayli. MIT License.
