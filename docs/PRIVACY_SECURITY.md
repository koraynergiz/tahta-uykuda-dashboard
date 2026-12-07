# Privacy & security

## Collected (anonymous technical data only)
Timestamp, timetable phase, seconds since the last input, **number** of interaction bursts per minute, media playing yes/no,
presentation/protected app open yes/no (matched on process *names* from a configurable list), board power state, decisions,
teacher button presses (no names).

## Never collected
Student or teacher names (dashboard users are school staff accounts), camera, microphone, screenshots, window titles or content,
typed text, touch coordinates, passwords, lesson content, browsing history. The code has no camera/microphone/screenshot
capability at all.

## Retention
Raw samples, decisions and logs older than `privacy.retention_days` (default 180) are deleted daily (server) and on `tahta-uykuda purge`.

## Access control
Roles: **viewer** (read), **teacher** (+ Teacher Mode, feedback), **admin** (+ timetables, boards, settings, users, measurements,
training). Passwords are PBKDF2-SHA256 (200 000 rounds). Login tokens are HMAC-signed and expire after 12 h. Login is rate-limited
(5 failures / 5 min). Every admin action goes to the audit log. Boards authenticate with a per-board random token (only its hash is stored).

## Least privilege on the board
- The agent runs as system user `tahta-uykuda`, not root. The systemd sandbox uses `ProtectSystem=strict`, `NoNewPrivileges`,
  CPU 10 % and RAM 150 MB caps.
- polkit allows that user **only** `suspend` (never power-off/reboot).
- A udev rule gives its group write access **only** to `/sys/class/rtc/rtc0/wakealarm`.
- The local socket accepts only Teacher-Mode level commands. Unknown commands are rejected.
- Suspend keeps RAM powered, so open applications and unsaved work are preserved. The software never shuts the computer down
  (an automated test searches the code for shutdown/poweroff/reboot calls).

## Recommendations for deployment
Put the server behind HTTPS (e.g. nginx with the school certificate), restrict port 8080 to the school network, and change the
initial admin password immediately.
