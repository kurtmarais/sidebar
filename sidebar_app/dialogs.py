"""Small dialogs: date / date-time pickers, text prompt and settings."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QDate, QDateTime, Qt, QTime
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCalendarWidget, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTimeEdit, QVBoxLayout, QWidget,
)

from . import updater, winplatform

# The sidebar stays above other windows, so its dialogs must too, and they
# open beside the panel rather than on top of it. The window installs the
# placement function at start-up.
_placer: Callable[[QWidget], None] | None = None


def set_placer(fn: Callable[[QWidget], None] | None) -> None:
    global _placer
    _placer = fn


def run(dlg: QDialog) -> int:
    """Show a dialog modally, on top and beside the sidebar."""
    dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    dlg.adjustSize()
    if _placer is not None:
        _placer(dlg)
    return dlg.exec()


def message(parent: QWidget | None, title: str, text: str, kind: str = "info",
            buttons: tuple[str, ...] = ("OK",)) -> str:
    """Message box that respects the sidebar's stacking. Returns the clicked label."""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon({"warning": QMessageBox.Warning, "question": QMessageBox.Question}.get(kind, QMessageBox.Information))
    made = []
    for i, label in enumerate(buttons):
        role = QMessageBox.AcceptRole if i == 0 else QMessageBox.RejectRole
        made.append(box.addButton(label, role))
    run(box)
    clicked = box.clickedButton()
    return clicked.text() if clicked is not None else buttons[-1]


def _buttons(dialog: QDialog, ok_text: str = "OK") -> QDialogButtonBox:
    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    ok = box.button(QDialogButtonBox.Ok)
    ok.setText(ok_text)
    ok.setProperty("primary", True)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box


class DatePickerDialog(QDialog):
    """Calendar with an optional time field."""

    def __init__(self, parent: QWidget | None, title: str, initial: QDateTime, with_time: bool):
        super().__init__(parent)
        self.setWindowTitle(title)
        lay = QVBoxLayout(self)
        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(False)
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.calendar.setSelectedDate(initial.date())
        lay.addWidget(self.calendar)
        self.time: QTimeEdit | None = None
        if with_time:
            row = QHBoxLayout()
            row.addWidget(QLabel("Time"))
            self.time = QTimeEdit(initial.time())
            self.time.setDisplayFormat("HH:mm")
            row.addWidget(self.time, 1)
            lay.addLayout(row)
        lay.addWidget(_buttons(self, "Set"))

    def value(self) -> QDateTime:
        t = self.time.time() if self.time else QTime(9, 0)
        return QDateTime(self.calendar.selectedDate(), t)


def pick_date(parent: QWidget | None, title: str, initial: QDate | None = None) -> QDate | None:
    start = QDateTime(initial or QDate.currentDate(), QTime(9, 0))
    dlg = DatePickerDialog(parent, title, start, with_time=False)
    return dlg.value().date() if run(dlg) == QDialog.Accepted else None


def pick_datetime(parent: QWidget | None, title: str, initial: QDateTime | None = None) -> QDateTime | None:
    if initial is None:
        initial = QDateTime.currentDateTime().addSecs(3600)
        initial.setTime(QTime(initial.time().hour(), 0))
    dlg = DatePickerDialog(parent, title, initial, with_time=True)
    return dlg.value() if run(dlg) == QDialog.Accepted else None


def ask_text(parent: QWidget | None, title: str, label: str, text: str = "") -> str | None:
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    lay = QVBoxLayout(dlg)
    lab = QLabel(label)
    lab.setWordWrap(True)
    lay.addWidget(lab)
    edit = QLineEdit(text)
    edit.selectAll()
    lay.addWidget(edit)
    lay.addWidget(_buttons(dlg))
    dlg.setMinimumWidth(320)
    if run(dlg) != QDialog.Accepted:
        return None
    return edit.text().strip()


class SettingsDialog(QDialog):
    def __init__(self, parent: QWidget | None, settings: dict, data_dir: str, sync_text: str = "",
                 sync_detail: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Sidebar settings")
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)

        self.title = QLineEdit(settings["title"])
        form.addRow("Sidebar title", self.title)

        self.edge = QComboBox()
        self.edge.addItem("Right", "right")
        self.edge.addItem("Left", "left")
        self.edge.setCurrentIndex(max(0, self.edge.findData(settings["edge"])))
        form.addRow("Sidebar side", self.edge)

        self.screen = QComboBox()
        self.screen.addItem("Primary monitor", "")
        for s in QGuiApplication.screens():
            g = s.geometry()
            self.screen.addItem(f"{s.name()}  ({g.width()}×{g.height()})", s.name())
        idx = self.screen.findData(settings["screen"])
        self.screen.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow("Monitor", self.screen)

        self.width = QSpinBox()
        self.width.setRange(260, 640)
        self.width.setSingleStep(10)
        self.width.setSuffix(" px")
        self.width.setValue(int(settings["panel_width"]))
        form.addRow("Panel width", self.width)

        self.theme = QComboBox()
        self.theme.addItem("Dark", "dark")
        self.theme.addItem("Light", "light")
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings["theme"])))
        form.addRow("Appearance", self.theme)

        self.open_mode = QComboBox()
        self.open_mode.addItem("Rest cursor on the strip, or click it", "both")
        self.open_mode.addItem("Rest cursor on the strip only", "hover")
        self.open_mode.addItem("Click the strip only", "click")
        self.open_mode.setCurrentIndex(max(0, self.open_mode.findData(settings["open_mode"])))
        form.addRow("Open by", self.open_mode)

        self.delay = QSpinBox()
        self.delay.setRange(0, 3000)
        self.delay.setSingleStep(100)
        self.delay.setSuffix(" ms")
        self.delay.setValue(int(settings["open_delay_ms"]))
        form.addRow("Open delay", self.delay)

        self.strip_length = QSpinBox()
        self.strip_length.setRange(10, 90)
        self.strip_length.setSuffix(" % of screen height")
        self.strip_length.setValue(round(float(settings["strip_length"]) * 100))
        form.addRow("Edge strip length", self.strip_length)

        self.focus = QSpinBox()
        self.focus.setRange(5, 120)
        self.focus.setSuffix(" min")
        self.focus.setValue(int(settings["focus_minutes"]))
        form.addRow("Focus session", self.focus)

        self.quickbar = QCheckBox("Show focus sound and app tiles")
        self.quickbar.setChecked(bool(settings["show_quickbar"]))
        form.addRow("Quick tiles", self.quickbar)

        self.sound_url = QLineEdit(settings["focus_sound_url"])
        self.sound_url.setPlaceholderText("https://www.youtube.com/watch?v=…")
        form.addRow("Focus sound link", self.sound_url)
        self.sound_name = QLineEdit(settings["focus_sound_name"])
        form.addRow("Focus sound name", self.sound_name)

        app_row = QHBoxLayout()
        self.app_path = QLineEdit(settings["launch_app_path"])
        self.app_path.setPlaceholderText("Found automatically: caffeine64.exe")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_app)
        app_row.addWidget(self.app_path, 1)
        app_row.addWidget(browse)
        form.addRow("App to start", app_row)

        cal_row = QHBoxLayout()
        self.calendar = QCheckBox("Show")
        self.calendar.setChecked(bool(settings["show_calendar"]))
        self.lead = QSpinBox()
        self.lead.setRange(0, 365)
        self.lead.setPrefix("new notes: heads-up ")
        self.lead.setSuffix(" days before")
        self.lead.setSpecialValueText("new notes: heads-up on the day")
        self.lead.setValue(int(settings["calendar_lead_days"]))
        self.lead.setToolTip("How early a calendar note appears at the top of your notes.\n"
                             "Each note can have its own setting.")
        cal_row.addWidget(self.calendar)
        cal_row.addWidget(self.lead, 1)
        form.addRow("Calendar", cal_row)
        self.sa_holidays = QCheckBox("Show South African public holidays")
        self.sa_holidays.setChecked(bool(settings["sa_holidays"]))
        form.addRow("", self.sa_holidays)

        self.on_top = QCheckBox("Keep above other windows")
        self.on_top.setChecked(bool(settings["always_on_top"]))
        form.addRow("", self.on_top)

        self.hotkey = QCheckBox("Ctrl+Shift+S opens or closes the sidebar from any app")
        self.hotkey.setChecked(bool(settings["hotkey_enabled"]))
        self.hotkey.setEnabled(winplatform.IS_WINDOWS)
        form.addRow("", self.hotkey)

        self.follow = QCheckBox("Notes that follow your window")
        self.follow.setToolTip("Linked notes move to the top while their app or window is in front.\n"
                               "Only the title of the front window is read; nothing is stored or sent.")
        self.follow.setChecked(bool(settings["follow_window"]))
        self.follow.setEnabled(winplatform.IS_WINDOWS)
        form.addRow("", self.follow)

        self.startup = QCheckBox("Start with Windows")
        self.startup.setToolTip("Also keeps reminders working, since the sidebar must be running to alert you.")
        self.startup.setChecked(winplatform.is_startup_enabled())
        self.startup.setEnabled(winplatform.IS_WINDOWS)
        form.addRow("", self.startup)

        self.auto_update = QCheckBox("Update automatically when the sidebar closes")
        git_install = updater.repo_root() is not None
        self.auto_update.setChecked(bool(settings["auto_update"]) and git_install)
        self.auto_update.setEnabled(git_install)
        self.auto_update.setToolTip("Runs git pull in the install folder after closing; the next launch uses "
                                    "the new version." if git_install else
                                    "Only available when the app was installed with git clone.")
        form.addRow("", self.auto_update)

        lay.addLayout(form)
        path = QLabel(f"Notes are stored only on this PC, in:\n{data_dir}")
        path.setProperty("muted", True)
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        path.setWordWrap(True)
        lay.addWidget(path)
        self.sync_label = QLabel(f"Phone sync: {sync_text}" if sync_text else "Phone sync: off")
        self.sync_label.setProperty("muted", True)
        self.sync_label.setWordWrap(True)
        if sync_detail:
            self.sync_label.setToolTip(sync_detail)
        lay.addWidget(self.sync_label)
        lay.addWidget(_buttons(self, "Save"))

    def _browse_app(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose the program to start",
                                              self.app_path.text() or "", "Programs (*.exe);;All files (*)")
        if path:
            self.app_path.setText(path)

    def values(self) -> dict:
        return {
            "show_quickbar": self.quickbar.isChecked(),
            "auto_update": self.auto_update.isChecked() if self.auto_update.isEnabled() else True,
            "focus_sound_url": self.sound_url.text().strip() or "https://www.youtube.com/watch?v=co7KgV2edvI",
            "focus_sound_name": self.sound_name.text().strip() or "Focus sound",
            "launch_app_path": self.app_path.text().strip(),
            "title": self.title.text().strip() or "My Desktop",
            "edge": self.edge.currentData(),
            "screen": self.screen.currentData(),
            "panel_width": self.width.value(),
            "theme": self.theme.currentData(),
            "open_mode": self.open_mode.currentData(),
            "open_delay_ms": self.delay.value(),
            "strip_length": self.strip_length.value() / 100,
            "focus_minutes": self.focus.value(),
            "always_on_top": self.on_top.isChecked(),
            "hotkey_enabled": self.hotkey.isChecked(),
            "follow_window": self.follow.isChecked(),
            "show_calendar": self.calendar.isChecked(),
            "calendar_lead_days": self.lead.value(),
            "sa_holidays": self.sa_holidays.isChecked(),
        }

    def startup_enabled(self) -> bool:
        return self.startup.isChecked()
