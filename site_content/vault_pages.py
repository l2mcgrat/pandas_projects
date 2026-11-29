"""Pages whose content lives in the vault: the Time Tracker, the connections web and measured work time.

Each body is public markup around a lock: an app mount or a sealed slot. What the page is
for is readable by anyone; what is in it is not.
"""

from __future__ import annotations

from .athletics_views import _hero, _section
from .finance_views import _notes
from .vault_views import app_mount, locked_slot
from .work_time import SEALED_NAME as WORK_SEALED

__all__ = ["connections_body", "deep_work_body", "time_tracker_body"]

HOW_IT_SYNCS = (
    "Each change is encrypted and signed in the browser before it leaves the device.",
    "It is kept on the device, sent through a relay that holds it for 12 hours, and stored in the site's repository by a job that runs every hour.",
    "Another device picks a change up the next time it syncs: from the relay inside those 12 hours, and from the repository once the hourly job has stored it.",
    "The repository and the relay only ever hold ciphertext. The job that stores it can check the signature and cannot read the content.",
)


def time_tracker_body(lead: str = "") -> str:
    hero = _hero("Time / Tracker", "App · locked", "Where the hours<br><em>went.</em>",
                 "Log time from the phone or the laptop: what it was, which bucket, what was playing alongside, who it was with, and a note to pick up from.",
                 '<a class="button primary" href="#tracker-app-title">Log time</a>'
                 '<a class="button ghost" href="../Time/Time-Allocation-Ledger/index.html">Time Allocation Ledger ↗</a>'
                 '<a class="button ghost" href="../Time/Deep-Work-and-Focus/index.html">Work time, measured ↗</a>', "")
    return (f'<main id="main-content" class="collection-page sports-page athletics-page tracker-page">{lead}{hero}'
            '<p class="sports-scope">Entries and their notes are private. They are encrypted with the vault passphrase and are not shown to visitors.</p>'
            + _section("01", "Tracker", "Log an entry, or run a timer.", "tracker-app-title",
                       app_mount("time-tracker", "The Time Tracker is locked", "Unlock the vault to log time and see the week."))
            + _section("02", "How it works", "Three buckets, and one line per block of time.", "tracker-how-title", _notes([
                "Work is the day job and anything that earns. Maintenance keeps life running: driving, errands, cooking, eating, sleep. "
                "Leisure and goals is everything chosen: rap, games, study, training, reading.",
                "Alongside records what else was going on, such as music, YouTube or a voice note while driving or cooking, so time that did two jobs is counted.",
                "The timer only fills in the form. Nothing is saved until the entry is.",
                *HOW_IT_SYNCS,
            ]))
            + "</main>")


def connections_body(lead: str = "") -> str:
    hero = _hero("Stability / Social", "App · locked", "A web of<br><em>connections.</em>",
                 "Me in the centre, a hub for each group, a circle for each person. Size and line weight show how strong each tie is, and dated notes show which way it is moving.",
                 '<a class="button primary" href="#connections-app-title">Open the web</a>'
                 '<a class="button ghost" href="../Daily-Routines-and-Habits/index.html">Daily Routines &amp; Habits ↗</a>', "")
    return (f'<main id="main-content" class="collection-page sports-page athletics-page connections-page">{lead}{hero}'
            '<p class="sports-scope">Names, strengths and notes about other people are private. They are encrypted with the vault passphrase; nothing about anyone is shown to visitors.</p>'
            + _section("01", "The web", "People, groups and how strong each tie is.", "connections-app-title",
                       app_mount("connections", "The connections web is locked", "Unlock the vault to see and edit it."))
            + _section("02", "How it works", "Strength from 1 to 10, moved by notes.", "connections-how-title", _notes([
                "Add a person to a group with a starting strength. Groups start as Collingwood friends and family, University friends, Work and LinkedIn; type a new group name to add one.",
                "After a call, a visit or a long silence, add a note and choose Stronger, Same or Weaker. The strength moves one step and the note is dated.",
                "Connect two people who know each other to draw the line between them.",
                *HOW_IT_SYNCS,
            ]))
            + "</main>")


def deep_work_body(lead: str = "", sealed: bool = True) -> str:
    hero = _hero("Time / Deep work", "Locked", "The work day,<br><em>measured.</em>",
                 "Hours on projects, in meetings and on ad hoc requests, from the owner's own totals in the work time tracker.",
                 '<a class="button ghost" href="../Time-Allocation-Ledger/index.html">Time Allocation Ledger ↗</a>'
                 '<a class="button ghost" href="../../Time-Tracker/index.html">Time Tracker ↗</a>', "")
    slot = (locked_slot(WORK_SEALED, 3, "Work time is locked", "Measured work hours are encrypted on this site and open only with the owner's vault passphrase.")
            if sealed else '<p class="sports-note">No measured work time has been sealed yet.</p>')
    return (f'<main id="main-content" class="collection-page sports-page athletics-page work-page">{lead}'
            f'<div data-vault-hide-when-open>{hero}'
            '<p class="sports-scope">Only hours per bucket are kept. Project, task and meeting names are the employer\'s and are not stored anywhere in this site.</p></div>'
            f'{slot}</main>')
