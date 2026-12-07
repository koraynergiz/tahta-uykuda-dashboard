# Development stages

| # | Stage | Status |
|---|---|---|
| 1 | Functional simulation and dashboard | ✅ done (demo mode, 9 dashboard pages) |
| 2 | Timetable-based energy management | ✅ done (rules engine, timetable UI, CSV import, holidays, overrides) |
| 3 | Anonymous activity data collection | ✅ code done · ⚠️ sensors need testing on ETAP (HARDWARE_TEST §2–3) |
| 4 | Machine-learning predictions | ✅ done (training, quality gate, LiteForest, explanations, feedback learning) · real model after pilot data |
| 5 | Linux power management | ✅ code done · ⚠️ display-off/suspend/RTC need ETAP testing (§4–6) |
| 6 | Hardware compatibility testing | ⏳ to do on the school's boards (docs/HARDWARE_TEST.md) |
| 7 | Energy measurement and reporting | ✅ software done · ⏳ wattmeter pilot (docs/PILOT_EXPERIMENT.md) |
| 8 | Installation and deployment packages | ✅ scripts written · ⏳ build and install the .deb on Pardus |

Ideas after the pilot: per-classroom models when enough data exists, a holiday calendar imported from the MEB calendar, and
fleet-wide aggregate statistics.
