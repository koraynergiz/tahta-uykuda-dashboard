# Pilot experiment: measuring real savings

**Hypothesis:** with Tahta Uykuda, daily smartboard energy use falls without more lesson interruptions.

## Equipment
- A plug-in **wattmeter / energy meter** (kWh counter) between the board and the wall socket, one per test board.
- Ideally 2 or more boards: one *test* and one *control* that stays in observe mode during the whole experiment.

## Procedure
1. **Week 0:** install, pass HARDWARE_TEST.md, import the real timetable, enter the measured watts in Settings → Energy.
2. **Baseline (2 weeks), `mode = "observe"`:** every school day at the same time, read the wattmeter and enter the day's kWh in
   *Raporlar → Ölçüm ekle* with phase **baseline**. Also enter `lesson_hours` for that day. The agent collects AI training data at
   the same time.
3. **Treatment (2 weeks), `mode = "display_only"` or `"full"`:** same readings with phase **after**.
4. Keep a paper log of teacher complaints. Teachers press *Report wrong decision* on the board.

## Analysis (automatic in the Reports page)
- Average kWh/day before vs after → **savings %** (measured).
- **Normalised** per lesson hour, so days with different numbers of lessons are comparable.
- **Similar days:** Monday vs Monday, and so on.
- Lesson disruption: sleep events woken within 3 minutes (*interrupted*) + teacher reports, per 100 sleep events.
- Export PDF and CSV for the competition poster. Report the standard deviation (`baseline_std`, `after_std`) and *n*.

## Threats to validity (mention them to the jury!)
Seasonal differences (heating/light), exam weeks, holidays, a teacher changing habits because they know about the test, and
a small sample size. A control board reduces the first two.
