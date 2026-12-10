"""The AI head's connection to Claude (Ali, 2026-12-11) — plan: tasks/ai-planner.md.

One function, `converse`: give the model a brief, the week's facts and a fixed
list of tools; it calls tools until it is done. This file knows NOTHING about
planning — what a tool may do is decided by the caller's `handle_tool`, which
is where the guard lives. The model can ask for anything; only a tool the
caller accepts changes anything.

Choices, and why:
  * Official `anthropic` SDK, model `claude-opus-5-5`. Thinking is always on for
    this model; depth is set with effort (its default is `medium`, so `high` is
    asked for by name — a week's plan is worth the thought).
  * `fallbacks="default"`: if a safety classifier declines, the API retries on
    another model inside the same call instead of leaving the week unplanned.
  * STREAMED (`.stream()` + `.get_final_message()`): a high-effort answer with
    tools can take minutes, and a plain request that long hits HTTP timeouts.
  * A plain loop, not the SDK's tool runner: every round is capped and counted,
    and a refused or cut-off answer must stop the loop before any tool runs.
  * ONE CLOCK for the whole conversation (`BUDGET_SECONDS`). The weekly run is
    called dead after 30 minutes (`weekly.STUCK_AFTER`) and the timer would
    then start a second run on the same week — so the head must be finished,
    or have given up, long before that: at worst BUDGET + one request.
  * No key, no package, any error -> the caller plans by the fixed rules.
    This module never raises for a missing key.

The key is read by the SDK from ANTHROPIC_API_KEY. It is never logged, stored
or passed around by this code.
"""

import json
import logging
import os
import time

logger = logging.getLogger(__name__)

MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 16000
MAX_ROUNDS = 6  # model -> tools -> model ... at most this many times
REQUEST_TIMEOUT = 240.0  # one request
BUDGET_SECONDS = 480.0  # the whole conversation; no new round starts after this


class ToolRefused(Exception):
    """The guard said no. The reason goes back to the model as an error result."""


def make_client():
    """An Anthropic client, or None when there is no key or no SDK."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic
    except ImportError:
        logger.warning("plan agent: the anthropic package is not installed")
        return None
    # One retry only: retries multiply the wait, and the clock above is short.
    return anthropic.Anthropic(timeout=REQUEST_TIMEOUT, max_retries=1)


def _ask(client, request):
    with client.beta.messages.stream(**request) as stream:
        return stream.get_final_message()


def _blank(used=False, stopped=None):
    return {
        "used": used,
        "stopped": stopped,
        "rounds": 0,
        "text": "",
        "input_tokens": 0,
        "output_tokens": 0,
        "tool_calls": 0,
        "refused_calls": 0,
    }


def converse(
    system,
    user_text,
    tools,
    handle_tool,
    client=None,
    max_rounds=MAX_ROUNDS,
    budget_seconds=BUDGET_SECONDS,
    clock=time.monotonic,
):
    """Run one conversation with tools. Returns a dict (see `_blank`).

    `handle_tool(name, input) -> dict` runs one tool call; it raises ToolRefused
    to say no. `stopped` is one of end_turn | max_rounds | refusal | max_tokens |
    out_of_time | no_key. API errors are NOT caught here: the caller treats any
    exception as "the head is off for this run".
    """
    client = client or make_client()
    if client is None:
        return _blank(stopped="no_key")

    result = _blank(used=True)
    started = clock()
    messages = [{"role": "user", "content": user_text}]
    for _ in range(max_rounds):
        if clock() - started > budget_seconds:
            result["stopped"] = "out_of_time"
            return result
        response = _ask(
            client,
            {
                "model": MODEL,
                "max_tokens": MAX_TOKENS,
                "system": system,
                "tools": tools,
                "messages": messages,
                "output_config": {"effort": "high"},
                "betas": [FALLBACK_BETA],
                "fallbacks": "default",
            },
        )
        result["rounds"] += 1
        usage = getattr(response, "usage", None)
        result["input_tokens"] += getattr(usage, "input_tokens", 0) or 0
        result["output_tokens"] += getattr(usage, "output_tokens", 0) or 0

        # A declined or cut-off answer stops here, BEFORE any of its tools run.
        if response.stop_reason in ("refusal", "max_tokens"):
            result["stopped"] = response.stop_reason
            return result
        if response.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": response.content})
            continue

        calls = [block for block in response.content if block.type == "tool_use"]
        if not calls:
            result["stopped"] = "end_turn"
            result["text"] = "\n".join(
                block.text for block in response.content if block.type == "text"
            ).strip()
            return result

        messages.append({"role": "assistant", "content": response.content})
        answers = []
        for call in calls:
            result["tool_calls"] += 1
            try:
                payload = handle_tool(
                    call.name, call.input if isinstance(call.input, dict) else {}
                )
                answers.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": json.dumps(payload, ensure_ascii=False),
                    }
                )
            except ToolRefused as refusal:
                result["refused_calls"] += 1
                answers.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": f"Refused: {refusal}",
                        "is_error": True,
                    }
                )
        # Every result of the round goes back in ONE user message.
        messages.append({"role": "user", "content": answers})

    result["stopped"] = "max_rounds"
    return result
