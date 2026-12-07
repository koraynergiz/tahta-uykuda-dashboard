# Architecture

## Components

| Component | Runs where / as | Job |
|---|---|---|
| **Agent** (`agent/service.py`) | each smartboard, systemd system service, user `tahta-uykuda` | timetable + rules + ML → decision; records samples; suspend + RTC alarm; local SQLite; syncs with server |
| **Session helper** (`session/helper.py`) | inside the logged-in desktop session (XDG autostart) | measures idle time, media, presentations; turns display off/on; reports to the agent over a Unix socket |
| **Teacher panel** (`session/panel_qt.py`) | same process as the helper (PyQt5) | moon button with Teacher Mode buttons; countdown card with *Cancel* |
| **Server** (`server/`) | one school computer (or the pilot board itself) | REST API, web dashboard, timetables, users, reports, model training, demo simulation |
| **Dashboard** (`frontend/`) | browser | 9 pages; talks only to the REST API |

Why split agent and helper? Suspend and the RTC alarm need system permissions, but idle time, media and the display belong to the user's
session. The agent therefore runs as an unprivileged system user (survives logins/logouts). Each user session runs its own small
helper. If no helper is connected (login screen), the agent never shows or waits on a countdown it cannot display. In uncertain
cases it **stays awake**.

## One decision, step by step (`decision.decide`)

1. Already asleep? → wake if a teacher overrode, the lesson is ≤ `wake_lead_min` away, or someone touched the board.
2. Teacher **sleep now** → sleep. Any other active teacher override → stay awake.
3. Media playing / presentation or protected app / sleep inhibitor → stay awake.
4. Idle sensor unknown during the school day → stay awake (never assume an empty room).
5. Idle shorter than required for this phase (lesson 20 min, break 4 min, outside 10 min; ×2 if a person just woke the board) → stay awake.
6. Next lesson closer than `wake_lead + min_sleep_window` → stay awake (avoids pointless sleep/wake cycles).
7. Unusual activity for this time slot → stay awake.
8. ML probability *p* of use in the next 10 min: `p ≥ 0.35` stay · `0.15 ≤ p < 0.35` countdown · `p < 0.15` sleep. Without a model:
   countdown during the school day, sleep after hours.
9. Lesson time is always downgraded to *countdown*.
10. Mode: **suspend** if the gap is ≥ 45 min, suspend is supported **and** the RTC alarm can be programmed and read back. Otherwise
    **display off** (touch wakes it instantly).

## Data model (SQLite, `db.py`)

`boards`, `classrooms`, `periods`, `holidays`, `schedule_overrides`, `samples` (1/min/board), `decisions`, `power_events` (sleep
intervals, saved Wh, interrupted flag), `overrides` (teacher), `feedback` (wrong-decision reports), `measurements` (wattmeter),
`model_runs` (reports + exported model), `commands` (server → board), `settings`, `audit_log`, `sync_state`.

Every energy-related row has `source = real | demo`, so simulation data can never mix with experiment data.

## Scaling path

1. **Single board**: agent only (`server_url` empty). Timetable imported with `tahta-uykuda import-schedule`. A nightly timer trains the
   local model.
2. **School**: one server. Boards send heartbeats every 5 s with anonymous samples. Admins see all boards, push the timetable, send
   Teacher-Mode commands and train one school model. Boards download it. Inference stays local (`LiteForest`, no scikit-learn in RAM).
3. **Province / nation** (future, needs institutional approval): servers would export only *aggregate* statistics (kWh saved per day,
   board count). Updates would come through an authorised, signed APT repository (see DEPLOYMENT.md).
