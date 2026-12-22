"""Deterministic commands shared by the dashboard and browser Voice page."""
import re
from datetime import date, timedelta


def local_command(message, tasks):
    text = re.sub(r"^(?:alexa|campuspilot)[, ]+", "", message, flags=re.I).rstrip(".!? ")
    match = re.fullmatch(
        r"(?:add|create) (?:a )?task (?:called|named) (.+?)"
        r"(?: with (low|medium|high) priority)?(?: due (today|tomorrow))?",
        text, re.I,
    )
    if match:
        title, priority, deadline = match.groups()
        if not re.search(r"\b(due|priority)\b", title, re.I):
            due = date.today() + timedelta(days=int((deadline or "").lower() == "tomorrow"))
            return {"action": "create_task", "title": title,
                    "priority": (priority or "medium").lower(),
                    "due_date": due.isoformat() if deadline else ""}

    if re.fullmatch(r"(?:help me )?plan a study session(?: for my next assignment)?"
                    r"|what should i focus on today(?: based on my pending tasks)?"
                    r"|(?:make|create) (?:me )?a study plan", text, re.I):
        pending = [t for t in tasks if not t.get("completed")]
        if not pending:
            return {"action": "chat", "reply": "No pending tasks. Add an assignment to plan a study session."}
        first = min(pending, key=lambda task: task.get("due_date") or "9999-12-31")
        return {"action": "chat", "reply": (
            f"Start with {first['title']}. Spend 5 minutes defining the next step, "
            "20 minutes working on it, then 5 minutes checking your progress."
        )}
    return None
