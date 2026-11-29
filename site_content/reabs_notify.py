"""Cloud scheduler for REABS (Random Extra Additional Bullshit) reminders.

records/workbench/workbench.json is the only place the scheduler looks for reminders.
Each run (hourly, see .github/workflows/reabs-dispatch.yml) does two things:

1. Records phone replies. The Done and Mute buttons on a notification post
   "DONE RB-04 1.0h" or "OFF RB-04"; those are written back to workbench.json so a
   finished reminder stops recurring.
2. Queues every occurrence due within the next few hours on ntfy with its exact delivery
   time, so a late or skipped GitHub run neither shifts nor loses a reminder. Each queued
   message carries a slot key in its click URL; an occurrence that is already queued or
   delivered is never sent again.

Email copies need an ntfy.sh access token in the NTFY_TOKEN environment variable, because
ntfy.sh refuses email from anonymous senders. ntfy cannot delay an email either, so the
copy goes out on the first run after the reminder is due. Without a token, reminders
arrive as phone pushes only and the run says so.

Standard library only, so the workflow needs no dependency install.
``python -B -m site_content.reabs_notify --dry-run`` prints the plan and sends nothing.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
from typing import Any, Callable
from urllib import parse as urllib_parse, request as urllib_request

WORKBENCH_JSON = "records/workbench/workbench.json"
NTFY = "https://ntfy.sh"
PUSH_TOPIC = "liam_reabs_sms_67wxyE7L_v1"
EMAIL_TOPIC = "liam_reabs_email_67wxyE7L_v1"
REPLY_TOPIC = "liam_reabs_reply_67wxyE7L_v1"
PAGE_URL = "https://liammspandasprojects.org/Reminders/index.html"
DEFAULT_EMAIL = "l2mcgrat@uwaterloo.ca"
USER_AGENT = "LiamPortfolioReabs/2.0"
HORIZON = timedelta(hours=3)  # queue occurrences this far ahead
GRACE = timedelta(hours=3)  # still send an occurrence missed by up to this long
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MAX_HOURS = 24.0

_HOURS_TAIL = r"\s*(?:h|hr|hrs|hours?)?"
_DONE = re.compile(rf"(?:DONE|COMPLETE|COMPLETED)\s+RB-0*(\d+)(?:\s+(\d+(?:\.\d+)?){_HOURS_TAIL})?", re.I)
_OFF = re.compile(r"(?:OFF|MUTE|STOP)\s+RB-0*(\d+)", re.I)
_ON = re.compile(r"(?:ON|RESUME)\s+RB-0*(\d+)", re.I)
_HOURS = re.compile(rf"HOURS?\s+RB-0*(\d+)\s+(\d+(?:\.\d+)?){_HOURS_TAIL}", re.I)


def _first_sunday(year: int, month: int) -> int:
    return 1 + (6 - date(year, month, 1).weekday()) % 7


def toronto_offset(utc: datetime) -> timedelta:
    """Toronto's UTC offset: daylight time from the second Sunday of March to the first Sunday of November."""
    starts = datetime(utc.year, 3, _first_sunday(utc.year, 3) + 7, 7, tzinfo=timezone.utc)  # 02:00 EST
    ends = datetime(utc.year, 11, _first_sunday(utc.year, 11), 6, tzinfo=timezone.utc)  # 02:00 EDT
    return timedelta(hours=-4 if starts <= utc < ends else -5)


def toronto_now(utc_now: datetime | None = None) -> datetime:
    utc_now = utc_now or datetime.now(timezone.utc)
    try:
        from zoneinfo import ZoneInfo

        return utc_now.astimezone(ZoneInfo("America/Toronto"))
    except Exception:  # No time-zone database on this machine; the rule above matches it.
        return utc_now.astimezone(timezone(toronto_offset(utc_now)))


def is_armed(item: dict[str, Any]) -> bool:
    return item.get("status") == "active" and bool(item.get("remindersEnabled", 1))


def occurrences(item: dict[str, Any], now: datetime, horizon: timedelta = HORIZON, grace: timedelta = GRACE) -> list[datetime]:
    """Scheduled times of an armed reminder that fall between now - grace and now + horizon."""
    if not is_armed(item):
        return []
    days = {part.strip() for part in str(item.get("daysOfWeek") or "").split(",") if part.strip()}
    clock = re.fullmatch(r"(\d{1,2}):(\d{2})", str(item.get("timeOfDay") or "").strip())
    if not days or not clock or int(clock[1]) > 23 or int(clock[2]) > 59:
        return []
    starts_on = str(item.get("startOn") or "")
    found = []
    for shift in (-1, 0, 1):
        day = now.date() + timedelta(days=shift)
        if DAYS[day.weekday()] not in days or (starts_on and day.isoformat() < starts_on):
            continue
        when = datetime(day.year, day.month, day.day, int(clock[1]), int(clock[2]), tzinfo=now.tzinfo)
        if now - grace <= when <= now + horizon:
            found.append(when)
    return found


def slot_key(item: dict[str, Any], when: datetime) -> str:
    return f"{item['id']}@{when:%Y%m%dT%H%M}"


def slots_seen(envelopes: list[dict[str, Any]]) -> set[str]:
    """Slot keys of messages ntfy already holds, delivered or still scheduled."""
    seen: set[str] = set()
    for envelope in envelopes:
        query = urllib_parse.urlsplit(str(envelope.get("click") or "")).query
        seen.update(urllib_parse.parse_qs(query).get("slot", []))
    return seen


def _has_phone(item: dict[str, Any]) -> bool:
    phone = str(item.get("phoneNumber") or "").strip()
    return bool(phone) and phone.upper() != "N/A" and item.get("phoneSource") != "na"


def _delay(when: datetime, now: datetime) -> dict[str, str]:
    # ntfy delivers at the given Unix time; anything due within 30 s goes out at once.
    return {"delay": str(int(when.timestamp()))} if when - now > timedelta(seconds=30) else {}


def push_message(item: dict[str, Any], when: datetime, now: datetime) -> dict[str, Any]:
    urgency = item.get("urgency", "Medium")
    rid = item["id"]
    lines = [f"[REABS {urgency.upper()}] {rid}: {item['title']}", f"Schedule: {item['scheduleText']}"]
    if _has_phone(item):
        lines.append(f"Phone: {item['phoneNumber']}")
    lines += [f"Why: {item['reasoning']}", f'Reply "DONE {rid} 1h" or tap a button below:']
    reply_url = f"{NTFY}/{PUSH_TOPIC}"
    return {
        "topic": PUSH_TOPIC,
        "title": f"REABS {rid}: {item['title']}"[:120],
        "message": "\n".join(lines),
        "priority": {"High": 5, "Medium": 3}.get(urgency, 2),
        "tags": ["rotating_light", "bell"] if urgency == "High" else ["bell"],
        "click": f"{PAGE_URL}?slot={urllib_parse.quote(slot_key(item, when))}",
        "actions": [
            {"action": "http", "label": "Done (0.5h)", "url": reply_url, "method": "POST", "body": f"DONE {rid} 0.5h"},
            {"action": "http", "label": "Done (1.0h)", "url": reply_url, "method": "POST", "body": f"DONE {rid} 1.0h"},
            {"action": "http", "label": "Mute", "url": reply_url, "method": "POST", "body": f"OFF {rid}"},
        ],
        **_delay(when, now),
    }


def email_messages(item: dict[str, Any], when: datetime, now: datetime) -> list[dict[str, Any]]:
    urgency = item.get("urgency", "Medium")
    rid = item["id"]
    flag = {"High": "🚨 [HIGH URGENCY · REABS]", "Medium": "⚡ [MEDIUM URGENCY · REABS]"}.get(urgency, "📌 [LOW URGENCY · REABS]")
    lines = [
        f"REABS REMINDER ({rid}) — Random Extra Additional Bullshit",
        "================================================================",
        f"Task:      {item['title']}",
        f"Urgency:   {urgency}",
        f"Schedule:  {item['scheduleText']}",
    ]
    if _has_phone(item):
        lines.append(f"Phone:     {item['phoneNumber']}")
    lines += [
        f"Reasoning: {item['reasoning']}",
        "",
        "--- ONE-TAP COMPLETION & HOURS LOGGER ---",
        f"• Mark Completed (0.5 hrs): {PAGE_URL}?reabs_action=complete&id={rid}&hours=0.5",
        f"• Mark Completed (1.0 hr):  {PAGE_URL}?reabs_action=complete&id={rid}&hours=1.0",
        f"• Mark Completed (2.0 hrs): {PAGE_URL}?reabs_action=complete&id={rid}&hours=2.0",
        f"• Turn Off / Mute Reminder: {PAGE_URL}?reabs_action=mute&id={rid}",
    ]
    recipients = [item.get("defaultEmail") or DEFAULT_EMAIL]
    for extra in str(item.get("extraEmails") or "").split(","):
        if extra.strip() and extra.strip() not in recipients:
            recipients.append(extra.strip())
    return [
        {
            "topic": EMAIL_TOPIC,
            "title": f"{flag} {rid}: {item['title']} ({item['scheduleText']})",
            "message": "\n".join(lines),
            "priority": {"High": 5, "Medium": 3}.get(urgency, 2),
            "email": address,
            "click": f"{PAGE_URL}?slot={urllib_parse.quote(slot_key(item, when))}",
        }
        for address in recipients
    ]


def apply_replies(reminders: list[dict[str, Any]], envelopes: list[dict[str, Any]]) -> list[str]:
    """Apply DONE / OFF / ON / HOURS replies in time order; returns one line per change made.

    A reply no newer than the reminder's updatedAt is skipped, which makes re-reading the
    same ntfy history harmless and keeps an old reply from undoing a later manual edit.
    """
    by_id = {str(item.get("id", "")).upper(): item for item in reminders}
    changes: list[str] = []
    for envelope in sorted(envelopes, key=lambda e: e.get("time") or 0):
        if envelope.get("event") != "message" or not envelope.get("time"):
            continue
        text = str(envelope.get("message") or "").strip()
        stamp = datetime.fromtimestamp(int(envelope["time"]), timezone.utc)
        stamp_iso = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
        for kind, pattern in (("done", _DONE), ("off", _OFF), ("on", _ON), ("hours", _HOURS)):
            match = pattern.fullmatch(text)
            if match:
                break
        else:
            continue
        item = by_id.get(f"RB-{int(match[1]):02d}")
        if item is None or stamp_iso <= str(item.get("updatedAt") or ""):
            continue
        if kind == "done":
            hours = float(match[2]) if match[2] else 1.0
            item.update(status="completed", remindersEnabled=0, hoursSpent=min(hours, MAX_HOURS),
                        completedOn=toronto_now(stamp).date().isoformat())
            changes.append(f"{item['id']} completed ({item['hoursSpent']:g} h)")
        elif kind == "off":
            item["remindersEnabled"] = 0
            if item.get("status") == "active":
                item["status"] = "muted"
            changes.append(f"{item['id']} muted")
        elif kind == "on":
            item.update(status="active", remindersEnabled=1, completedOn=None)
            changes.append(f"{item['id']} switched back on")
        else:
            item["hoursSpent"] = min(float(match[2]), MAX_HOURS)
            changes.append(f"{item['id']} hours set to {item['hoursSpent']:g}")
        item["updatedAt"] = stamp_iso
    return changes


def fetch_topic(topic: str, scheduled: bool = False) -> list[dict[str, Any]]:
    """Messages ntfy holds for a topic from the last 12 hours, optionally with those still scheduled."""
    url = f"{NTFY}/{topic}/json?poll=1&since=12h" + ("&sched=1" if scheduled else "")
    request = urllib_request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib_request.urlopen(request, timeout=15) as response:
        return [json.loads(line) for line in response.read().decode("utf-8").splitlines() if line.strip()]


def build_request(message: dict[str, Any], token: str = "") -> urllib_request.Request:
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return urllib_request.Request(NTFY, data=json.dumps(message).encode("utf-8"), headers=headers, method="POST")


def publish(message: dict[str, Any]) -> None:
    with urllib_request.urlopen(build_request(message, os.environ.get("NTFY_TOKEN", "").strip()), timeout=15):
        pass


def run(root: Path, *, now: datetime | None = None, dry_run: bool = False, force: bool = False,
        email: bool | None = None,
        fetch: Callable[..., list[dict[str, Any]]] = fetch_topic,
        send: Callable[[dict[str, Any]], None] = publish,
        log: Callable[[str], None] = print) -> dict[str, list[str]]:
    """Record replies, then queue what is due. Returns what was recorded, queued, skipped and left alone."""
    path = root / WORKBENCH_JSON
    data = json.loads(path.read_text(encoding="utf-8"))
    reminders = data.get("reabsReminders", [])
    now = now or toronto_now()
    email_on = bool(os.environ.get("NTFY_TOKEN", "").strip()) if email is None else email
    report: dict[str, list[str]] = {"replies": [], "queued": [], "already": [], "failed": [], "skipped": []}

    try:
        report["replies"] = apply_replies(reminders, fetch(PUSH_TOPIC) + fetch(REPLY_TOPIC))
    except (OSError, ValueError) as error:
        log(f"Could not read phone replies ({error}); they are retried on the next run.")
    if report["replies"] and not dry_run:
        # Same layout the build writes, so the commit shows only the fields that changed.
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    seen: dict[str, set[str] | None] = {}
    for topic in (PUSH_TOPIC, EMAIL_TOPIC):
        try:
            seen[topic] = slots_seen(fetch(topic, scheduled=True))
        except (OSError, ValueError) as error:
            seen[topic] = None
            log(f"Could not read what is already queued on {topic} ({error}).")

    for item in reminders:
        due = ([now] if is_armed(item) else []) if force else occurrences(item, now)
        for when in due:
            slot = slot_key(item, when)
            outgoing = ([push_message(item, when, now)] if item.get("smsEnabled", 1) else []) + email_messages(item, when, now)
            for message in outgoing:
                is_email = "email" in message
                label = f"{slot} -> " + (f"email {message['email']}" if is_email else "phone push")
                if is_email and not email_on:
                    report["skipped"].append(label)
                    continue
                if is_email and when > now:
                    continue  # ntfy cannot delay an email: it goes out on the first run after the reminder is due
                known = seen[message["topic"]]
                if not force and known is not None and slot in known:
                    report["already"].append(label)
                    continue
                if not force and known is None and when > now:
                    # Unknown whether it is queued and there is still time: let a later run decide.
                    report["failed"].append(f"{label}: queue state unknown, retrying next run")
                    continue
                if dry_run:
                    report["queued"].append(label)
                    continue
                try:
                    send(message)
                    report["queued"].append(label)
                except (OSError, ValueError) as error:
                    report["failed"].append(f"{label}: {error}")

    stamp = f"{DAYS[now.weekday()]} {now:%Y-%m-%d %H:%M %Z}"
    log(f"REABS run at {stamp}{' (dry run, nothing sent)' if dry_run else ''}: "
        f"{len(report['queued'])} queued, {len(report['already'])} already queued, "
        f"{len(report['failed'])} failed, {len(report['replies'])} replies recorded.")
    if report["skipped"]:
        count = len(report["skipped"])
        log(f"  {count} email cop{'y' if count == 1 else 'ies'} not sent: ntfy.sh needs an access token. "
            "Add one as the NTFY_TOKEN repository secret to switch email on.")
    for heading in ("replies", "queued", "already", "failed"):
        for line in report[heading]:
            log(f"  {heading}: {line}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="Print the plan; send nothing and leave workbench.json alone.")
    parser.add_argument("--force", action="store_true", help="Send every armed reminder now, whatever its schedule.")
    args = parser.parse_args()
    run(Path(__file__).resolve().parents[1], dry_run=args.dry_run, force=args.force)


if __name__ == "__main__":
    main()
