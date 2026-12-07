# The AI model

**Task:** predict *P(board is used in the next 10 minutes)* every few seconds while the board is idle.

**Algorithm:** `RandomForestClassifier` (60 trees, depth ≤ 8, balanced classes). It is small enough to train on a board in seconds.
`LiteForest` exports it, so prediction needs only plain Python. A test proves the result is identical to scikit-learn.

**Features (17):** weekday; time of day (sin/cos); phase one-hot (lesson/break/lunch/free/outside); minutes to the next lesson; minutes
into / left in the current period; minutes idle; interaction counts in the last 5/15 min; media playing; presentation open;
**historical use rate of this weekday + 15-min slot**. The slot rate uses only earlier days, so there is no look-ahead.

**Label:** 1 if any interaction or media playback happens in the following 10 minutes. Rows whose future window was not fully
observed are dropped. Teacher feedback ("wrong decision") relabels the previous 15 minutes as used, with weight 5. Teacher
keep-awake periods are labelled as used, with weight 3. This is how the model *learns from teachers*.

**Evaluation:** the newest 20 % of **days** are held out as the test set. Reported metrics: accuracy, precision, recall, F1, ROC-AUC,
Brier score, and the key safety metric:

> **safe recall** = share of truly-used minutes in which the model's probability was ≥ the sleep threshold. In those minutes it
> would *not* have put the board to sleep directly.

**Quality gate:** the model is activated only if there are ≥ 1500 samples, ≥ 5 days, both classes, and safe recall ≥ 0.95.
Otherwise the timetable + inactivity rules stay in charge. The dashboard shows *"Not enough data"*, never a made-up score.

**Timer vs AI comparison:** the held-out days are replayed with (a) a classic "sleep after 10 idle minutes" timer and (b) the AI
policy. Both count sleep minutes and wrong-sleep episodes. This is a counterfactual replay on recorded data, and it is labelled as such.

**Explanations:** for each decision, each feature is replaced in turn with its typical (median) value. The change in probability
is measured (ablation). The 3 largest effects are stored with the decision and shown in the AI panel.

**Unusual activity:** if the board is being used at a time slot that is normally empty (< 5 %), the agent stays awake.

**Demo numbers** (from the simulation, labelled DEMO): on 3 simulated weeks the gate passes with safe recall ≈ 0.98 and ROC-AUC ≈ 0.94.
These numbers describe the simulator, **not** real classrooms. Real metrics appear only after the real pilot.
