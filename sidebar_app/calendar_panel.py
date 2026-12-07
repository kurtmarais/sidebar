"""The sidebar's own month calendar.

A bird's-eye view of the month at the bottom of the panel. Days can carry
marks and notes (stored locally in SQLite, never synced to the phone or to
Outlook, Teams or Google). Cards with a due date show on their day, and a
card dragged onto a day gets that day as its due date.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Callable

from PySide6.QtCore import QLocale, QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
    QAbstractItemView, QHeaderView, QMenu, QPlainTextEdit, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from . import dialogs, holidays_za
from .cards import CARD_MIME
from .storage import CAL_CATEGORIES, CalEntry, valid_category
from .theme import CARD_COLORS, Palette, blend, card_accent, make_icon

ROW_H = 24
HEAD_H = 18
MAX_DOTS = 3


@dataclass
class DueCard:
    """A card with a due date, as the calendar shows it."""
    id: int
    title: str
    color: str
    day: date
    due_time: str | None = None


def first_weekday() -> int:
    """Python weekday (0 = Monday) the week starts on, from the Windows locale."""
    return (int(QLocale.system().firstDayOfWeek().value) - 1) % 7


def month_grid(year: int, month: int, week_start: int = 0) -> list[date]:
    """The 42 days (6 weeks) shown for a month."""
    first = date(year, month, 1)
    start = first - timedelta(days=(first.weekday() - week_start) % 7)
    return [start + timedelta(days=i) for i in range(42)]


def add_months(year: int, month: int, delta: int) -> tuple[int, int]:
    m = year * 12 + (month - 1) + delta
    return m // 12, m % 12 + 1


def short_day(d: date, today: date) -> str:
    text = f"{d:%a} {d.day} {d:%b}"
    return text if d.year == today.year else f"{text} {d.year}"


def range_text(start: date, end: date, today: date) -> str:
    """'7–11 Dec', '28 Nov – 3 Dec' or with years when they differ from this year."""
    if start.year != end.year or start.year != today.year:
        return f"{start.day} {start:%b} {start.year} – {end.day} {end:%b} {end.year}"
    if start.month == end.month:
        return f"{start.day}–{end.day} {end:%b}"
    return f"{start.day} {start:%b} – {end.day} {end:%b}"


@dataclass
class CalType:
    label: str
    color: str          # "" = no colour of its own
    yearly: bool        # new entries of this type repeat every year
    builtin: bool = False


BUILTIN_TYPES = ("", "birthday", "holiday")

# The calendar types in use: the built-in ones plus your own (setting
# "calendar_types"). Kept here so every list shows the same names.
TYPES: dict[str, CalType] = {k: CalType(label, color, bool(k), True)
                             for k, (label, color) in CAL_CATEGORIES.items()}


def load_types(saved: object) -> dict[str, CalType]:
    """Built-in types with your changes, then your own types, from the
    ``calendar_types`` setting ({key: {"label", "color", "yearly"}})."""
    saved = saved if isinstance(saved, dict) else {}
    out = {}
    for k, (label, color) in CAL_CATEGORIES.items():
        t = saved.get(k) if k else None
        t = t if isinstance(t, dict) else {}
        out[k] = CalType(label, str(t.get("color") or color), bool(t.get("yearly", bool(k))), True)
    for k, t in saved.items():
        if k in out or not valid_category(k) or not isinstance(t, dict) or not str(t.get("label", "")).strip():
            continue
        out[k] = CalType(str(t["label"]).strip(), str(t.get("color") or ""), bool(t.get("yearly")))
    return out


def set_types(saved: object) -> dict[str, CalType]:
    TYPES.clear()
    TYPES.update(load_types(saved))
    return TYPES


def save_types(types: dict[str, CalType]) -> dict:
    """The ``calendar_types`` setting for ``types``."""
    out = {}
    for k, t in types.items():
        if not k:
            continue
        if t.builtin:
            out[k] = {"color": t.color, "yearly": t.yearly}
        else:
            out[k] = {"label": t.label, "color": t.color, "yearly": t.yearly}
    return out


def type_label(key: str) -> str:
    t = TYPES.get(key) if key else None
    return t.label if t else ""


def entry_title(e: CalEntry, full: bool = False) -> str:
    """Title for lists; a birthday shows the age it turns when the first year is known."""
    text = e.text.strip() if full else e.headline
    title = text or (type_label(e.category) or "Marked")
    if e.category == "birthday" and e.yearly and e.years > 0:
        title += f" ({e.years})"
    return title


def upcoming_text(d: date, today: date, end: date | None = None) -> str:
    if end is not None and end > d and d <= today:
        return "Ends today" if end == today else f"Now · until {short_day(end, today)}"
    n = (d - today).days
    if n <= 0:
        return "Today"
    if n == 1:
        return "Tomorrow"
    return f"in {n} days · {short_day(d, today)}"


def builtin_holidays(start: date, end: date, prefs: dict, own: list[CalEntry],
                     include_hidden: bool = False) -> list[CalEntry]:
    """South African public holidays from ``start`` to ``end`` as calendar entries
    (id -1, uid = holiday name), with the colours and hiding from ``prefs``.
    A holiday you entered yourself on the same day (any public holiday, or a
    note with the holiday's name) replaces the built-in one."""
    hidden = set(prefs.get("hidden") or [])
    colors = prefs.get("colors") or {}
    out = []
    for d, name in holidays_za.holidays_between(start, end):
        if not include_hidden and is_hidden(name, d, hidden):
            continue
        if any(e.date == d and (e.category == "holiday" or e.headline.casefold() == name.casefold())
               for e in own):
            continue
        out.append(CalEntry(-1, name, d.isoformat(), name, colors.get(holidays_za.base_name(name), TYPES["holiday"].color or "red"),
                            repeat="yearly" if holidays_za.same_date_every_year(name) else None,
                            category="holiday"))
    return out


def is_hidden(name: str, d: date, hidden: set[str]) -> bool:
    return name in hidden or f"{name}@{d.isoformat()}" in hidden


def holiday_rule(name: str) -> str:
    if holidays_za.same_date_every_year(name):
        return "Every year"
    if name.endswith(holidays_za.MONDAY_SUFFIX):
        return "Sunday rule"
    return "Easter"


def _dot(color: str, size: int = 8) -> QLabel:
    lab = QLabel()
    lab.setFixedSize(size, size)
    lab.setStyleSheet(f"background: {color}; border-radius: {size // 2}px;")
    return lab


class MonthGrid(QWidget):
    """Painted month grid. Click selects a day, double-click adds a note to it,
    the mouse wheel changes month, and cards can be dropped onto a day."""

    day_clicked = Signal(object)          # date
    day_activated = Signal(object)        # date (double-click)
    month_step = Signal(int)
    card_dropped = Signal(int, object)    # card id, date

    def __init__(self, p: Palette):
        super().__init__()
        self.p = p
        self.year, self.month = date.today().year, date.today().month
        self.selected = date.today()
        self.week_start = first_weekday()
        self.dots: dict[date, list[str]] = {}       # day -> colours (notes and due cards)
        self.marks: dict[date, str] = {}            # day -> colour of a plain mark
        self.ranges: list[tuple[date, date, str]] = []   # (first, last, colour) bands
        self.holidays: dict[date, str] = {}         # day -> colour for the day number (typed entries)
        self._drop_day: date | None = None
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setMinimumHeight(HEAD_H + 6 * ROW_H)
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(280, HEAD_H + 6 * ROW_H)

    def days(self) -> list[date]:
        return month_grid(self.year, self.month, self.week_start)

    def _cell(self, i: int) -> QRectF:
        w = self.width() / 7
        return QRectF((i % 7) * w, HEAD_H + (i // 7) * ROW_H, w, ROW_H)

    def day_at(self, pos: QPoint) -> date | None:
        if pos.y() < HEAD_H or self.width() <= 0:
            return None
        col = min(6, int(pos.x() / (self.width() / 7)))
        row = int((pos.y() - HEAD_H) / ROW_H)
        if not 0 <= row < 6:
            return None
        return self.days()[row * 7 + col]

    # ------------------------------------------------------------ painting
    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.p
        today = date.today()
        w = self.width() / 7
        small = QFont(self.font())
        small.setPointSizeF(7.5)
        small.setBold(True)
        p.setFont(small)
        p.setPen(QColor(pal.muted))
        for i in range(7):
            name = date(2024, 1, 1 + (self.week_start + i) % 7).strftime("%a")[:2]   # 1 Jan 2024 = Monday
            p.drawText(QRectF(i * w, 0, w, HEAD_H), Qt.AlignCenter, name)

        days = self.days()
        for first, last, color in self.ranges:
            self._paint_range(p, days, first, last, color)

        normal = QFont(self.font())
        normal.setPointSizeF(9)
        bold = QFont(normal)
        bold.setBold(True)
        for i, d in enumerate(days):
            r = self._cell(i)
            in_month = d.month == self.month
            cx, cy = r.center().x(), r.top() + 10
            circle = QRectF(cx - 10, cy - 9, 20, 18)
            mark = self.marks.get(d)
            if mark and d != today:
                tint = QColor(blend(pal.surface, mark, 0.55 if pal.name == "dark" else 0.45))
                if not in_month:
                    tint.setAlphaF(0.5)
                p.setPen(Qt.NoPen)
                p.setBrush(tint)
                p.drawRoundedRect(circle, 9, 9)
            if d == self._drop_day:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(blend(pal.panel, pal.strip, 0.45)))
                p.drawRoundedRect(r.adjusted(2, 1, -2, -1), 6, 6)
            if d == today:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(pal.accent))
                p.drawRoundedRect(circle, 9, 9)
            elif d == self.selected and not mark:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(pal.hover))
                p.drawRoundedRect(circle, 9, 9)
            if d == self.selected and (d == today or mark):
                p.setPen(QPen(QColor(pal.strip), 1.6))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(circle.adjusted(-1.5, -1.5, 1.5, 1.5), 10, 10)
            if d == today:
                color = QColor(pal.accent_text)
            elif not in_month:
                color = QColor(pal.muted)
                color.setAlphaF(0.55)
            elif d in self.holidays:
                color = QColor(self.holidays[d])
            else:
                color = QColor(pal.text)
            p.setFont(bold if d in (today, self.selected) or d in self.holidays else normal)
            p.setPen(color)
            p.drawText(circle, Qt.AlignCenter, str(d.day))
            dots = self.dots.get(d, [])[:MAX_DOTS]
            if dots:
                span = len(dots) * 5 - 1
                x = cx - span / 2
                p.setPen(Qt.NoPen)
                for c in dots:
                    dc = QColor(c)
                    if not in_month:
                        dc.setAlphaF(0.5)
                    p.setBrush(dc)
                    p.drawEllipse(QRectF(x, r.bottom() - 4.5, 4, 4))
                    x += 5
        p.end()

    def _paint_range(self, p: QPainter, days: list[date], first: date, last: date, color: str) -> None:
        """A band behind the day numbers from ``first`` to ``last``, one piece per
        week row; rounded only where the range really starts or ends."""
        tint = QColor(blend(self.p.surface, color, 0.5 if self.p.name == "dark" else 0.4))
        p.setPen(Qt.NoPen)
        p.setBrush(tint)
        for row in range(6):
            week = days[row * 7:(row + 1) * 7]
            cols = [c for c, d in enumerate(week) if first <= d <= last]
            if not cols:
                continue
            a, b = self._cell(row * 7 + cols[0]), self._cell(row * 7 + cols[-1])
            starts, ends = week[cols[0]] == first, week[cols[-1]] == last
            top = a.top() + 1
            left = a.center().x() - 11 if starts else a.left()
            right = b.center().x() + 11 if ends else b.right()
            band = QRectF(left, top, right - left, 20)
            p.drawRoundedRect(band, 10, 10)
            if not starts:      # square off the edge where the range carries on
                p.drawRect(QRectF(left, top, 12, 20))
            if not ends:
                p.drawRect(QRectF(right - 12, top, 12, 20))

    # ---------------------------------------------------------------- mouse
    def mousePressEvent(self, e):  # noqa: N802
        if e.button() == Qt.LeftButton:
            d = self.day_at(e.position().toPoint())
            if d is not None:
                self.day_clicked.emit(d)

    def mouseDoubleClickEvent(self, e):  # noqa: N802
        if e.button() == Qt.LeftButton:
            d = self.day_at(e.position().toPoint())
            if d is not None:
                self.day_activated.emit(d)

    def wheelEvent(self, e):  # noqa: N802
        dy = e.angleDelta().y()
        if dy:
            self.month_step.emit(-1 if dy > 0 else 1)
        e.accept()

    # ---------------------------------------------------------- drag & drop
    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasFormat(CARD_MIME):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):  # noqa: N802
        d = self.day_at(e.position().toPoint())
        if not e.mimeData().hasFormat(CARD_MIME) or d is None:
            e.ignore()
            return
        e.acceptProposedAction()
        if d != self._drop_day:
            self._drop_day = d
            self.update()

    def dragLeaveEvent(self, _e):  # noqa: N802
        self._drop_day = None
        self.update()

    def dropEvent(self, e):  # noqa: N802
        d = self.day_at(e.position().toPoint())
        self._drop_day = None
        self.update()
        if d is None or not e.mimeData().hasFormat(CARD_MIME):
            return
        e.acceptProposedAction()
        self.card_dropped.emit(int(bytes(e.mimeData().data(CARD_MIME)).decode()), d)


class EntryDialog(QDialog):
    """Add or edit a calendar note. ``deleted`` is set when Delete is pressed."""

    def __init__(self, parent: QWidget | None, day: date, entry: CalEntry | None, default_lead: int,
                 default_color: str = "blue", edit_types: Callable[[QWidget], None] | None = None):
        super().__init__(parent)
        self.deleted = False
        self.edit_types = edit_types
        self.setWindowTitle("Edit calendar note" if entry else "Add to calendar")
        self.setMinimumWidth(360)
        lay = QVBoxLayout(self)

        row = QHBoxLayout()
        self.from_label = QLabel("Day")
        self.from_label.setMinimumWidth(34)
        row.addWidget(self.from_label)
        self.day = QDateEdit()
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat("ddd d MMM yyyy")
        self.day.setDate(entry.date if entry else day)
        row.addWidget(self.day, 1)
        row.addWidget(QLabel("Colour"))
        self.color = QComboBox()
        for key, (name, hex_) in CARD_COLORS.items():
            self.color.addItem(make_icon("dot", hex_), name, key)
        self.color.setCurrentIndex(max(0, self.color.findData(entry.color if entry else default_color)))
        row.addWidget(self.color)
        lay.addLayout(row)

        to_row = QHBoxLayout()
        self.range = QCheckBox("To")
        self.range.setMinimumWidth(34)
        self.range.setToolTip("Make this note span several days")
        self.end = QDateEdit()
        self.end.setCalendarPopup(True)
        self.end.setDisplayFormat("ddd d MMM yyyy")
        start = entry.date if entry else day
        self.end.setMinimumDate(start)
        self.end.setDate(entry.end if entry and entry.is_range else start + timedelta(days=1))
        self.day.dateChanged.connect(self._start_changed)
        self.range.toggled.connect(self._range_toggled)
        to_row.addWidget(self.range)
        to_row.addWidget(self.end, 1)
        to_row.addStretch(1)
        lay.addLayout(to_row)
        self.range.setChecked(bool(entry and entry.is_range))
        self._range_toggled(self.range.isChecked())

        cat_row = QHBoxLayout()
        cat_row.addWidget(QLabel("Type"))
        self.category = QComboBox()
        self._fill_types(entry.category if entry else "")
        self.repeat = QCheckBox("Repeat every year")
        self.repeat.setChecked(bool(entry and entry.yearly))
        self.category.currentIndexChanged.connect(self._category_changed)
        cat_row.addWidget(self.category)
        if edit_types is not None:
            types_btn = QPushButton("Types…")
            types_btn.setProperty("flat", True)
            types_btn.setCursor(Qt.PointingHandCursor)
            types_btn.setToolTip("Add, rename or recolour types")
            types_btn.clicked.connect(self._edit_types)
            cat_row.addWidget(types_btn)
        cat_row.addWidget(self.repeat)
        cat_row.addStretch(1)
        lay.addLayout(cat_row)

        self.text = QPlainTextEdit(entry.text if entry else "")
        self.text.setPlaceholderText("Note for this day (leave empty to just mark the day)")
        self.text.setFixedHeight(84)
        self.text.setTabChangesFocus(True)
        lay.addWidget(self.text)

        lead = QHBoxLayout()
        self.notify = QCheckBox("Show at the top of my notes")
        self.notify.setToolTip("Lists this note under Coming up, counting from its first day")
        self.lead = QSpinBox()
        self.lead.setRange(0, 365)
        self.lead.setSuffix(" days before")
        self.lead.setSpecialValueText("on the day")
        on = entry.lead_days is not None if entry else False
        self.lead.setValue(entry.lead_days if entry and entry.lead_days is not None else default_lead)
        self.notify.setChecked(on)
        self.lead.setEnabled(on)
        self.notify.toggled.connect(self.lead.setEnabled)
        lead.addWidget(self.notify)
        lead.addWidget(self.lead, 1)
        lay.addLayout(lead)

        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        box.button(QDialogButtonBox.Save).setProperty("primary", True)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        if entry is not None and entry.id >= 0:
            delete = box.addButton("Delete", QDialogButtonBox.DestructiveRole)
            delete.clicked.connect(self._delete)
        lay.addWidget(box)
        self.text.setFocus()

    def _fill_types(self, current: str) -> None:
        self.category.blockSignals(True)
        self.category.clear()
        for key, t in TYPES.items():
            self.category.addItem(make_icon("dot", card_accent(t.color)) if t.color else QIcon(), t.label, key)
        self.category.setCurrentIndex(max(0, self.category.findData(current)))
        self.category.blockSignals(False)

    def _edit_types(self) -> None:
        current = self.category.currentData()
        self.edit_types(self)
        self._fill_types(current if current in TYPES else "")

    def _category_changed(self, _i: int) -> None:
        """A type brings its own colour, and repeats yearly if it is set to."""
        t = TYPES.get(self.category.currentData() or "")
        if self.category.currentData() and t:
            self.repeat.setChecked(t.yearly)
            if t.color:
                self.color.setCurrentIndex(max(0, self.color.findData(t.color)))

    def _range_toggled(self, on: bool) -> None:
        self.end.setEnabled(on)
        self.from_label.setText("From" if on else "Day")

    def _start_changed(self, qd) -> None:
        start = qd.toPython()
        if self.end.date().toPython() <= start:
            self.end.setDate(start + timedelta(days=1))
        self.end.setMinimumDate(qd)

    def _delete(self) -> None:
        self.deleted = True
        self.accept()

    def values(self) -> dict:
        start, end = self.day.date().toPython(), self.end.date().toPython()
        return {
            "day": start,
            "end_day": end if self.range.isChecked() and end > start else None,
            "text": self.text.toPlainText().strip(),
            "color": self.color.currentData(),
            "lead_days": self.lead.value() if self.notify.isChecked() else None,
            "repeat": "yearly" if self.repeat.isChecked() else None,
            "category": self.category.currentData() or "",
        }


class CalendarPanel(QFrame):
    """Month header, grid and the selected day's notes and due cards."""

    changed = Signal()                     # calendar entries added/edited/deleted
    open_card = Signal(int)
    card_dropped = Signal(int, object)     # card id, date
    open_changed = Signal(bool)

    def __init__(self, p: Palette, db, due_cards: Callable[[date, date], list[DueCard]],
                 get_setting: Callable[[str], object],
                 put_setting: Callable[[str, object], None] | None = None):
        super().__init__()
        self.setObjectName("calendar")
        self.p = p
        self.db = db
        self.due_cards = due_cards
        self.get_setting = get_setting
        self.put_setting = put_setting or (lambda _k, _v: None)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(4)

        head = QHBoxLayout()
        head.setSpacing(2)
        self.fold_btn = QToolButton()
        self.fold_btn.setToolTip("Show or hide the calendar")
        self.fold_btn.setIconSize(QSize(14, 14))
        self.fold_btn.clicked.connect(lambda: self.set_open(not self.is_open))
        self.title = QPushButton()
        self.title.setObjectName("calendarTitle")
        self.title.setProperty("flat", True)
        self.title.setCursor(Qt.PointingHandCursor)
        self.title.setToolTip("Go to today")
        self.title.clicked.connect(self.go_today)
        self.prev_btn = QToolButton()
        self.prev_btn.setText("‹")
        self.prev_btn.setToolTip("Previous month")
        self.prev_btn.clicked.connect(lambda: self.step(-1))
        self.next_btn = QToolButton()
        self.next_btn.setText("›")
        self.next_btn.setToolTip("Next month")
        self.next_btn.clicked.connect(lambda: self.step(1))
        self.list_btn = QToolButton()
        self.list_btn.setToolTip("All events as a list: birthdays, public holidays and the rest")
        self.list_btn.setIconSize(QSize(14, 14))
        self.list_btn.clicked.connect(self.open_events)
        for b in (self.prev_btn, self.next_btn, self.list_btn):
            b.setObjectName("calendarStep")
            b.setCursor(Qt.PointingHandCursor)
        head.addWidget(self.fold_btn)
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.list_btn)
        head.addWidget(self.prev_btn)
        head.addWidget(self.next_btn)
        lay.addLayout(head)

        self.body = QWidget()
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(4)
        self.grid = MonthGrid(p)
        self.grid.day_clicked.connect(self.select)
        self.grid.day_activated.connect(self.add_entry)
        self.grid.month_step.connect(self.step)
        self.grid.card_dropped.connect(self.card_dropped)
        bl.addWidget(self.grid)

        day_head = QHBoxLayout()
        self.day_label = QLabel()
        self.day_label.setStyleSheet("font-weight: 700;")
        self.add_btn = QPushButton("+ Add")
        self.add_btn.setProperty("flat", True)
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.setToolTip("Add a note or mark to this day (or double-click a day)")
        self.add_btn.clicked.connect(lambda: self.add_entry(self.grid.selected))
        day_head.addWidget(self.day_label, 1)
        day_head.addWidget(self.add_btn)
        bl.addLayout(day_head)
        self.items_box = QVBoxLayout()
        self.items_box.setSpacing(2)
        bl.addLayout(self.items_box)
        lay.addWidget(self.body)

        set_types(get_setting("calendar_types"))
        self.is_open = bool(get_setting("calendar_open"))
        self.body.setVisible(self.is_open)
        self.apply_theme(p)

    # ----------------------------------------------------------- navigation
    def set_open(self, on: bool) -> None:
        self.is_open = on
        self.body.setVisible(on)
        self._update_head()
        self.open_changed.emit(on)

    def step(self, delta: int) -> None:
        self.grid.year, self.grid.month = add_months(self.grid.year, self.grid.month, delta)
        self.refresh()

    def go_today(self) -> None:
        self.select(date.today())

    def select(self, d: date) -> None:
        self.grid.selected = d
        self.grid.year, self.grid.month = d.year, d.month
        if not self.is_open:
            self.set_open(True)
        self.refresh()

    # ------------------------------------------------------------- entries
    def add_entry(self, d: date) -> None:
        self.grid.selected = d
        dlg = EntryDialog(self.window(), d, None, int(self.get_setting("calendar_lead_days") or 0),
                          str(self.get_setting("calendar_last_color") or "blue"), self.edit_types)
        if dialogs.run(dlg) != QDialog.DialogCode.Accepted:
            self.refresh()
            return
        v = dlg.values()
        self.db.add_calendar_entry(v["day"], v["text"], v["color"], v["lead_days"], v["end_day"],
                                   v["repeat"], v["category"])
        self.put_setting("calendar_last_color", v["color"])
        self.grid.selected = v["day"]
        self.changed.emit()
        self.select(v["day"])

    def edit_entry(self, entry_id: int, parent: QWidget | None = None, navigate: bool = True) -> bool:
        entry = self.db.calendar_entry(entry_id)
        if entry is None:
            return False
        dlg = EntryDialog(parent or self.window(), entry.date, entry,
                          int(self.get_setting("calendar_lead_days") or 0), edit_types=self.edit_types)
        if dialogs.run(dlg) != QDialog.DialogCode.Accepted:
            return False
        if dlg.deleted:
            self.db.delete_calendar_entry(entry_id)
            self.changed.emit()
            self.refresh()
            return True
        v = dlg.values()
        self.db.update_calendar_entry(entry_id, **v)
        self.changed.emit()
        if not navigate:
            self.refresh()
        elif v["repeat"] == "yearly" and v["day"].year != self.grid.selected.year:
            self.refresh()             # stay in this year; the stored date may be the year of birth
        else:
            self.select(v["day"])
        return True

    def delete_entry(self, entry_id: int) -> None:
        self.db.delete_calendar_entry(entry_id)
        self.changed.emit()
        self.refresh()

    def _entry_menu(self, entry_id: int, widget: QWidget, pos: QPoint) -> None:
        menu = QMenu(self)
        menu.addAction("Edit…", lambda: self.edit_entry(entry_id))
        menu.addAction("Delete", lambda: self.delete_entry(entry_id))
        menu.addSeparator()
        menu.addAction("All events…", self.open_events)
        menu.exec(widget.mapToGlobal(pos))

    def _holiday_menu(self, e: CalEntry, widget: QWidget, pos: QPoint) -> None:
        menu = QMenu(self)
        menu.addAction("Edit…", lambda: self.edit_holiday(e))
        colours = menu.addMenu("Colour")
        for key, (name, hex_) in CARD_COLORS.items():
            colours.addAction(make_icon("dot", hex_), name, lambda k=key: self.set_holiday_color(e.text, k))
        menu.addAction("Hide this holiday", lambda: self.hide_holiday(e.text))
        menu.addSeparator()
        menu.addAction("All events…", self.open_events)
        menu.exec(widget.mapToGlobal(pos))

    # ------------------------------------------------- built-in holidays
    def holiday_prefs(self) -> dict:
        prefs = self.get_setting("holiday_prefs") or {}
        return {"hidden": list(prefs.get("hidden") or []), "colors": dict(prefs.get("colors") or {})}

    def _save_prefs(self, prefs: dict) -> None:
        self.put_setting("holiday_prefs", prefs)
        self.refresh()

    def set_holiday_color(self, name: str, color: str) -> None:
        """Colour of a built-in holiday (and of its Monday holiday), every year."""
        prefs = self.holiday_prefs()
        prefs["colors"][holidays_za.base_name(name)] = color
        self._save_prefs(prefs)

    def hide_holiday(self, name: str, day: date | None = None) -> None:
        """Hide a built-in holiday every year, or only on ``day``."""
        prefs = self.holiday_prefs()
        key = f"{name}@{day.isoformat()}" if day else name
        if key not in prefs["hidden"]:
            prefs["hidden"].append(key)
        self._save_prefs(prefs)

    def show_holiday(self, name: str, day: date) -> None:
        prefs = self.holiday_prefs()
        prefs["hidden"] = [k for k in prefs["hidden"] if k not in (name, f"{name}@{day.isoformat()}")]
        self._save_prefs(prefs)

    def adopt_holiday(self, e: CalEntry, **fields) -> CalEntry:
        """Turn a built-in holiday into your own, editable entry. Fixed-date
        holidays repeat every year; Easter and Monday holidays are for this
        year only (they fall on other dates in other years)."""
        v = {"day": e.date, "text": e.text, "color": e.color, "lead_days": None, "end_day": None,
             "repeat": "yearly" if holidays_za.same_date_every_year(e.text) else None,
             "category": "holiday"}
        v.update(fields)
        new = self.db.add_calendar_entry(**v)
        if new.date != e.date or new.headline.casefold() != e.text.casefold():
            # It no longer sits on the holiday's day under its name: hide the built-in one.
            self.hide_holiday(e.text, None if holidays_za.same_date_every_year(e.text) else e.date)
        self.changed.emit()
        self.refresh()
        return new

    def edit_holiday(self, e: CalEntry, parent: QWidget | None = None) -> bool:
        dlg = EntryDialog(parent or self.window(), e.date, e, int(self.get_setting("calendar_lead_days") or 0),
                          edit_types=self.edit_types)
        if dialogs.run(dlg) != QDialog.DialogCode.Accepted:
            return False
        self.adopt_holiday(e, **dlg.values())
        return True

    def edit_types(self, parent: QWidget | None = None) -> None:
        dialogs.run(TypesDialog(parent or self.window(), self))
        self.changed.emit()
        self.refresh()

    def save_types(self, types: dict[str, CalType], deleted: str | None = None) -> None:
        if deleted:
            self.db.clear_calendar_category(deleted)
        self.put_setting("calendar_types", save_types(types))
        set_types(self.get_setting("calendar_types"))

    def open_events(self) -> None:
        dlg = EventsDialog(self.window(), self, self.grid.year)
        dialogs.run(dlg)
        self.changed.emit()
        self.refresh()

    # ------------------------------------------------------------- refresh
    def _update_head(self) -> None:
        g = self.grid
        self.title.setText(date(g.year, g.month, 1).strftime("%B %Y"))
        self.fold_btn.setIcon(make_icon("chevron_down" if self.is_open else "chevron_right", self.p.muted))
        self.list_btn.setIcon(make_icon("checklist", self.p.muted))
        self.prev_btn.setVisible(self.is_open)
        self.next_btn.setVisible(self.is_open)

    def refresh(self) -> None:
        self._update_head()
        days = self.grid.days()
        start, end = days[0], days[-1]
        entries = self.db.calendar_entries(start, end)
        if self.get_setting("sa_holidays"):
            entries += builtin_holidays(start, end, self.holiday_prefs(), entries)
            entries.sort(key=lambda e: e.day)
        cards = self.due_cards(start, end)
        dots: dict[date, list[str]] = {}
        marks: dict[date, str] = {}
        ranges: list[tuple[date, date, str]] = []
        holidays: dict[date, str] = {}
        # Any entry with a type colours its day number; a public holiday wins
        # when a day has several.
        for e in sorted((e for e in entries if e.category), key=lambda e: e.category != "holiday"):
            for i in range((e.end - e.date).days + 1):
                holidays.setdefault(e.date + timedelta(days=i), card_accent(e.color))
        for e in entries:
            if e.is_range:
                ranges.append((e.date, e.end, card_accent(e.color)))
            elif e.text.strip():
                dots.setdefault(e.date, []).append(card_accent(e.color))
            else:
                marks.setdefault(e.date, card_accent(e.color))
        for c in cards:
            dots.setdefault(c.day, []).append(card_accent(c.color))
        self.grid.dots = dots
        self.grid.marks = marks
        self.grid.ranges = ranges
        self.grid.holidays = holidays
        self.grid.update()
        self._fill_day([e for e in entries if e.covers(self.grid.selected)],
                       sorted((c for c in cards if c.day == self.grid.selected),
                              key=lambda c: c.due_time or "99"))

    def _fill_day(self, entries: list[CalEntry], cards: list[DueCard]) -> None:
        while self.items_box.count():
            item = self.items_box.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        today = date.today()
        d = self.grid.selected
        label = "Today" if d == today else "Tomorrow" if d == today + timedelta(days=1) else ""
        self.day_label.setText(f"{label} · {short_day(d, today)}" if label else short_day(d, today))
        for e in entries:
            notes = []
            if type_label(e.category):
                notes.append(type_label(e.category))
            elif e.yearly:
                notes.append("every year")
            if e.is_range:
                notes.append(range_text(e.date, e.end, today))
            if e.lead_days is not None:
                notes.append("heads-up on the day" if e.lead_days == 0 else f"heads-up {e.lead_days}d before")
            if e.id < 0:                     # built-in South African public holiday
                row = self._row(card_accent(e.color), e.text, "Public holiday",
                                lambda _=None, h=e: self.edit_holiday(h),
                                lambda pos, w, h=e: self._holiday_menu(h, w, pos))
                row.setToolTip("South African public holiday (built in) · click to edit · right-click for more")
                self.items_box.addWidget(row)
                continue
            self.items_box.addWidget(self._row(
                card_accent(e.color), entry_title(e, full=True),
                " · ".join(notes),
                lambda _=None, i=e.id: self.edit_entry(i),
                lambda pos, w, i=e.id: self._entry_menu(i, w, pos),
                muted_text=not e.text.strip()))
        for c in cards:
            self.items_box.addWidget(self._row(
                card_accent(c.color), c.title or "Untitled note",
                f"due {c.due_time}" if c.due_time else "due",
                lambda _=None, i=c.id: self.open_card.emit(i), None, icon="cards"))
        if not entries and not cards:
            empty = QLabel("Nothing on this day. Double-click a day to add a note, "
                           "or drag a card here to set its due date.")
            empty.setProperty("muted", True)
            empty.setWordWrap(True)
            self.items_box.addWidget(empty)

    def _row(self, color: str, text: str, note: str, on_click, on_menu, icon: str = "",
             muted_text: bool = False) -> QWidget:
        row = QFrame()
        row.setObjectName("calendarItem")
        row.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(row)
        h.setContentsMargins(6, 3, 6, 3)
        h.setSpacing(6)
        if icon:
            ic = QLabel()
            ic.setPixmap(make_icon(icon, color, 12).pixmap(12, 12))
            h.addWidget(ic, 0, Qt.AlignTop)
        else:
            h.addWidget(_dot(color), 0, Qt.AlignVCenter)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setTextFormat(Qt.PlainText)
        if muted_text:
            lab.setProperty("muted", True)
        h.addWidget(lab, 1)
        if note:
            n = QLabel(note)
            n.setProperty("muted", True)
            h.addWidget(n, 0, Qt.AlignTop)
        row.mouseReleaseEvent = lambda e: on_click() if e.button() == Qt.LeftButton else None  # type: ignore
        if on_menu is not None:
            row.setContextMenuPolicy(Qt.CustomContextMenu)
            row.customContextMenuRequested.connect(lambda pos, r=row: on_menu(pos, r))
            row.setToolTip("Click to edit · right-click for more")
        else:
            row.setToolTip("Show this note")
        return row

    def apply_theme(self, p: Palette) -> None:
        self.p = p
        self.grid.p = p
        self._update_head()
        self.grid.update()


class EventsDialog(QDialog):
    """Every event in a year as a list: change type and colour in place,
    edit, delete, and edit, recolour or hide the built-in public holidays."""

    COLUMNS = ("Date", "Name", "Type", "Colour", "Repeats")

    def __init__(self, parent: QWidget | None, panel: "CalendarPanel", year: int):
        super().__init__(parent)
        self.panel = panel
        self.db = panel.db
        self.year = year
        self.entries: list[CalEntry] = []
        self.hidden: set[int] = set()          # row numbers of hidden built-in holidays
        self.setWindowTitle("Calendar events")
        self.setMinimumSize(700, 480)
        lay = QVBoxLayout(self)

        top = QHBoxLayout()
        prev_btn, next_btn = QToolButton(), QToolButton()
        prev_btn.setText("‹")
        next_btn.setText("›")
        prev_btn.setToolTip("Previous year")
        next_btn.setToolTip("Next year")
        prev_btn.clicked.connect(lambda: self.set_year(self.year - 1))
        next_btn.clicked.connect(lambda: self.set_year(self.year + 1))
        self.year_label = QLabel()
        self.year_label.setStyleSheet("font-weight: 700;")
        top.addWidget(prev_btn)
        top.addWidget(self.year_label)
        top.addWidget(next_btn)
        top.addStretch(1)
        top.addWidget(QLabel("Show"))
        self.filter = QComboBox()
        self._fill_filter()
        self.filter.currentIndexChanged.connect(lambda _i: self.reload())
        top.addWidget(self.filter)
        lay.addLayout(top)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.cellDoubleClicked.connect(lambda r, _c: self.edit_row(r))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        lay.addWidget(self.table, 1)

        hint = QLabel("Change a row's type or colour in place, or select several rows and right-click. "
                      "Editing a built-in holiday makes it your own.")
        hint.setProperty("muted", True)
        hint.setWordWrap(True)
        lay.addWidget(hint)

        buttons = QHBoxLayout()
        self.add_btn = QPushButton("Add…")
        self.edit_btn = QPushButton("Edit…")
        self.delete_btn = QPushButton("Delete")
        self.show_btn = QPushButton("Show again")
        self.show_btn.setToolTip("Show the selected hidden public holidays again")
        self.types_btn = QPushButton("Types…")
        self.types_btn.setToolTip("Add, rename, recolour or delete types")
        self.types_btn.clicked.connect(self.edit_types)
        close = QPushButton("Close")
        close.setProperty("primary", True)
        self.add_btn.clicked.connect(self.add)
        self.edit_btn.clicked.connect(lambda: self.edit_row(self.table.currentRow()))
        self.delete_btn.clicked.connect(lambda: self.delete_rows(self.selected_rows()))
        self.show_btn.clicked.connect(lambda: self.show_rows(self.selected_rows()))
        close.clicked.connect(self.accept)
        for b in (self.add_btn, self.edit_btn, self.delete_btn, self.show_btn):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(self.types_btn)
        buttons.addWidget(close)
        lay.addLayout(buttons)
        self.reload()

    # ------------------------------------------------------------ contents
    def _fill_filter(self) -> None:
        current = self.filter.currentData() if self.filter.count() else None
        self.filter.blockSignals(True)
        self.filter.clear()
        self.filter.addItem("All types", None)
        for k, t in TYPES.items():
            self.filter.addItem("No type" if not k else t.label, k)
        i = self.filter.findData(current)
        self.filter.setCurrentIndex(i if current is not None and i >= 0 else 0)
        self.filter.blockSignals(False)

    def edit_types(self) -> None:
        self.panel.edit_types(self)
        self._fill_filter()
        self.reload()

    def set_year(self, year: int) -> None:
        self.year = year
        self.reload()

    def reload(self) -> None:
        self.year_label.setText(str(self.year))
        start, end = date(self.year, 1, 1), date(self.year, 12, 31)
        own: dict[int, CalEntry] = {}
        for e in self.db.calendar_entries(start, end):
            if e.id not in own or (e.date.year == self.year and own[e.id].date.year != self.year):
                own[e.id] = e
        entries = list(own.values())
        builtin: list[CalEntry] = []
        hidden_keys: set[str] = set()
        if self.panel.get_setting("sa_holidays"):
            prefs = self.panel.holiday_prefs()
            builtin = builtin_holidays(start, end, prefs, entries, include_hidden=True)
            hidden_keys = set(prefs["hidden"])
        key = self.filter.currentData()
        rows = [e for e in entries + builtin if key is None or e.category == key]
        rows.sort(key=lambda e: (e.day, e.id < 0, e.text.casefold()))
        self.entries = rows
        self.hidden = {i for i, e in enumerate(rows) if e.id < 0 and is_hidden(e.text, e.date, hidden_keys)}

        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        today = date.today()
        muted = QColor(self.panel.p.muted)
        for i, e in enumerate(rows):
            when = f"{e.date:%a} {e.date.day} {e.date:%b}"
            if e.is_range:
                when += f" – {e.end:%a} {e.end.day} {e.end:%b}"
            name = entry_title(e, full=True) + (" (hidden)" if i in self.hidden else "")
            repeats = "Built in, " + holiday_rule(e.text).replace("Every", "every") if e.id < 0 else "Every year" if e.yearly else "Once"
            for col, text in ((0, when), (1, name), (4, repeats)):
                item = QTableWidgetItem(text)
                if i in self.hidden:
                    item.setForeground(muted)
                if col == 1 and e.id < 0:
                    item.setToolTip("South African public holiday, built in. Editing it makes it your own.")
                if col == 0:
                    item.setToolTip(range_text(e.date, e.end, today) if e.is_range else short_day(e.date, today))
                self.table.setItem(i, col, item)

            kind = QComboBox()
            for k, t in TYPES.items():
                kind.addItem(make_icon("dot", card_accent(t.color)) if t.color else QIcon(), t.label, k)
            kind.setCurrentIndex(max(0, kind.findData(e.category)))
            kind.currentIndexChanged.connect(lambda _i, ent=e, w=kind: self.set_type([ent], w.currentData()))
            self.table.setCellWidget(i, 2, kind)

            colour = QComboBox()
            for k, (label, hex_) in CARD_COLORS.items():
                colour.addItem(make_icon("dot", hex_), label, k)
            colour.setCurrentIndex(max(0, colour.findData(e.color)))
            colour.currentIndexChanged.connect(lambda _i, ent=e, w=colour: self.set_color([ent], w.currentData()))
            self.table.setCellWidget(i, 3, colour)
        if not rows:
            self.table.setRowCount(1)
            empty = QTableWidgetItem("Nothing in this year.")
            empty.setForeground(muted)
            self.table.setItem(0, 1, empty)
            self.entries = []
        self._update_buttons()

    def _later(self) -> None:
        # Rebuilding the table from inside one of its combo boxes' signals would
        # delete the combo box while it is still emitting; wait a moment.
        QTimer.singleShot(0, self.reload)

    def selected_rows(self) -> list[int]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [r for r in rows if r < len(self.entries)]

    def _update_buttons(self) -> None:
        rows = self.selected_rows()
        self.edit_btn.setEnabled(len(rows) == 1)
        self.delete_btn.setEnabled(bool(rows) and any(r not in self.hidden for r in rows))
        self.delete_btn.setText("Hide" if rows and all(self.entries[r].id < 0 for r in rows) else "Delete")
        self.show_btn.setVisible(any(r in self.hidden for r in rows))

    # ------------------------------------------------------------- changes
    def set_type(self, entries: list[CalEntry], key: str) -> None:
        """New type; Birthday and Public holiday also repeat yearly in their own colour."""
        for e in entries:
            if e.category == key:
                continue
            fields: dict = {"category": key}
            t = TYPES.get(key)
            if key and t:
                if t.yearly:
                    fields["repeat"] = "yearly"
                if t.color:
                    fields["color"] = t.color
            if e.id < 0:
                fields.pop("repeat", None)
                self.panel.adopt_holiday(e, **fields)
            else:
                self.db.update_calendar_entry(e.id, **fields)
        self._later()

    def set_color(self, entries: list[CalEntry], color: str) -> None:
        for e in entries:
            if e.id < 0:
                self.panel.set_holiday_color(e.text, color)
            else:
                self.db.update_calendar_entry(e.id, color=color)
        self._later()

    def add(self) -> None:
        day = date.today() if date.today().year == self.year else date(self.year, 1, 1)
        dlg = EntryDialog(self, day, None, int(self.panel.get_setting("calendar_lead_days") or 0),
                          str(self.panel.get_setting("calendar_last_color") or "blue"), self.panel.edit_types)
        key = self.filter.currentData()
        if key:
            dlg.category.setCurrentIndex(max(0, dlg.category.findData(key)))
        if dialogs.run(dlg) == QDialog.DialogCode.Accepted:
            v = dlg.values()
            self.db.add_calendar_entry(**v)
            self.panel.put_setting("calendar_last_color", v["color"])
            self.reload()

    def edit_row(self, row: int) -> None:
        if not 0 <= row < len(self.entries):
            return
        e = self.entries[row]
        if e.id < 0:
            self.panel.edit_holiday(e, self)
        else:
            self.panel.edit_entry(e.id, self, navigate=False)
        self.reload()

    def delete_rows(self, rows: list[int]) -> None:
        own = [self.entries[r] for r in rows if self.entries[r].id >= 0]
        builtin = [self.entries[r] for r in rows if self.entries[r].id < 0 and r not in self.hidden]
        if own:
            what = f"“{entry_title(own[0])}”" if len(own) == 1 else f"{len(own)} events"
            if dialogs.message(self, "Delete", f"Delete {what}?", "question", ("Delete", "Cancel")) != "Delete":
                return
        for e in own:
            self.db.delete_calendar_entry(e.id)
        for e in builtin:
            self.panel.hide_holiday(e.text)
        self.reload()

    def show_rows(self, rows: list[int]) -> None:
        for r in rows:
            if r in self.hidden:
                e = self.entries[r]
                self.panel.show_holiday(e.text, e.date)
        self.reload()

    def _menu(self, pos: QPoint) -> None:
        rows = self.selected_rows()
        if not rows:
            return
        entries = [self.entries[r] for r in rows]
        menu = QMenu(self)
        if len(rows) == 1:
            menu.addAction("Edit…", lambda: self.edit_row(rows[0]))
        types = menu.addMenu("Type")
        for k, t in TYPES.items():
            types.addAction(t.label, lambda k=k: self.set_type(entries, k))
        types.addSeparator()
        types.addAction("Edit types…", self.edit_types)
        colours = menu.addMenu("Colour")
        for k, (label, hex_) in CARD_COLORS.items():
            colours.addAction(make_icon("dot", hex_), label, lambda k=k: self.set_color(entries, k))
        menu.addSeparator()
        if any(r not in self.hidden for r in rows):
            menu.addAction(self.delete_btn.text(), lambda: self.delete_rows(rows))
        if any(r in self.hidden for r in rows):
            menu.addAction("Show again", lambda: self.show_rows(rows))
        menu.exec(self.table.viewport().mapToGlobal(pos))


class TypesDialog(QDialog):
    """Your calendar types: add, rename, recolour, set whether new entries of
    the type repeat every year, delete. Birthday and Public holiday can be
    recoloured but not renamed or deleted."""

    COLUMNS = ("Name", "Colour", "Every year", "")

    def __init__(self, parent: QWidget | None, panel: "CalendarPanel"):
        super().__init__(parent)
        self.panel = panel
        self.types = {k: replace(t) for k, t in TYPES.items() if k}
        self.setWindowTitle("Calendar types")
        self.setMinimumSize(480, 320)
        lay = QVBoxLayout(self)
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemChanged.connect(self._renamed)
        lay.addWidget(self.table, 1)
        hint = QLabel("A type's colour is used for new entries of that type; with Every year ticked "
                      "they repeat yearly. Deleting a type keeps its entries, without a type.")
        hint.setProperty("muted", True)
        hint.setWordWrap(True)
        lay.addWidget(hint)
        buttons = QHBoxLayout()
        add = QPushButton("Add type")
        add.clicked.connect(lambda: self.add())
        close = QPushButton("Close")
        close.setProperty("primary", True)
        close.clicked.connect(self.accept)
        buttons.addWidget(add)
        buttons.addStretch(1)
        buttons.addWidget(close)
        lay.addLayout(buttons)
        self.reload()

    def reload(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.types))
        for i, (k, t) in enumerate(self.types.items()):
            name = QTableWidgetItem(t.label)
            name.setData(Qt.UserRole, k)
            if t.builtin:
                name.setFlags(name.flags() & ~Qt.ItemIsEditable)
                name.setToolTip("Built in: can be recoloured but not renamed")
            else:
                name.setToolTip("Double-click to rename")
            self.table.setItem(i, 0, name)
            colour = QComboBox()
            for ck, (label, hex_) in CARD_COLORS.items():
                colour.addItem(make_icon("dot", hex_), label, ck)
            colour.setCurrentIndex(max(0, colour.findData(t.color or "blue")))
            colour.currentIndexChanged.connect(lambda _i, key=k, w=colour: self._set(key, color=w.currentData()))
            self.table.setCellWidget(i, 1, colour)
            yearly = QCheckBox()
            yearly.setChecked(t.yearly)
            yearly.toggled.connect(lambda on, key=k: self._set(key, yearly=on))
            self.table.setCellWidget(i, 2, yearly)
            if not t.builtin:
                delete = QToolButton()
                delete.setIcon(make_icon("close", self.panel.p.muted))
                delete.setToolTip("Delete this type")
                delete.clicked.connect(lambda _=False, key=k: self.delete(key))
                self.table.setCellWidget(i, 3, delete)
        self.table.blockSignals(False)

    def _save(self, deleted: str | None = None) -> None:
        self.panel.save_types({"": TYPES[""], **self.types}, deleted)

    def _set(self, key: str, **fields) -> None:
        for name, value in fields.items():
            setattr(self.types[key], name, value)
        self._save()

    def _renamed(self, item: QTableWidgetItem) -> None:
        key = item.data(Qt.UserRole)
        label = item.text().strip()
        if key in self.types and not self.types[key].builtin:
            if label:
                self._set(key, label=label)
            else:
                item.setText(self.types[key].label)

    def add(self, label: str | None = None) -> str | None:
        if label is None:
            label = dialogs.ask_text(self, "New type", "Type name:")
        label = (label or "").strip()
        if not label:
            return None
        key = "t_" + uuid.uuid4().hex[:10]
        self.types[key] = CalType(label, "blue", False)
        self._save()
        self.reload()
        return key

    def delete(self, key: str) -> None:
        t = self.types.get(key)
        if t is None or t.builtin:
            return
        if dialogs.message(self, "Delete type", f"Delete the type “{t.label}”? Its entries stay, without a type.",
                           "question", ("Delete", "Cancel")) != "Delete":
            return
        del self.types[key]
        self._save(deleted=key)
        QTimer.singleShot(0, self.reload)


class UpcomingBox(QFrame):
    """'Coming up': calendar notes whose heads-up period has started."""

    day_clicked = Signal(object)
    MAX_ROWS = 5

    def __init__(self):
        super().__init__()
        self.setObjectName("upcoming")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(2)
        self.head = QLabel("COMING UP")
        self.head.setProperty("section", True)
        lay.addWidget(self.head)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(2)
        lay.addLayout(self.rows)

    def set_entries(self, entries: list[CalEntry], today: date) -> int:
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        for e in entries[: self.MAX_ROWS]:
            row = QFrame()
            row.setObjectName("calendarItem")
            row.setCursor(Qt.PointingHandCursor)
            row.setToolTip("Show this day in the calendar")
            h = QHBoxLayout(row)
            h.setContentsMargins(8, 4, 8, 4)
            h.setSpacing(8)
            h.addWidget(_dot(card_accent(e.color)), 0, Qt.AlignVCenter)
            lab = QLabel(entry_title(e) if e.text.strip() or e.category else "Marked day")
            lab.setTextFormat(Qt.PlainText)
            h.addWidget(lab, 1)
            when = QLabel(upcoming_text(e.date, today, e.end))
            when.setProperty("muted", True)
            if e.date <= today:
                when.setStyleSheet("font-weight: 700;")
            h.addWidget(when)
            row.mouseReleaseEvent = (lambda ev, d=e.date: self.day_clicked.emit(d)  # type: ignore
                                     if ev.button() == Qt.LeftButton else None)
            self.rows.addWidget(row)
        if len(entries) > self.MAX_ROWS:
            more = QLabel(f"+{len(entries) - self.MAX_ROWS} more in the calendar")
            more.setProperty("muted", True)
            more.setContentsMargins(8, 0, 0, 0)
            self.rows.addWidget(more)
        return len(entries)
