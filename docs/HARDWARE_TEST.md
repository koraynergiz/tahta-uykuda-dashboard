# Hardware compatibility test (Pardus ETAP)

> ⚠️ None of these steps has been run on ETAP hardware by the developers yet. Fill in the result table and keep it for your report.
> Do the tests with a teacher's permission, outside lesson time, with all work saved.

## 0. Install
```bash
sudo ./scripts/install-board.sh dist/tahta-uykuda_0.1.0_all.deb
cat /etc/os-release           # write down the exact Pardus ETAP version
```

## 1. Detection (no changes to the system)
```bash
tahta-uykuda detect > ~/detect.json
```
Check `summary`: `display_off`, `suspend`, `rtc_wake`, and the `sensors.idle_method` (`mutter`, `xss` or `xprintidle`).

## 2. Idle sensor
Do not touch the board for 30 s, then run `tahta-uykuda detect | grep idle_s`. Expect ≈ 30. Touch the board and run it again. Expect ≈ 0.
If `idle_method` is `none`, install `xprintidle` or `libxss1`, or report the desktop environment.

## 3. Media detection
Play a video in the browser, then `tahta-uykuda detect | grep media_playing` → `true`. Repeat with VLC and the EBA player.

## 4. Display off/on
Set `mode = "display_only"` in `/etc/tahta-uykuda/config.toml`, restart the agent, and wait for a break (or set
`min_idle_break_min = 1` temporarily). Expect: the countdown card appears; after 30 s the screen goes dark; one touch brings it back.
**Measure the board's power with the wattmeter while the display is off** and write it in `energy.display_off_w`.

## 5. RTC alarm write/read (as the service user)
```bash
sudo -u tahta-uykuda tahta-uykuda detect --rtc-test | grep -A4 rtc_selftest     # expect "ok": true
```
If it fails, check that `/lib/udev/rules.d/90-tahta-uykuda-rtc.rules` was applied: `ls -l /sys/class/rtc/rtc0/wakealarm`.

## 6. Real suspend + timed wake (the important one)
```bash
sudo -u tahta-uykuda tahta-uykuda hwtest --seconds 120 --yes
```
Expect the board to suspend and **wake by itself after about 2 minutes**, with `"ok": true, "woke_near_alarm": true`.
Then check that open applications (a LibreOffice document, the browser) are still there, and that the touchscreen and Wi-Fi work.
Repeat 5 times. Measure suspended power with the wattmeter → `energy.suspend_w`.

## 7. Enable full mode only if 1–6 passed
`mode = "full"`, `sudo systemctl restart tahta-uykuda-agent`, watch `journalctl -u tahta-uykuda-agent -f` for one school day.

| Test | Board model | ETAP version | Result | Notes |
|---|---|---|---|---|
| 1 detect | | | | |
| 2 idle | | | | |
| 3 media | | | | |
| 4 display off | | | | W = |
| 5 RTC write | | | | |
| 6 suspend+wake ×5 | | | | W = |
