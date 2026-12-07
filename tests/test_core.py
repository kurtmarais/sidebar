import json
import time
from datetime import date

import pytest

from sidebar_app import backup, secrets_store
from sidebar_app.storage import Database


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "s.db")
    yield d
    d.close()


def test_seed_and_persistence(tmp_path):
    d = Database(tmp_path / "s.db")
    assert [b.name for b in d.boards()] == ["Work", "Research", "Personal"]
    assert len(d.cards()) == 1
    c = d.add_card(d.boards()[1].id, "note", title="Hello", content={"text": "World"})
    d.update_card(c.id, priority=3, due_date="2026-11-03", link_app="excel.exe")
    d.close()
    d2 = Database(tmp_path / "s.db")
    again = d2.card(c.id)
    assert again.title == "Hello" and again.content == {"text": "World"}
    assert again.priority == 3 and again.due() == date(2026, 11, 3)
    assert again.link_app == "excel.exe"
    d2.close()


def test_new_cards_go_on_top_and_order(db):
    a = db.add_card(db.boards()[0].id, "note", title="a")
    b = db.add_card(db.boards()[0].id, "note", title="b")
    assert [c.title for c in db.cards()][:2] == ["b", "a"]
    seed = db.cards()[-1]
    db.set_card_order([a.id, seed.id, b.id])
    assert [c.title for c in db.cards()] == ["a", "Getting started", "b"]


def test_archive_and_reminders(db):
    c = db.add_card(db.boards()[0].id, "note", title="call")
    db.update_card(c.id, remind_at=time.time() - 5)
    assert [r.id for r in db.due_reminders()] == [c.id]
    db.archive_card(c.id)
    assert db.card(c.id).archived and db.card(c.id).archived_at
    assert db.due_reminders() == []
    db.archive_card(c.id, False)
    assert not db.card(c.id).archived


def test_delete_board_cascades_and_keeps_last(db):
    b = db.add_board("Temp")
    c = db.add_card(b.id, "note")
    db.delete_board(b.id)
    assert db.card(c.id) is None
    for other in db.boards()[1:]:
        db.delete_board(other.id)
    with pytest.raises(ValueError):
        db.delete_board(db.boards()[0].id)


def test_search_text_and_window_match(db):
    c = db.add_card(db.boards()[0].id, "checklist", title="Trip",
                    content={"items": [{"text": "Book Hotel", "done": False}]})
    assert "book hotel" in c.search_text()
    s = db.add_card(db.boards()[0].id, "secret", title="Bank", content={"cipher": "xxx"})
    assert s.search_text() == "bank"
    c.link_app, c.link_title = "excel.exe", "budget"
    assert c.matches_window("EXCEL.EXE", "Q4 Budget.xlsx - Excel")
    assert not c.matches_window("excel.exe", "Other.xlsx")
    assert not c.matches_window("winword.exe", "budget.docx")
    c.link_app = ""
    assert c.matches_window("chrome.exe", "Budget sheet - Google Chrome")


def test_restore_merges_without_overwriting(tmp_path, db):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "x.png").write_bytes(b"png")
    db.add_card(db.boards()[0].id, "image", title="pic", content={"asset": "x.png"})
    db.add_card(db.boards()[0].id, "secret", title="hidden", content={"cipher": "c"})
    out = tmp_path / "b.json"
    backup.export_json(db, out, assets)
    data = json.loads(out.read_text())
    assert "x.png" in data["assets"]
    assert all(c["type"] != "secret" for c in data["cards"])

    other = Database(tmp_path / "other.db")
    other.add_board("Extra")
    assets2 = tmp_path / "assets2"
    added = backup.import_json(other, out, assets2, tmp_path / "bk")
    assert added == 2  # seed checklist + image
    assert (assets2 / "x.png").read_bytes() == b"png"
    assert backup.import_json(other, out, assets2, tmp_path / "bk") == 0  # idempotent
    assert {b.name for b in other.boards()} >= {"Work", "Research", "Personal", "Extra"}
    other.close()


def test_markdown_export(tmp_path, db):
    db.add_card(db.boards()[0].id, "code", title="Snip", content={"text": "x = 1", "language": "python"})
    out = tmp_path / "n.md"
    backup.export_markdown(db, out)
    text = out.read_text()
    assert "```python" in text and "- [x] Rest the cursor" in text


def test_auto_backup_rolls(tmp_path, db):
    first = backup.auto_backup(db, tmp_path / "bk")
    assert first and first.exists()
    assert backup.auto_backup(db, tmp_path / "bk") is None


# ---------------------------------------------------------------- secrets
def fake_protect(data, key):
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(data))


def test_secret_roundtrip_and_wrong_pin():
    c = secrets_store.create("1234", "pw: hunter2", fake_protect)
    assert "hunter2" not in json.dumps(c)
    assert secrets_store.check_pin(c, "1234") and not secrets_store.check_pin(c, "0000")
    text, key = secrets_store.reveal(c, "1234", fake_protect)
    assert text == "pw: hunter2"
    c2 = secrets_store.seal_with_key(c, key, "new", fake_protect)
    assert secrets_store.reveal(c2, "1234", fake_protect)[0] == "new"
    with pytest.raises(ValueError):
        secrets_store.reveal(c, "9999", fake_protect)
    with pytest.raises(ValueError):
        secrets_store.create("123", "x", fake_protect)


def test_pin_guard_lockout():
    now = [100.0]
    g = secrets_store.PinGuard(clock=lambda: now[0])
    for _ in range(5):
        assert g.wait_seconds() == 0
        g.record(False)
    assert g.wait_seconds() == 30
    now[0] += 31
    assert g.wait_seconds() == 0


# ------------------------------------------------------------- due times
def test_due_badge_with_and_without_time():
    from datetime import datetime
    from sidebar_app.cards import due_badge
    now = datetime(2026, 11, 3, 13, 0)
    d = now.date()
    assert due_badge(d, now) == ("Today", "today")
    assert due_badge(d, now, "14:30") == ("Today 14:30", "today")
    assert due_badge(d, now, "09:00") == ("Overdue 09:00", "overdue")      # time passed: overdue already
    assert due_badge(date(2026, 11, 4), now, "08:15") == ("Tomorrow 08:15", "tomorrow")
    assert due_badge(date(2026, 11, 2), now, "18:00") == ("Overdue", "overdue")
    assert due_badge(date(2026, 11, 9), now, "10:00")[0] == "Due Mon 9 Nov 10:00"


def test_due_at_and_today_view(db):
    from datetime import datetime
    from sidebar_app.cardlist import today_section
    c = db.add_card(db.boards()[0].id, "checklist", title="Report")
    db.update_card(c.id, due_date="2026-11-03", due_time="09:30")
    card = db.card(c.id)
    assert card.due_time == "09:30" and card.due_at() == datetime(2026, 11, 3, 9, 30)

    class W:
        pass
    w = W()
    w.card = card
    assert today_section(w, date(2026, 11, 3), datetime(2026, 11, 3, 9, 0)) == "Today"
    assert today_section(w, date(2026, 11, 3), datetime(2026, 11, 3, 10, 0)) == "Overdue"
    db.update_card(c.id, due_time=None)
    w.card = db.card(c.id)
    assert today_section(w, date(2026, 11, 3), datetime(2026, 11, 3, 22, 0)) == "Today"   # no time: due all day


# ------------------------------------------------------------- calendar
def test_calendar_storage(tmp_path):
    from datetime import date, timedelta
    db = Database(tmp_path / "c.db")
    today = date(2026, 11, 25)
    a = db.add_calendar_entry(today + timedelta(days=3), "Review", "orange", 3)
    db.add_calendar_entry(today + timedelta(days=4), "Too early", "blue", 3)
    db.add_calendar_entry(today + timedelta(days=1), "", "green", None)           # mark: never
    db.add_calendar_entry(today - timedelta(days=1), "Passed", "red", 10)
    db.add_calendar_entry(today, "On the day", "teal", 0)
    assert [e.text for e in db.upcoming_entries(today)] == ["On the day", "Review"]
    assert len(db.calendar_entries(today, today + timedelta(days=1))) == 2
    db.update_calendar_entry(a.id, day=today + timedelta(days=30), text="Moved")
    assert db.calendar_entry(a.id).day == (today + timedelta(days=30)).isoformat()

    # Backups carry the calendar; restoring twice adds nothing twice.
    data = db.export_data()
    other = Database(tmp_path / "d.db")
    other.import_data(data)
    other.import_data(data)
    assert sorted(e.text for e in other.calendar_entries()) == sorted(e.text for e in db.calendar_entries())


def test_calendar_migration_from_v4(tmp_path):
    import sqlite3
    db = Database(tmp_path / "old.db")
    db.conn.execute("DROP TABLE calendar_entries")
    db.conn.execute("PRAGMA user_version = 4")
    db.conn.commit()
    db.close()
    db = Database(tmp_path / "old.db")
    assert db.conn.execute("PRAGMA user_version").fetchone()[0] == 7
    db.add_calendar_entry(__import__("datetime").date(2026, 12, 1), "ok")
    assert sqlite3.connect(tmp_path / "old.db").execute("SELECT text FROM calendar_entries").fetchone()[0] == "ok"


def test_calendar_helpers():
    from datetime import date
    from sidebar_app.calendar_panel import add_months, month_grid, upcoming_text
    days = month_grid(2026, 11, 0)                    # Monday start
    assert len(days) == 42 and days[0] == date(2026, 10, 26) and days[0].weekday() == 0
    assert month_grid(2026, 11, 6)[0] == date(2026, 11, 1)   # Sunday start; 1 Nov 2026 is a Sunday
    assert add_months(2026, 12, 1) == (2027, 1) and add_months(2026, 1, -1) == (2025, 12)
    today = date(2026, 11, 25)
    assert upcoming_text(today, today) == "Today"
    assert upcoming_text(date(2026, 11, 26), today) == "Tomorrow"
    assert upcoming_text(date(2026, 11, 28), today) == "in 3 days · Sat 28 Nov"


def test_calendar_ranges_storage(tmp_path):
    from datetime import date, timedelta
    from sidebar_app.calendar_panel import range_text, upcoming_text
    db = Database(tmp_path / "r.db")
    today = date(2026, 12, 7)
    trip = db.add_calendar_entry(date(2026, 12, 5), "Trip", "teal", 2, end_day=date(2026, 12, 9))
    db.add_calendar_entry(date(2026, 12, 20), "Odd", end_day=date(2026, 12, 20))   # same day: single
    assert db.calendar_entries()[1].end_day is None
    # Overlapping queries find a range that started before the window.
    assert [e.text for e in db.calendar_entries(date(2026, 12, 8), date(2026, 12, 8))] == ["Trip"]
    # Still "coming up" while it is going on, gone after it ends.
    assert [e.text for e in db.upcoming_entries(today)] == ["Trip"]
    assert db.upcoming_entries(date(2026, 12, 10)) == []
    assert upcoming_text(trip.date, today, trip.end) == "Now · until Wed 9 Dec"
    assert upcoming_text(trip.date, date(2026, 12, 9), trip.end) == "Ends today"
    assert range_text(date(2026, 12, 5), date(2026, 12, 9), today) == "5–9 Dec"
    assert range_text(date(2026, 11, 28), date(2026, 12, 3), today) == "28 Nov – 3 Dec"
    # Editing the text keeps the range; an end before the start is dropped.
    db.update_calendar_entry(trip.id, text="Holiday")
    assert db.calendar_entry(trip.id).end == date(2026, 12, 9)
    db.update_calendar_entry(trip.id, end_day=date(2026, 12, 1))
    assert db.calendar_entry(trip.id).end_day is None
    # Backups keep the range.
    db.update_calendar_entry(trip.id, end_day=date(2026, 12, 9))
    other = Database(tmp_path / "o.db")
    other.import_data(db.export_data())
    assert [e.end_day for e in other.calendar_entries() if e.text == "Holiday"] == ["2026-12-09"]


def test_calendar_yearly_entries(tmp_path):
    from datetime import date
    from sidebar_app.calendar_panel import entry_title
    db = Database(tmp_path / "y.db")
    mum = db.add_calendar_entry(date(1960, 12, 9), "Mum", "pink", 3, repeat="yearly", category="birthday")
    db.add_calendar_entry(date(2026, 12, 16), "Day of Reconciliation", "red", None,
                          repeat="yearly", category="holiday")
    db.add_calendar_entry(date(2024, 2, 29), "Leap", repeat="yearly")
    db.add_calendar_entry(date(2026, 12, 25), "Once only")

    dec27 = db.calendar_entries(date(2027, 12, 1), date(2027, 12, 31))
    assert [(e.text, e.date) for e in dec27] == [("Mum", date(2027, 12, 9)),
                                                 ("Day of Reconciliation", date(2027, 12, 16))]
    assert entry_title(dec27[0]) == "Mum (67)" and dec27[0].id == mum.id
    # Not shown before the year it was first entered; 29 Feb falls on 28 Feb otherwise.
    assert db.calendar_entries(date(2025, 12, 1), date(2025, 12, 31))[0].text == "Mum"
    assert all(e.text != "Day of Reconciliation" for e in db.calendar_entries(date(2025, 12, 1), date(2025, 12, 31)))
    assert [e.date for e in db.calendar_entries(date(2027, 2, 1), date(2027, 2, 28))] == [date(2027, 2, 28)]
    assert [e.date for e in db.calendar_entries(date(2028, 2, 1), date(2028, 2, 29))] == [date(2028, 2, 29)]

    # Coming up uses the next occurrence, including across New Year.
    assert [(e.text, e.date) for e in db.upcoming_entries(date(2026, 12, 7))] == [("Mum", date(2026, 12, 9))]
    assert db.upcoming_entries(date(2026, 12, 10)) == []
    db.update_calendar_entry(mum.id, day=date(1960, 1, 2))
    assert [e.date for e in db.upcoming_entries(date(2026, 12, 31))] == [date(2027, 1, 2)]

    # Backups keep repeat and category; stored rows stay as entered.
    other = Database(tmp_path / "z.db")
    other.import_data(db.export_data())
    stored = {e.text: (e.repeat, e.category, e.day) for e in other.calendar_entries()}
    assert stored["Mum"] == ("yearly", "birthday", "1960-01-02")
    assert stored["Once only"] == (None, "", "2026-12-25")


# ------------------------------------------------- South African holidays
def test_sa_public_holidays():
    from datetime import date
    from sidebar_app.holidays_za import easter_sunday, holidays_between, public_holidays
    assert [easter_sunday(y) for y in (2024, 2025, 2026, 2027, 2038)] == [
        date(2024, 3, 31), date(2025, 4, 20), date(2026, 4, 5), date(2027, 3, 28), date(2038, 4, 25)]
    h26 = dict(public_holidays(2026))
    assert len(h26) == 13                                   # 12 + the Monday after 9 Aug
    assert h26[date(2026, 4, 3)] == "Good Friday" and h26[date(2026, 4, 6)] == "Family Day"
    assert h26[date(2026, 8, 10)] == "National Women's Day (Monday holiday)"   # 9 Aug 2026 is a Sunday
    # 2022: Christmas on a Sunday -> the Monday is already Day of Goodwill; the
    # 27th that year was a once-off declaration, so it is not computed.
    h22 = dict(public_holidays(2022))
    assert h22[date(2022, 12, 26)] == "Day of Goodwill" and date(2022, 12, 27) not in h22
    # 2023: New Year's Day on a Sunday -> Monday 2 Jan.
    assert dict(public_holidays(2023))[date(2023, 1, 2)] == "New Year's Day (Monday holiday)"
    assert [n for _, n in holidays_between(date(2026, 12, 1), date(2027, 1, 5))] == [
        "Day of Reconciliation", "Christmas Day", "Day of Goodwill", "New Year's Day"]
