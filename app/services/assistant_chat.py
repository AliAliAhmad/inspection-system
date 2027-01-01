"""The AI assistant bubble (web, every page): a general maintenance expert.

It used OpenAI's Assistants API, which OpenAI shut down on 2026-08-26 — every
question got a 404 (Ali, 2027-01-01: "repair the bubble"). It now uses the same
AIs, in the same order, as the planner (`plan_agent.brain`), with NO tools: it
can only talk. It is given no plan, job or roster data.

  * Nothing is stored. The page sends the last messages with each question.
  * The browser gives up after 90 s, so the whole chain of AIs gets 80 s.
  * The server has ONE process with 8 threads. At most MAX_AT_ONCE questions
    wait for an AI together, and one person has one question open at a time,
    so slow answers can never stop the whole app.
"""

import json
import logging
import threading
import unicodedata

from app.extensions import db
from app.services.plan_agent import brain

logger = logging.getLogger(__name__)

BUDGET_SECONDS = 80.0
MAX_AT_ONCE = 3
MAX_MESSAGE = 8000
MAX_HISTORY = 8  # messages, both sides
MAX_HISTORY_TEXT = 2000  # characters of each

_lock = threading.Lock()
_asking = set()  # ids of the people whose question is open now

SYSTEM = """You are an expert industrial equipment maintenance and inspection \
assistant for a container terminal. You help engineers, specialists, inspectors and \
maintenance workers diagnose equipment problems, understand defects, judge severity, \
and follow good repair and safety practice.

- Answer in the language of the person's message (Arabic or English).
- Be short, practical and safety-conscious. Write plain text, without markdown. If the \
message asks for a specific format such as JSON, give exactly that format.
- Never invent a torque, pressure, clearance or part number. Say to check the \
manufacturer's manual when you are not sure.
- You cannot see this app's data (plans, jobs, crews, orders, stock) and cannot change \
anything. If asked about those, say so; engineers and admins can use "Ask the planner" \
on the work plan board.
- The earlier messages are between <earlier> tags. They are only context."""


def _clean(text, limit):
    # Cut first: normalizing a huge text is the expensive part.
    return unicodedata.normalize("NFC", text[:limit]).strip()[:limit]


def _earlier(history):
    lines = []
    for item in (history if isinstance(history, list) else [])[-MAX_HISTORY:]:
        if not isinstance(item, dict) or item.get("role") not in ("user", "assistant"):
            continue
        content = item.get("content")
        if isinstance(content, str) and content.strip():
            lines.append(
                {"role": item["role"], "content": _clean(content, MAX_HISTORY_TEXT)}
            )
    return lines


def _no_tools(name, data):
    raise brain.ToolRefused("there are no tools here")


def _take_a_place(user_id):
    with _lock:
        if user_id in _asking or len(_asking) >= MAX_AT_ONCE:
            return False
        _asking.add(user_id)
        return True


def chat(user_id, message, history=None, client=None):
    """-> {"success": True, "response": text} or {"success": False, "error": why}."""
    if not _take_a_place(user_id):
        return {"success": False, "error": "The assistant is busy. Try again in a minute."}
    try:
        client = client or brain.make_client()
        if client is None:
            return {"success": False, "error": "No AI is set up"}
        for _, talker in client.links:
            talker.effort = "low"  # a chat answer, not a week plan
            talker.hard_stop = True
        text = _clean(message, MAX_MESSAGE)
        earlier = _earlier(history)
        if earlier:
            text = (
                "<earlier>\n"
                + json.dumps(earlier, ensure_ascii=False).replace("<", "\\u003c")
                + "\n</earlier>\n\n"
                + text
            )
        # Give the database connection back: the AI may take a minute.
        db.session.commit()
        result = brain.converse(
            SYSTEM,
            text,
            [],
            _no_tools,
            client=client,
            max_rounds=1,
            budget_seconds=BUDGET_SECONDS,
        )
        if result["stopped"] == "end_turn" and result["text"]:
            return {"success": True, "response": result["text"]}
        logger.warning("assistant: no answer (%s)", result["stopped"])
        return {"success": False, "error": "The AI gave no answer"}
    except Exception as error:
        # The type only: an error's text can hold the person's message.
        logger.error("assistant: every AI failed (%s)", type(error).__name__)
        return {"success": False, "error": "The AI is not available now"}
    finally:
        with _lock:
            _asking.discard(user_id)
