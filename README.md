# Sidebar

A sticky-notes sidebar for the Windows desktop. It hides as a thin notch on the edge of the screen and slides out the moment you need it. Open, the panel is attached to the screen edge: rounded on the inside, curving out into the edge at the top and bottom, and it bulges out of the strip and pours up and down as it opens. The dark theme is graphite with a warm grey accent. The footer shows the PC's time with seconds (Windows' own clock hides them); phone sync status is at the bottom of Settings. Notes are separate cards, not one long list, and everything is saved locally as you type, so nothing is lost when the PC is switched off.

The design and feature set follow [Notiq](https://notiq-app.com/), without its AI, voice and cloud-calendar features. There is no account, no cloud and no network access.

## Features

**Opening and closing**
- Rest the cursor on the strip for 0.3 s (adjustable up to 3 s) and the panel slides out. You can also click the strip, press **Ctrl+Shift+S** from any app, or click the tray icon.
- The panel slides away when the cursor leaves. It stays open while you are typing in a card, while a reminder is waiting, or while it is **pinned** (pin icon in the header).
- Press and hold the strip for about half a second (it turns yellow), then drag it up or down to move it. A quick press-and-drag does nothing, so it can't be moved by accident. Drag the panel header to the other side of the screen, or to another monitor, and it snaps there.
- The strip covers only part of the edge, so it never catches the cursor in screen corners or on window close buttons.

**Quick tiles** (top of the panel)
- **Focus sound**: plays a YouTube video's sound inside the app, and keeps playing while the sidebar is hidden. The default is a 10-hour airplane cabin recording ([link](https://www.youtube.com/watch?v=co7KgV2edvI)). Click to play or stop. Right-click to change the video, open it in your browser, or always use the browser instead.
- **App launcher**: starts a program and shows whether it is running. The default is `caffeine64.exe`, which it looks for on PATH, in Downloads, Desktop, Documents and Program Files (including one sub-folder deep). Click again to close the program. If it isn't found, the first click asks where it is. Right-click to choose a different program or rename the tile.
- Both tiles can also be set up in Settings, or hidden there.

**Card types** (**+ New**)

| Type | What it holds |
| --- | --- |
| Note | Free text that grows with its content |
| Checklist | Items with wrapping text. **Enter** adds an item, **Backspace** on an empty item removes it, **Alt+↑/↓** reorders |
| Code | Monospace text with syntax highlighting (Python, JavaScript, SQL, JSON) and a copy button |
| Links | Labelled URLs that open in your browser |
| Image | Paste a screenshot with **Ctrl+V** or drag in an image file |
| File | Drag in a PDF, Word, Excel or other document you open often; the card opens the original |
| Secret | A 4-digit PIN protects the text, which is encrypted with Windows protected storage. The PIN is never stored. Five wrong PINs force a 30-second wait, and secret cards re-lock whenever the sidebar hides |

Dropping `.py`, `.js`, `.sql`, `.json` or `.txt` files creates a Code card.

**Organising**
- Categories (Work, Research, Personal, plus your own) appear as tabs, with **All** first. Drop a card on a tab to move it there.
- Drag a card's grip to reorder it. Collapse a card to a one-line summary.
- Card menu (**⋯**) options: colour, priority, due date, reminder, category, card type, link to window, copy text, mark done, delete.
- **Due dates** show Today, Tomorrow or Overdue badges.
- **Reminders** slide the sidebar out with **Got it!**, **Snooze** (5 min, 15 min, 1 hour, tomorrow 09:00) and **Focus**. An unanswered reminder keeps the sidebar open, comes back about a minute after you hide it, and survives restarts. At start-up the sidebar never opens by itself: reminders that came due while it was closed show a Windows notification and turn the notch warm grey until you open it.
- **Today** view: notes that are overdue, or due or reminding you today or tomorrow.
- **Archive** view: marking a card done (**✓** on hover) archives it, and **Restore** brings it back.
- **Ctrl+F** searches titles, notes, checklist items, code, links and file names. Secret notes are searched by title only.
- **Focus session**: a timer from the settings menu or a reminder (25 min by default).

**Calendar**
- A month view at the bottom of the sidebar. **‹ ›** or the mouse wheel change month; the month name jumps back to today; the arrow folds it down to one line.
- Double-click a day (or **+ Add**) to put a note on it, or leave the text empty to just colour the day. Right-click a note to edit or delete it.
- Tick **To** in the note to make it span several days (leave, trips); the days are highlighted as one band. New notes start in the colour you used last.
- **Repeat every year** makes a note come back on the same date each year (29 Feb falls on 28 Feb in other years). Set **Type** to **Birthday** or **Public holiday** and it repeats automatically and takes that type's colour. A birthday entered with the year of birth shows the age it turns, e.g. *Mum (67)*. Any entry with a type (birthday, public holiday or one of your own) shows its date number in the type entry's colour, like the Windows calendar; a public holiday wins when a day has several.
- **South African public holidays** are built in for every year, including Good Friday and Family Day (worked out from Easter) and the Monday holiday when a holiday falls on a Sunday. Once-off declared holidays (e.g. election days) aren't predictable, so add those yourself. A holiday you add on the same day replaces the built-in one. Turn them off under Settings → Calendar.
- **All events as a list:** the list button in the calendar header opens every event of a year (birthdays, public holidays, everything else), filterable by type. Change a row's **Type** or **Colour** in place, or select several rows and right-click to change them together. Double-click to edit. Built-in holidays can be recoloured (every year, their Monday holiday too), hidden and shown again, or edited: editing one turns it into your own entry (repeating yearly for fixed-date holidays; for Good Friday, Family Day and Monday holidays only that year, since they move). Clicking or right-clicking a holiday in the day list does the same.
- **Your own types:** **Types…** (in the events list, or next to Type when adding a note) lists the types. Add one, rename it in place, give it a colour and choose whether its entries repeat every year. Birthday and Public holiday can be recoloured (the Public holiday colour also colours the built-in holidays) but not renamed or deleted. Deleting a type keeps its entries, without a type.
- Notes with a due date show on their day as a dot in the card's colour. Drag a card onto a day to set its due date (its time is kept).
- **Coming up**: tick *Show at the top of my notes* on a calendar note to list it at the top of your notes a chosen number of days before it starts (3 by default, changeable in Settings). A multi-day note stays there until its last day.
- The calendar is the sidebar's own. It stays on this PC and is never synced to the phone, Outlook, Teams or Google. It is included in backups.

**Notes that follow your window** (Windows)
- Link a card to an app (for example `excel.exe`), or to windows whose title contains a word. While that window is in front, the card appears at the top under *For this window*.
- **Link notes** next to the *In front:* line lets you click the notes to link to the current app. The card menu has finer options.
- Only the title and program name of the front window are read. Nothing is stored or sent. Both features can be turned off in Settings.

**Data and backups**
- Notes are stored in `%APPDATA%\Sidebar\sidebar.db` (SQLite), with images in `assets\`. Every edit is committed within half a second.
- A rolling daily snapshot is kept in `backups\` (the last 14).
- **Export backup** writes one JSON file containing all notes, including archived ones and images. Secret notes are included only if you choose to include them.
- **Restore backup** adds missing notes and never overwrites or deletes existing ones, so it is safe to run more than once. A snapshot is taken first.
- **Export as Markdown** gives a readable copy of all non-secret notes.

**Settings** (gear icon): side, monitor, panel width, dark or light theme, open by hover and/or click, open delay, strip length, focus length, keep on top, Ctrl+Shift+S, notes that follow your window, calendar, and **Start with Windows**. Start with Windows is also what keeps reminders working, since the app must be running to alert you.

**Phone sync** (optional): edit your notes, checklists, code and links cards from your phone through your own Supabase project. It works while the PC is off. Set it up with [docs/phone-sync.md](docs/phone-sync.md), then turn it on under gear → **Phone sync…**.

## Keyboard

| Keys | Action |
| --- | --- |
| Ctrl+Shift+S | Open or close the sidebar (any app) |
| Ctrl+F | Search |
| Ctrl+N | New note |
| Ctrl+V | Paste an image, files or text as a new card (when not typing in a card) |
| Esc | Leave link mode, clear search, or hide the sidebar |

## Run from source

Requires Python 3.10+ on Windows 10 or 11.

```powershell
py -m pip install -r requirements.txt
py run_sidebar.py
```

Use `py` (the launcher installed with Python from python.org) rather than `python`: on some PCs `python` points at a copy bundled with another app, such as Inkscape, that has no pip.

`--data-dir <folder>` or the `SIDEBAR_DATA_DIR` environment variable stores notes somewhere else, for example a synced folder.

## Install with Git and update later

Use Git once to set up the folder. After that, a single command fetches each new version.

1. Install Git from https://git-scm.com/download/win (the default options are fine).
2. Open PowerShell in the folder where you want the app, for example your Desktop:
   ```powershell
   cd $HOME\Desktop
   git clone -b claude/new-session-wmu4rs https://github.com/kurtmarais/sidebar.git
   cd sidebar
   py -m pip install -r requirements.txt
   pyw run_sidebar.py
   ```
3. To update later, quit the sidebar (tray icon → Quit), then:
   ```powershell
   cd $HOME\Desktop\sidebar
   git pull
   py -m pip install -r requirements.txt
   pyw run_sidebar.py
   ```

Your notes live in `%APPDATA%\Sidebar`, not in this folder, so updating or deleting the folder never touches them.

**Automatic updates.** In a git install, closing the sidebar (tray icon → Quit, or shutting down Windows) starts a background `git pull`, and the next launch runs the new version. Dependencies are reinstalled only when `requirements.txt` changes. **Update and restart** in the tray or gear menu does the same and then reopens the sidebar. Updates that would overwrite your own local edits are skipped. Each run is logged in `%APPDATA%\Sidebar\update.log` (gear menu → View update log). This can be turned off in Settings. The standalone `.exe` does not self-update.

## Build a standalone .exe

```powershell
.\build.ps1
```

This creates a virtual environment, installs PySide6 and PyInstaller, and produces `dist\Sidebar.exe`. Copy the exe anywhere and run it, then turn on **Start with Windows** in Settings.

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

The GUI tests run headless (`QT_QPA_PLATFORM=offscreen` is set automatically).

## Project layout

```
sidebar_app/
  app.py           entry point, tray icon, single-instance handling
  window.py        edge strip, slide animation, panel, views, reminders, window following
  cardlist.py      card list with sections and drag-and-drop, category tabs
  cards.py         card frame and the card types (add new types to CARD_KINDS)
  storage.py       SQLite schema and data access
  backup.py        snapshots, JSON backup and restore, Markdown export
  secrets_store.py PIN-protected encryption for secret notes
  quickbar.py      focus-sound and app-launcher tiles
  updater.py       git pull on close / "Update and restart"
  sync.py          Supabase sync engine (newest edit wins, per card)
  sync_qt.py       background sync and the Phone sync dialog
supabase/migrations/ database tables and access rules for Supabase
web/               the phone app (static files: deploy the folder as-is)
  calendar_panel.py  month calendar, day notes, Coming up
  holidays_za.py   South African public holidays (incl. Easter-based)
  winplatform.py   Windows APIs: startup entry, hotkey, front window, DPAPI
  dialogs.py       settings and date pickers
  theme.py         colours, stylesheet, drawn icons
```
