"""Human-readable explanations for decisions, in Turkish and English.

The decision engine stores *codes* such as ``teacher_override`` plus
parameters. This file turns them into sentences. Keeping the sentences in
one place means the web dashboard, the PDF report and the teacher panel
all say exactly the same thing.
"""
from __future__ import annotations

REASONS = {
    "teacher_override": ("Öğretmen tahtayı açık tutmak istedi ({until} saatine kadar).",
                         "A teacher asked to keep the board awake (until {until})."),
    "teacher_sleep": ("Öğretmen tahtayı elle uyku moduna aldı.", "A teacher put the board to sleep manually."),
    "auto_disabled": ("Otomatik enerji yönetimi kapalı.", "Automatic energy management is disabled."),
    "media_playing": ("Video veya ses oynatılıyor; ders kesilmesin diye tahta açık kalıyor.",
                      "Video or audio is playing; the board stays on so the lesson is not interrupted."),
    "presentation": ("Bir sunum veya korumalı uygulama açık.", "A presentation or protected application is open."),
    "inhibitor": ("Bir uygulama uykuyu engelliyor ({who}).", "An application is blocking sleep ({who})."),
    "recent_activity": ("Son etkileşim {idle} dk önce; tahta kullanılıyor olabilir.",
                        "Last interaction was {idle} min ago; the board may be in use."),
    "lesson_soon": ("Sonraki ders {minutes} dk içinde başlıyor; uyumak verimli değil.",
                    "The next lesson starts in {minutes} min; sleeping is not worth it."),
    "lesson_time_protect": ("Ders saati: sınıf boş görünse de dikkatli davranılıyor.",
                            "Lesson time: being careful even though the room looks idle."),
    "idle_long": ("{idle} dakikadır etkileşim yok.", "No interaction for {idle} minutes."),
    "phase_break": ("Teneffüs.", "Break time."),
    "phase_lunch": ("Öğle arası.", "Lunch break."),
    "phase_free": ("Boş ders saati.", "Free period."),
    "phase_outside": ("Okul saatleri dışında.", "Outside school hours."),
    "phase_weekend": ("Hafta sonu.", "Weekend."),
    "phase_holiday": ("Tatil günü.", "Holiday."),
    "ml_low": ("Yapay zekâ: önümüzdeki {horizon} dk içinde kullanım olasılığı düşük (%{p}).",
               "AI: low probability of use in the next {horizon} min ({p}%)."),
    "ml_high": ("Yapay zekâ: tahtanın yakında kullanılması bekleniyor (%{p}).",
                "AI: the board is expected to be used soon ({p}%)."),
    "ml_uncertain": ("Yapay zekâ emin değil (%{p}); önce geri sayım gösterilecek.",
                     "AI is unsure ({p}%); a countdown will be shown first."),
    "ml_not_ready": ("Yapay zekâ henüz yeterli veriyle eğitilmedi; ders programı ve hareketsizlik kuralları kullanılıyor.",
                     "The AI has not been trained on enough data yet; timetable and inactivity rules are used."),
    "unusual_activity": ("Bu saatte alışılmadık bir kullanım var; tahta açık tutuluyor.",
                         "Unusual activity for this time; keeping the board awake."),
    "wake_for_lesson": ("Ders {minutes} dk sonra başlıyor; tahta uyandırılıyor.",
                        "Lesson starts in {minutes} min; waking the board."),
    "suspend_long_gap": ("Uzun boşluk ({minutes} dk): tam uyku (askıya alma) seçildi.",
                         "Long gap ({minutes} min): full suspend selected."),
    "display_only": ("Kısa boşluk: yalnızca ekran kapatılıyor (dokununca hemen açılır).",
                     "Short gap: only the display is turned off (touch wakes it instantly)."),
    "no_rtc": ("Donanım zamanlı uyanmayı desteklemiyor; yalnızca ekran kapatılıyor.",
               "Hardware cannot wake on a timer; only the display is turned off."),
    "countdown_needs_helper": ("Geri sayım gösterilemiyor (oturum yardımcısı yok); güvenlik için uyunmuyor.",
                               "Cannot show a countdown (no session helper); staying awake for safety."),
    "observe_mode": ("Gözlem modu: karar yalnızca kaydedildi, uygulanmadı.",
                     "Observe mode: the decision was only logged, not executed."),
    "awake_default": ("Tahta uyanık kalıyor.", "The board stays awake."),
}


def render(code: str, params: dict | None = None, lang: str = "tr") -> str:
    tr, en = REASONS.get(code, (code, code))
    text = tr if lang == "tr" else en
    try:
        return text.format(**(params or {}))
    except (KeyError, IndexError, ValueError):
        return text


def render_all(reasons: list[dict]) -> list[dict]:
    out = []
    for r in reasons or []:
        out.append({**r, "tr": render(r.get("code", ""), r.get("params"), "tr"),
                    "en": render(r.get("code", ""), r.get("params"), "en")})
    return out
