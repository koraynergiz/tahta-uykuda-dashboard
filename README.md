# 🌙 Tahta Uykuda

**Tahta uyusun, gelecek uyansın.** · *Let smartboards sleep, let the future wake up.*

Tahta Uykuda is AI-powered energy management for the interactive smartboards in Turkish classrooms (FATİH Project, Pardus ETAP).
It learns when a smartboard will not be needed, puts it to sleep, and wakes it about 2 minutes before the next lesson.
Teachers can always override it.

> 🇹🇷 Türkçe açıklama aşağıdadır → [Türkçe](#-türkçe)

---

## ✅ What works today and ⚠️ what still needs a real smartboard

| Part | Status |
|---|---|
| Web dashboard (React + Tailwind + Recharts): all 9 pages, TR/EN, light/dark | ✅ Working. The build passes. The API behind every page was tested. |
| Demo mode (virtual school with 8 simulated boards) | ✅ Working on Windows, macOS and Linux. It never suspends the real computer (an automated test checks this). |
| Decision engine (safety rules + timetable + ML) | ✅ Working and unit-tested |
| Machine learning (Random Forest, honest time-split evaluation, quality gate) | ✅ Working. On **demo** data it passes the gate. On **real** data it waits until enough has been collected. |
| Timetable management, CSV import, holidays, temporary changes | ✅ Working |
| Reports, wattmeter measurements, CSV and PDF export | ✅ Working |
| Board agent ↔ school server sync (heartbeat, commands, timetable, model) | ✅ Tested locally (agent and server on one computer) |
| Agent ↔ session helper over the local socket | ✅ Tested on macOS (sensors absent → dry run) |
| **Idle-time / media sensors on Pardus ETAP** | ⚠️ **Not yet tested on ETAP hardware.** Implemented with GNOME/X11/freedesktop interfaces. |
| **Display off, suspend (logind) and RTC wake alarm** | ⚠️ **Not yet tested on ETAP hardware.** Needs the polkit and udev rules installed by the `.deb`. Follow [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md) before using `mode = "full"`. |
| PyQt5 teacher panel | ⚠️ Written but not run yet (PyQt5 is not on the development machine). Test it on the board. |
| `.deb` package | ⚠️ Script written (`packaging/build-deb.sh`). It must be built and installed on Pardus to verify it. |

The project **never shows invented results**. Every number is labelled as one of these:
- **Ölçülen / Measured**: wattmeter readings
- **Tahmini / Estimated**: measured sleep time × assumed watts
- **Demo**: produced by the simulation

AI accuracy is computed only on days the model has never seen. If there is not enough data, the dashboard says so.

---

## 🚀 Quick start (demo on any computer)

You need **Python 3.9+**. **Node.js 18+** is only needed once, to build the dashboard.

```bash
# macOS / Linux
./scripts/run-demo.sh
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File scripts\run-demo.ps1
```

Open **http://127.0.0.1:8080** and log in with **admin / tahta-demo-2026**.
The first start builds the virtual school, 3 weeks of history and the demo AI model. This takes about 15 seconds.

Then go to **Canlı Demo** (Live Demo). Click a board, then press *Ders başlasın*, *Video başlat*, *Dokunma* or *Gün sonu*, and watch the boards sleep and wake.
The dashboard, AI panel and reports update live.

### Manual way (step by step)

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt     # Windows: .venv\Scripts\pip
cd ../frontend && npm install && npm run build && cd ../backend
TAHTA_DATA_DIR=../.demo-data .venv/bin/python -m tahta_uykuda --config ../config/config.dev.toml demo --demo-password tahta-demo-2026
```

For frontend development with hot reload, run `./scripts/dev.sh`. The API runs on :8080 and the Vite dev server on http://localhost:5173.

### Run the tests

```bash
cd backend && .venv/bin/python -m pytest -q      # 47 tests
```

---

## 🧭 How it works (short version)

```
 ┌───────────── Smartboard (Pardus ETAP) ─────────────┐        ┌──── School server (optional) ────┐
 │                                                     │  HTTP  │                                  │
 │  Session helper + teacher panel (PyQt5, as user)   │◄──────►│  FastAPI + SQLite                │
 │   • idle time, media playing?  (counts only)       │        │  • web dashboard (React)         │
 │   • display off/on, countdown, teacher buttons      │        │  • timetables, users, reports    │
 │            ▲ Unix socket                            │        │  • trains the school model       │
 │            ▼                                        │        │  • demo simulation               │
 │  Agent (systemd, unprivileged user)                 │        └──────────────────────────────────┘
 │   timetable + safety rules + ML  →  decision         │
 │   logind Suspend + RTC wake alarm (full mode only)  │
 │   local SQLite (works offline)                       │
 └─────────────────────────────────────────────────────┘
```

Every 5 seconds the agent asks: *Is a teacher override active? Is a video playing? Was the board touched recently?
Does the next lesson start soon? Is it lesson time? What does the AI predict?*
The **first rule that says "stay awake" wins**. Lesson time is always treated as uncertain, so a countdown with a **Cancel** button is shown first.
An idle touchscreen alone is **never** taken as proof that the room is empty.

More detail:
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, data flow, database
- [docs/CODE_GUIDE.md](docs/CODE_GUIDE.md): beginner tour of every file
- [docs/AI_MODEL.md](docs/AI_MODEL.md): features, label, evaluation, quality gate, explanations
- [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md): step-by-step test on a real ETAP board
- [docs/PILOT_EXPERIMENT.md](docs/PILOT_EXPERIMENT.md): how to measure real savings scientifically
- [docs/PRIVACY_SECURITY.md](docs/PRIVACY_SECURITY.md): what is (not) collected, roles, permissions
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): `.deb`, systemd, school server, central updates
- [docs/ROADMAP.md](docs/ROADMAP.md): the 8 development stages and their status

---

## 📁 Project layout

```
backend/                 Python package "tahta_uykuda" + tests
  tahta_uykuda/
    decision.py          ★ the brain: safety rules + timetable + ML → decision
    schedule.py          timetable logic (lesson/break/lunch/free, holidays, overrides, CSV)
    ml/                  features, training + evaluation, LiteForest (sklearn-free inference), explanations
    simulation.py        virtual school for demos (never touches real power)
    agent/               board service, local socket, server sync
    session/             session helper (sensors) + PyQt5 teacher panel
    platform/            Linux detection, logind suspend, RTC alarm, sensors, display
    server/              FastAPI app (REST API + serves the dashboard)
    analytics.py         dashboard / AI-panel numbers
    reports.py           pilot reports, measured comparison, CSV/PDF
    energy.py            calculator formula + documented conversion factors
    auth.py, db.py, i18n.py, config.py, cli.py
  tests/                 47 automated tests
frontend/                React + Tailwind + Recharts dashboard
config/                  config.example.toml (board), config.dev.toml (laptop demo)
packaging/               systemd units, polkit, udev, autostart, Debian files, build-deb.sh
scripts/                 run-demo, dev, install-board, export_demo_dataset
data/sample/             example timetable, measurement template, simulated dataset
docs/                    detailed documentation
```

---

## 🇹🇷 Türkçe

**Tahta Uykuda**, FATİH projesindeki etkileşimli tahtaların boş kaldığı zamanları yapay zekâ ile tahmin eder. Tahtayı uyku moduna alır ve bir sonraki dersten yaklaşık 2 dakika önce uyandırır. Öğretmen her zaman son sözü söyler.

### Hızlı başlangıç (demo)
1. Python 3.9+ ve bir kez panoyu derlemek için Node.js 18+ kurun.
2. `./scripts/run-demo.sh` (Windows'ta `scripts\run-demo.ps1`) komutunu çalıştırın.
3. Tarayıcıda **http://127.0.0.1:8080** adresini açın ve **admin / tahta-demo-2026** ile giriş yapın.
4. **Canlı Demo** sayfasında bir tahtaya dokunun. Sonra *Ders başlasın*, *Video başlat*, *Gün sonu* gibi düğmelerle sanal okulu yönetin.

### Gerçek tahtada neler test edilmeli?
Ekranı kapatma, askıya alma (suspend), RTC ile zamanlı uyanma ve ETAP üzerindeki dokunma/hareketsizlik algılayıcıları **henüz gerçek ETAP donanımında denenmedi**.
Kurulumdan sonra tahta **"gözlem" (observe)** modunda başlar. Bu modda veri toplar ama tahtayı asla uyutmaz.
[docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md) adımlarını tamamlamadan `mode = "full"` yapmayın.

### Bilimsel deney
[docs/PILOT_EXPERIMENT.md](docs/PILOT_EXPERIMENT.md) dosyasındaki adımları izleyin:
1. 2 hafta gözlem modunda **önce** (baseline) ölçümü alın. Prize takılan wattmetre ile günlük kWh değerini kaydedin.
2. Ardından 2 hafta etkin modda **sonra** ölçümü alın.
3. Benzer günleri karşılaştırın.

Raporlar sayfası PDF ve CSV üretir. Yalnızca wattmetre değerleri "Ölçülen" olarak etiketlenir.

### Gizlilik
Yalnızca zaman damgaları ve etkileşim **sayıları** tutulur. Kamera, mikrofon, ekran görüntüsü, yazılan metin, öğrenci adı veya ders içeriği **asla** toplanmaz.

### Ülke geneli dağıtım hakkında
620.000 tahtaya dağıtım; MEB/YEĞİTEK onayı, güvenlik testleri ve donanım uyumluluk doğrulaması gerektirir. Bu proje o sürecin bir prototipidir.

---

License: GPL-3.0-or-later (compatible with Pardus).
