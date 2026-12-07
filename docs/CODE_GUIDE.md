# Code guide for beginners

Read the files in this order. Each one starts with a "Beginner note".

1. **`backend/tahta_uykuda/schedule.py`**: How do we know whether it is lesson time? `Timetable.state_at(datetime)` returns the
   phase (lesson, break, lunch …) and the minutes until the next lesson. Breaks are the gaps between periods.
2. **`decision.py`**: The brain. One function, `decide(...)`, read from top to bottom. Each `return` is one rule. Tests:
   `tests/test_decision.py` (one test per rule, good for learning).
3. **`energy.py`**: The formula `kWh = boards × (active W − sleep W) × hours × days / 1000` plus documented factors.
4. **`ml/features.py`**: Turns a minute of data into numbers (features) and creates the answer (label): *"was the board used in
   the next 10 minutes?"*.
5. **`ml/train.py`**: Splits data by **days** (older days to learn, newer days to test), trains a Random Forest, computes real
   metrics, applies the safety quality gate.
6. **`ml/lite.py`**: Copies the trained trees into plain Python lists, so a board can predict without loading scikit-learn.
7. **`simulation.py`**: The virtual school. `_step_minute()` simulates one minute for each board using the same `decide()`.
8. **`agent/service.py`**: The real board service. Compare `tick()` with the simulation. They are almost the same.
9. **`platform/`**: The only code that talks to Linux (D-Bus, `/sys/class/rtc`, `xset`). Everything detects first, then acts.
10. **`server/routes_*.py`**: The REST API. Each `@router.get/post` is one URL the dashboard calls.
11. **`frontend/src/pages/*.jsx`**: One file per dashboard page. `lib/i18n.js` holds all Turkish and English texts.

### Common tasks

- *Add a new reason text*: add a key to `REASONS` in `i18n.py`, then return `_r("your_key")` in `decision.py`.
- *Add a dashboard text*: add the same key to `tr` and `en` in `frontend/src/lib/i18n.js`.
- *Change a default*: `config.py` → `DEFAULTS` (or override it in `config.toml` / the Settings page).
- *Run one test file*: `cd backend && .venv/bin/python -m pytest tests/test_decision.py -v`.
