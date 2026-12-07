"""Teacher Mode panel for the smartboard (PyQt5).

A small moon button sits at the right edge of the screen. Touching it
opens big, touch-friendly buttons. When the agent is about to sleep in an
uncertain situation, a small countdown card appears in the corner with a
large "Cancel" button.

Install on Pardus:  sudo apt install python3-pyqt5
"""
from __future__ import annotations

import sys
from typing import Optional

from PyQt5.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                             QVBoxLayout, QWidget)

from .. import SLOGAN_EN, SLOGAN_TR
from .helper import SessionHelper

NAVY, EMERALD, TEAL, ORANGE = "#0b1f3a", "#10b981", "#14b8a6", "#f59e0b"

TEXT = {
    "tr": {"title": "Tahta Uykuda", "keep": "Açık tut\n(gün sonuna kadar)", "lesson": "Ders bitene\nkadar açık",
           "p15": "15 dk\nduraklat", "p30": "30 dk\nduraklat", "p60": "60 dk\nduraklat",
           "sleep": "Şimdi\nuyut", "resume": "Otomatiğe\ndön", "disable": "Otomatiği\nkapat",
           "wrong": "Yanlış karar\nbildir", "countdown": "Tahta {s} sn içinde uyku moduna geçecek",
           "cancel": "İPTAL – Açık kalsın", "status": "Durum", "no_agent": "Ajan çalışmıyor",
           "thanks": "Teşekkürler! Bu bildirim yapay zekânın öğrenmesine yardım edecek.",
           "states": {"active": "Etkin", "sleep": "Uykuda", "override": "Öğretmen kontrolünde",
                      "countdown": "Geri sayım"}},
    "en": {"title": "Tahta Uykuda", "keep": "Keep awake\n(until end of day)", "lesson": "Awake until\nlesson ends",
           "p15": "Pause\n15 min", "p30": "Pause\n30 min", "p60": "Pause\n60 min",
           "sleep": "Sleep\nnow", "resume": "Back to\nautomatic", "disable": "Disable\nautomatic",
           "wrong": "Report wrong\ndecision", "countdown": "The board will sleep in {s} s",
           "cancel": "CANCEL – keep it on", "status": "Status", "no_agent": "Agent not running",
           "thanks": "Thank you! This report helps the AI learn.",
           "states": {"active": "Active", "sleep": "Sleeping", "override": "Teacher control",
                      "countdown": "Countdown"}},
}


class Bridge(QObject):
    state = pyqtSignal(dict)


def big_button(text: str, color: str) -> QPushButton:
    b = QPushButton(text)
    b.setMinimumSize(150, 90)
    b.setFont(QFont("Sans", 13, QFont.Bold))
    b.setStyleSheet(f"QPushButton {{ background: {color}; color: white; border: none; border-radius: 18px; }}"
                    f"QPushButton:pressed {{ background: {NAVY}; }}")
    return b


class CountdownCard(QWidget):
    def __init__(self, t: dict, on_cancel):
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool)
        self.t = t
        self.setStyleSheet(f"background: {NAVY}; color: white; border-radius: 20px;")
        lay = QVBoxLayout(self)
        self.label = QLabel()
        self.label.setFont(QFont("Sans", 15))
        self.label.setWordWrap(True)
        cancel = big_button(t["cancel"], ORANGE)
        cancel.clicked.connect(on_cancel)
        lay.addWidget(self.label)
        lay.addWidget(cancel)
        self.resize(420, 200)

    def show_seconds(self, s: int) -> None:
        self.label.setText("🌙  " + self.t["countdown"].format(s=s))
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 30, screen.bottom() - self.height() - 30)
        self.show()
        self.raise_()


class Panel(QWidget):
    def __init__(self, helper: SessionHelper, lang: str = "tr"):
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool)
        self.helper, self.t = helper, TEXT.get(lang, TEXT["tr"])
        self.lang = lang
        self.expanded = False
        self.setStyleSheet(f"background: white; border-radius: 24px;")
        root = QHBoxLayout(self)
        self.toggle = QPushButton("🌙")
        self.toggle.setFixedSize(72, 72)
        self.toggle.setFont(QFont("Sans", 26))
        self.toggle.setStyleSheet(f"background: {NAVY}; color: white; border-radius: 36px;")
        self.toggle.clicked.connect(self.flip)
        root.addWidget(self.toggle, alignment=Qt.AlignTop)

        self.body = QWidget()
        col = QVBoxLayout(self.body)
        title = QLabel(f"<b style='font-size:20px;color:{NAVY}'>Tahta Uykuda</b><br>"
                       f"<span style='color:{TEAL}'>{SLOGAN_TR if lang == 'tr' else SLOGAN_EN}</span>")
        self.status = QLabel()
        self.status.setFont(QFont("Sans", 12))
        self.status.setWordWrap(True)
        col.addWidget(title)
        col.addWidget(self.status)
        grid = QGridLayout()
        buttons = [("keep", "keep_awake", EMERALD), ("lesson", "until_lesson_end", EMERALD),
                   ("p15", "pause_15", TEAL), ("p30", "pause_30", TEAL), ("p60", "pause_60", TEAL),
                   ("sleep", "sleep_now", NAVY), ("resume", "resume", "#64748b"), ("disable", "disable_auto", "#64748b"),
                   ("wrong", "report_wrong", ORANGE)]
        for i, (key, cmd, color) in enumerate(buttons):
            b = big_button(self.t[key], color)
            b.clicked.connect(lambda _=False, c=cmd: self.send(c))
            grid.addWidget(b, i // 3, i % 3)
        col.addLayout(grid)
        root.addWidget(self.body)
        self.body.hide()
        self.countdown = CountdownCard(self.t, self.cancel)
        self.place()

    def place(self) -> None:
        self.adjustSize()
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 10, screen.top() + screen.height() // 3)

    def flip(self) -> None:
        self.expanded = not self.expanded
        self.body.setVisible(self.expanded)
        self.place()

    def send(self, cmd: str) -> None:
        self.helper.command(cmd)
        if cmd == "report_wrong":
            QMessageBox.information(self, "Tahta Uykuda", self.t["thanks"])
        self.flip()

    def cancel(self) -> None:
        self.helper.cancel_countdown()
        self.countdown.hide()

    def on_state(self, st: dict) -> None:
        if not st:
            self.status.setText(f"<span style='color:#dc2626'>{self.t['no_agent']}</span>")
            self.countdown.hide()
            return
        label = self.t["states"].get(st.get("status"), st.get("status", ""))
        reasons = (st.get("decision") or {}).get("reasons") or []
        why = reasons[0].get(self.lang, "") if reasons else ""
        self.status.setText(f"<b>{self.t['status']}:</b> {label}<br><small>{why}</small>")
        if st.get("countdown_s") is not None:
            self.countdown.show_seconds(int(st["countdown_s"]))
        else:
            self.countdown.hide()


def run_panel(socket_path: str, patterns: list[str], lang: str = "tr") -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    helper = SessionHelper(socket_path, patterns)
    bridge = Bridge()
    panel = Panel(helper, lang)
    bridge.state.connect(panel.on_state)
    helper.listeners.append(lambda st: bridge.state.emit(st))   # thread-safe hand-over to the GUI
    helper.start_thread()
    panel.show()
    return app.exec_()
