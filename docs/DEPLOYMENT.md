# Deployment

## Build the Debian package (on Pardus / Debian)
```bash
./packaging/build-deb.sh            # → dist/tahta-uykuda_0.1.0_all.deb
```
Contents: Python package → `/usr/lib/python3/dist-packages`, CLI `/usr/bin/tahta-uykuda`, dashboard `/usr/share/tahta-uykuda/web`,
systemd units, polkit rule, udev rule, XDG autostart for the teacher panel, `/etc/tahta-uykuda/config.toml` (conffile, kept on upgrade).
`postinst` creates the `tahta-uykuda` system user and enables the **agent in observe mode** plus the nightly training timer.
Dependencies come from Debian (`python3-sklearn`, `python3-fastapi`, …), so **no internet connection is needed at runtime**.

## School server
On one computer that is always on (or on the pilot board): install the same package, then
```bash
sudo systemctl enable --now tahta-uykuda-server
sudo cat /var/lib/tahta-uykuda/initial-admin-password.txt
```
Open `http://<server>:8080`, change the password, create classrooms, import the timetable and add boards. Copy each board's
`board_id`/`token`/`server_url` into that board's `config.toml`.

## Authorised central updates
Publish the `.deb` in a **signed APT repository** run by the authority (e.g. MEB/YEĞİTEK's existing ETAP update channel). Boards
then update with the normal Pardus updater. Package signing gives authenticity. The project deliberately contains **no self-update
code**, because a private auto-updater on 620 000 school computers would be a security risk. Nationwide use requires institutional
approval, a security audit and hardware validation on every board model.

## Supported board models
Board-specific values (watts, capabilities) are stored per board (`boards.active_w`, …, `capabilities_json`). A new model needs one
HARDWARE_TEST.md run and its wattmeter values.
