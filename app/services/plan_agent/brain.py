"""The AI head's connection to an AI model (Ali, 2026-12-11; several AIs 2026-12-12).

Plan: tasks/ai-planner.md.

One function, `converse`: give the model a brief, the week's facts and a fixed
list of tools; it calls tools until it is done. This file knows NOTHING about
planning — what a tool may do is decided by the caller's `handle_tool`, which
is where the guard lives. The model can ask for anything; only a tool the
caller accepts changes anything.

Several AIs (Ali, 2026-12-12: "ollama cloud models, gpt, gemini, claude"; he
chose to set the order himself). `make_client()` returns the AIs whose key is
set, in the order stored in `plan_agent_settings.head_providers` (empty =
claude, openai, gemini, ollama). An AI left out of that list is never used.

Choices, and why:
  * ONE LOOP for every AI. Only the part that talks to a provider (a "talker")
    differs. So the clock, the round cap and "a refused or cut-off answer stops
    BEFORE any of its tools run" hold for all of them.
  * The NEXT AI takes over only when one FAILS (an exception) BEFORE ANY TOOL
    WAS HANDED TO THE GUARD. After that the error goes to the caller as before
    (it takes its stars back / the morning keeps its checked changes) — a half
    plan is never finished by a second AI. A refusal or a cut-off answer is an
    answer, not a failure: it stops the run, no next AI.
  * ONE CLOCK for the whole chain (`BUDGET_SECONDS`): the weekly run is called
    dead after 30 minutes (`weekly.STUCK_AFTER`) and the timer would then start
    a second run on the same week. A later AI only gets the time that is left.
  * Model names are SETTINGS (env `PLAN_AGENT_*_MODEL`): a model name typed in
    code dies one day (gemma-3-4b-it, 2026-12-08). Ollama has NO default — it is
    "not set" until `PLAN_AGENT_OLLAMA_MODEL` names a cloud model.
  * Claude: official `anthropic` SDK, effort `high`, `fallbacks="default"`,
    streamed — the request is exactly what it was before several AIs.
  * GPT: the Responses API — OpenAI's docs say the GPT-6 models need it for
    tool calling. Turns are chained with `previous_response_id`.
  * Ollama Cloud: its OpenAI-compatible Chat Completions at `<host>/v1`.
  * Gemini: its own REST API; the model's answer is sent back EXACTLY as it
    came (Gemini 3 needs its thought signatures returned). The key travels in
    a header, never in the URL (an error's text carries the URL into logs).
  * Only Claude's tools are strict. Every other AI's tool arguments are
    checked against the tool's own schema BEFORE the guard sees them; a bad
    call is refused and never runs.
  * No key, no package, any error -> the caller plans by the fixed rules.
    This module never raises for a missing key.

Keys are read from the environment by each talker. They are never logged,
stored or passed around by this code.
"""

import json
import logging
import os
import time

logger = logging.getLogger(__name__)

MODEL = os.environ.get("PLAN_AGENT_CLAUDE_MODEL") or "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 16000
MAX_ROUNDS = 6  # model -> tools -> model ... at most this many times
REQUEST_TIMEOUT = 240.0  # one request
BUDGET_SECONDS = 480.0  # the whole conversation; no new round starts after this

PROVIDERS = ("claude", "openai", "gemini", "ollama")
DEFAULT_ORDER = PROVIDERS
LABELS = {
    "claude": "Claude",
    "openai": "GPT",
    "gemini": "Gemini",
    "ollama": "Ollama Cloud",
}
_STOP_EARLY = ("refusal", "max_tokens", "malformed")


class ToolRefused(Exception):
    """The guard said no. The reason goes back to the model as an error result."""


class Call:
    """One tool call. `data` is None when the arguments were not valid JSON."""

    def __init__(self, call_id, name, data):
        self.id = call_id
        self.name = name
        self.data = data


class Reply:
    def __init__(
        self, stop, calls=(), text="", input_tokens=0, output_tokens=0, raw=None
    ):
        self.stop = (
            stop  # tool_use | end_turn | pause_turn | refusal | max_tokens | malformed
        )
        self.calls = list(calls)
        self.text = text
        self.input_tokens = input_tokens or 0
        self.output_tokens = output_tokens or 0
        self.raw = raw


# ---------------------------------------------------------------- settings


def _model_for(provider):
    if provider == "claude":
        return MODEL
    if provider == "openai":
        return os.environ.get("PLAN_AGENT_OPENAI_MODEL") or "gpt-6.2-sol"
    if provider == "gemini":
        return os.environ.get("PLAN_AGENT_GEMINI_MODEL") or "gemini-3.8-flash"
    return os.environ.get("PLAN_AGENT_OLLAMA_MODEL") or None  # no default


def provider_ready(provider):
    """True when the key (and for Ollama the model) is set. Never shows a key."""
    if provider == "claude":
        return bool(os.environ.get("ANTHROPIC_API_KEY"))
    if provider == "openai":
        return bool(os.environ.get("OPENAI_API_KEY"))
    if provider == "gemini":
        return bool(os.environ.get("GEMINI_API_KEY"))
    if provider == "ollama":
        return bool(os.environ.get("OLLAMA_API_KEY") and _model_for("ollama"))
    return False


def parse_order(text):
    """'gemini,claude' -> ('gemini', 'claude'). Unknown names and repeats dropped."""
    seen = []
    for part in (text or "").split(","):
        name = part.strip().lower()
        if name in PROVIDERS and name not in seen:
            seen.append(name)
    return tuple(seen)


def stored_order():
    """The order Ali set in the AI drawer, or the default. Never raises."""
    try:
        from app.services.plan_agent.mode import read_settings

        row = read_settings()
        if row is not None and row.head_providers:
            return parse_order(row.head_providers) or DEFAULT_ORDER
    except Exception:
        logger.warning("plan agent: could not read the AI order; using the default")
    return DEFAULT_ORDER


def providers_status():
    """For the AI drawer: each AI, whether it is ready and which model it uses."""
    return [
        {
            "name": name,
            "label": LABELS[name],
            "ready": provider_ready(name),
            "model": _model_for(name),
        }
        for name in PROVIDERS
    ]


# ---------------------------------------------------------------- talkers


class ClaudeTalker:
    provider = "claude"
    validates = False  # strict tools: the API keeps the arguments to the schema
    effort = "high"
    hard_stop = False  # True: no retry, and the answer is cut off at `timeout`

    def __init__(self, client):
        self.client = client
        self.model = MODEL

    def start(self, system, user_text, tools):
        return {
            "system": system,
            "tools": tools,
            "messages": [{"role": "user", "content": user_text}],
        }

    def ask(self, state, timeout):
        request = {
            "model": MODEL,
            "max_tokens": MAX_TOKENS,
            "system": state["system"],
            "tools": state["tools"],
            "messages": state["messages"],
            "output_config": {"effort": self.effort},
            "betas": [FALLBACK_BETA],
            "fallbacks": "default",
        }
        if not request["tools"]:
            del request["tools"]
        response = _ask(self.client, request, timeout if self.hard_stop else None)
        usage = getattr(response, "usage", None)
        calls = [
            Call(b.id, b.name, b.input if isinstance(b.input, dict) else {})
            for b in response.content
            if b.type == "tool_use"
        ]
        stop = response.stop_reason
        if stop not in ("refusal", "max_tokens", "pause_turn"):
            stop = "tool_use" if calls else "end_turn"
        text = "\n".join(b.text for b in response.content if b.type == "text").strip()
        return Reply(
            stop,
            calls,
            text,
            getattr(usage, "input_tokens", 0),
            getattr(usage, "output_tokens", 0),
            raw=response,
        )

    def keep(self, state, reply):  # pause_turn
        state["messages"].append({"role": "assistant", "content": reply.raw.content})

    def answer(self, state, reply, results):
        state["messages"].append({"role": "assistant", "content": reply.raw.content})
        answers = []
        for call, content, is_error in results:
            item = {"type": "tool_result", "tool_use_id": call.id, "content": content}
            if is_error:
                item["is_error"] = True
            answers.append(item)
        # Every result of the round goes back in ONE user message.
        state["messages"].append({"role": "user", "content": answers})


def _json_args(text):
    try:
        data = json.loads(text or "{}")
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


class OpenAITalker:
    """GPT through the Responses API."""

    provider = "openai"
    validates = True
    effort = "high"

    def __init__(self, client=None):
        self.client = client
        self.model = _model_for("openai")

    def _client(self):
        if self.client is None:
            from openai import OpenAI

            self.client = OpenAI(max_retries=0)
        return self.client

    def start(self, system, user_text, tools):
        return {
            "system": system,
            "previous": None,
            "input": [{"role": "user", "content": user_text}],
            "tools": [
                {
                    "type": "function",
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t["input_schema"],
                    "strict": False,
                }
                for t in tools
            ],
        }

    def ask(self, state, timeout):
        kwargs = {
            "model": self.model,
            "instructions": state["system"],
            "input": state["input"],
            "tools": state["tools"],
            "max_output_tokens": MAX_TOKENS,
            "reasoning": {"effort": self.effort},
            "timeout": timeout,
        }
        if not kwargs["tools"]:
            del kwargs["tools"]
        if state["previous"]:
            kwargs["previous_response_id"] = state["previous"]
        response = self._client().responses.create(**kwargs)
        usage = getattr(response, "usage", None)
        calls, texts, refused = [], [], False
        for item in response.output or []:
            kind = getattr(item, "type", None)
            if kind == "function_call":
                calls.append(Call(item.call_id, item.name, _json_args(item.arguments)))
            elif kind == "message":
                for part in getattr(item, "content", None) or []:
                    if getattr(part, "type", None) == "refusal":
                        refused = True
                    elif getattr(part, "type", None) == "output_text":
                        texts.append(part.text)
        stop = "tool_use" if calls else "end_turn"
        if getattr(response, "status", None) == "incomplete":
            reason = getattr(
                getattr(response, "incomplete_details", None), "reason", None
            )
            stop = "refusal" if reason == "content_filter" else "max_tokens"
        if refused:
            stop = "refusal"
        return Reply(
            stop,
            calls,
            "\n".join(texts).strip(),
            getattr(usage, "input_tokens", 0),
            getattr(usage, "output_tokens", 0),
            raw=response,
        )

    def answer(self, state, reply, results):
        state["previous"] = reply.raw.id
        state["input"] = [
            {"type": "function_call_output", "call_id": call.id, "output": content}
            for call, content, _ in results
        ]


class OllamaTalker:
    """Ollama Cloud through its OpenAI-compatible Chat Completions."""

    provider = "ollama"
    validates = True

    def __init__(self, client=None):
        self.client = client
        self.model = _model_for("ollama")

    def _client(self):
        if self.client is None:
            from openai import OpenAI

            host = (os.environ.get("OLLAMA_HOST") or "https://ollama.com").rstrip("/")
            if "localhost" in host or "127.0.0.1" in host:
                host = "https://ollama.com"  # the key is a cloud key
            self.client = OpenAI(
                base_url=host + "/v1",
                api_key=os.environ.get("OLLAMA_API_KEY"),
                max_retries=0,
            )
        return self.client

    def start(self, system, user_text, tools):
        return {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_text},
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t.get("description", ""),
                        "parameters": t["input_schema"],
                    },
                }
                for t in tools
            ],
        }

    def ask(self, state, timeout):
        kwargs = {"tools": state["tools"]} if state["tools"] else {}
        response = self._client().chat.completions.create(
            model=self.model,
            messages=state["messages"],
            max_tokens=MAX_TOKENS,
            timeout=timeout,
            **kwargs,
        )
        choice = response.choices[0]
        message = choice.message
        calls = [
            Call(tc.id, tc.function.name, _json_args(tc.function.arguments))
            for tc in (message.tool_calls or [])
        ]
        finish = choice.finish_reason
        if finish == "length":
            stop = "max_tokens"
        elif finish == "content_filter" or getattr(message, "refusal", None):
            stop = "refusal"
        else:
            stop = "tool_use" if calls else "end_turn"
        usage = getattr(response, "usage", None)
        return Reply(
            stop,
            calls,
            (message.content or "").strip(),
            getattr(usage, "prompt_tokens", 0),
            getattr(usage, "completion_tokens", 0),
            raw=message,
        )

    def answer(self, state, reply, results):
        message = reply.raw
        state["messages"].append(
            {
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in (message.tool_calls or [])
                ],
            }
        )
        for call, content, _ in results:
            state["messages"].append(
                {"role": "tool", "tool_call_id": call.id, "content": content}
            )


_GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
_GEMINI_BLOCKED = {
    "SAFETY",
    "PROHIBITED_CONTENT",
    "BLOCKLIST",
    "SPII",
    "RECITATION",
    "IMAGE_SAFETY",
    "LANGUAGE",
}


def _gemini_schema(schema):
    """Gemini's `parameters` take a subset of JSON schema: drop what it refuses."""
    if isinstance(schema, dict):
        return {
            k: _gemini_schema(v)
            for k, v in schema.items()
            if k not in ("additionalProperties", "strict")
        }
    if isinstance(schema, list):
        return [_gemini_schema(v) for v in schema]
    return schema


class GeminiTalker:
    provider = "gemini"
    validates = True

    def __init__(self, post=None):
        self.post = post
        self.model = _model_for("gemini")

    def start(self, system, user_text, tools):
        return {
            "system": system,
            "contents": [{"role": "user", "parts": [{"text": user_text}]}],
            "tools": [
                {
                    "functionDeclarations": [
                        {
                            "name": t["name"],
                            "description": t.get("description", ""),
                            "parameters": _gemini_schema(t["input_schema"]),
                        }
                        for t in tools
                    ]
                }
            ],
        }

    def ask(self, state, timeout):
        post = self.post
        if post is None:
            import requests

            post = requests.post
        body = {
            "systemInstruction": {"parts": [{"text": state["system"]}]},
            "contents": state["contents"],
            "tools": state["tools"],
            "generationConfig": {"maxOutputTokens": MAX_TOKENS},
        }
        if not state["tools"][0]["functionDeclarations"]:
            del body["tools"]
        response = post(
            _GEMINI_URL.format(model=self.model),
            json=body,
            timeout=timeout,
            headers={
                "x-goog-api-key": os.environ.get("GEMINI_API_KEY", ""),
                "Content-Type": "application/json",
            },
        )
        if response.status_code != 200:
            # The status only: the body can echo the request.
            raise RuntimeError(f"Gemini answered HTTP {response.status_code}")
        data = response.json()
        usage = data.get("usageMetadata") or {}
        tokens = (
            usage.get("promptTokenCount", 0),
            usage.get("candidatesTokenCount", 0),
        )
        if (data.get("promptFeedback") or {}).get("blockReason"):
            return Reply("refusal", (), "", *tokens)
        candidates = data.get("candidates") or []
        if not candidates:
            return Reply("refusal", (), "", *tokens)
        candidate = candidates[0]
        content = candidate.get("content") or {"role": "model", "parts": []}
        calls, texts = [], []
        for index, part in enumerate(content.get("parts") or []):
            if "functionCall" in part:
                fc = part["functionCall"]
                args = fc.get("args")
                calls.append(
                    Call(
                        fc.get("id") or f"call-{index}",
                        fc.get("name"),
                        args
                        if isinstance(args, dict)
                        else ({} if args is None else None),
                    )
                )
            elif "text" in part and not part.get("thought"):
                texts.append(part["text"])
        finish = candidate.get("finishReason")
        if finish == "MAX_TOKENS":
            stop = "max_tokens"
        elif finish in _GEMINI_BLOCKED:
            stop = "refusal"
        elif finish == "MALFORMED_FUNCTION_CALL":
            stop = "malformed"
        else:
            stop = "tool_use" if calls else "end_turn"
        return Reply(stop, calls, "\n".join(texts).strip(), *tokens, raw=content)

    def answer(self, state, reply, results):
        state["contents"].append(reply.raw)  # exactly as it came: thought signatures
        parts = []
        for call, content, _ in results:
            response = {"name": call.name, "response": {"content": content}}
            if not call.id.startswith("call-"):
                response["id"] = call.id
            parts.append({"functionResponse": response})
        state["contents"].append({"role": "user", "parts": parts})


class Chain:
    """The AIs to try, in order: a list of (provider, talker)."""

    def __init__(self, links):
        self.links = list(links)


def _talker(provider):
    if provider == "claude":
        client = _claude_client()
        return ClaudeTalker(client) if client is not None else None
    if provider == "openai":
        return OpenAITalker()
    if provider == "gemini":
        return GeminiTalker()
    if provider == "ollama":
        return OllamaTalker()
    return None


def _claude_client():
    try:
        import anthropic
    except ImportError:
        logger.warning("plan agent: the anthropic package is not installed")
        return None
    # One retry only: retries multiply the wait, and the clock above is short.
    return anthropic.Anthropic(timeout=REQUEST_TIMEOUT, max_retries=1)


def make_client(order=None):
    """The AIs whose key is set, in Ali's order — or None when there are none."""
    links = []
    for provider in order or stored_order():
        if not provider_ready(provider):
            continue
        talker = _talker(provider)
        if talker is not None:
            links.append((provider, talker))
    return Chain(links) if links else None


def _ask(client, request, hard_timeout=None):
    if hard_timeout is None:
        with client.beta.messages.stream(**request) as stream:
            return stream.get_final_message()
    # A stream's own timeout is per piece, so a slow trickle would never end.
    ends = time.monotonic() + hard_timeout
    client = client.with_options(timeout=hard_timeout, max_retries=0)
    with client.beta.messages.stream(**request) as stream:
        for _ in stream:
            if time.monotonic() > ends:
                raise TimeoutError("the answer took too long")
        return stream.get_final_message()


# ---------------------------------------------------------------- the loop


_TYPES = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "object": dict,
    "array": list,
}


def arguments_problem(schema, data):
    """Why `data` does not fit the tool's schema, or None when it does."""
    if not isinstance(data, dict):
        return "the arguments were not a JSON object"
    properties = schema.get("properties") or {}
    for key in schema.get("required") or []:
        if key not in data:
            return f"'{key}' is required"
    for key, value in data.items():
        if key not in properties:
            if schema.get("additionalProperties") is False:
                return f"'{key}' is not an argument of this tool"
            continue
        kind = properties[key].get("type")
        expected = _TYPES.get(kind)
        if expected is None:
            continue
        if isinstance(value, bool) and kind in ("integer", "number"):
            return f"'{key}' must be a {kind}"
        if kind == "integer" and isinstance(value, float) and value.is_integer():
            data[key] = int(value)  # some AIs send whole numbers as 3.0
            continue
        if not isinstance(value, expected):
            return f"'{key}' must be a {kind}"
    return None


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
        "provider": None,
        "model": None,
        "skipped": [],  # AIs that failed before this one: [{"provider", "error"}]
    }


def _one_conversation(
    talker,
    system,
    user_text,
    tools,
    handle_tool,
    max_rounds,
    budget_seconds,
    started,
    clock,
):
    schemas = {t["name"]: t.get("input_schema") or {} for t in tools}
    result = _blank(used=True)
    result["provider"], result["model"] = talker.provider, talker.model
    state = talker.start(system, user_text, tools)
    for _ in range(max_rounds):
        left = budget_seconds - (clock() - started)
        if left < 0:
            result["stopped"] = "out_of_time"
            return result
        reply = talker.ask(state, min(REQUEST_TIMEOUT, max(left, 1.0)))
        result["rounds"] += 1
        result["input_tokens"] += reply.input_tokens
        result["output_tokens"] += reply.output_tokens

        # A declined or cut-off answer stops here, BEFORE any of its tools run.
        if reply.stop in _STOP_EARLY:
            result["stopped"] = reply.stop
            return result
        if reply.stop == "pause_turn":
            talker.keep(state, reply)
            continue
        if not reply.calls:
            result["stopped"] = "end_turn"
            result["text"] = reply.text
            return result

        results = []
        for call in reply.calls:
            result["tool_calls"] += 1
            problem = None
            if talker.validates:
                if call.name not in schemas:
                    problem = f"there is no tool called {call.name}"
                else:
                    problem = arguments_problem(schemas[call.name], call.data)
            if problem:
                result["refused_calls"] += 1
                results.append((call, f"Refused: {problem}", True))
                continue
            try:
                payload = handle_tool(
                    call.name, call.data if isinstance(call.data, dict) else {}
                )
                results.append((call, json.dumps(payload, ensure_ascii=False), False))
            except ToolRefused as refusal:
                result["refused_calls"] += 1
                results.append((call, f"Refused: {refusal}", True))
        talker.answer(state, reply, results)

    result["stopped"] = "max_rounds"
    return result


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
    malformed | out_of_time | no_key. `client` is a Chain, or a bare Claude
    client (the tests' fake). API errors are NOT caught here once a tool has
    been handed to the guard: the caller treats any exception as "the head is
    off for this run". Before that, the next AI in the chain is tried.
    """
    client = client or make_client()
    if client is None:
        return _blank(stopped="no_key")
    chain = (
        client
        if isinstance(client, Chain)
        else Chain([("claude", ClaudeTalker(client))])
    )

    started = clock()
    touched = []

    def guarded(name, data):
        touched.append(name)  # from here on, no other AI may take over
        return handle_tool(name, data)

    last_error = None
    skipped = []
    for index, (provider, talker) in enumerate(chain.links):
        if index and clock() - started > budget_seconds:
            break
        try:
            result = _one_conversation(
                talker,
                system,
                user_text,
                tools,
                guarded,
                max_rounds,
                budget_seconds,
                started,
                clock,
            )
            # Named in the report, so a dead key or a retired model is SEEN,
            # not quietly covered by the next AI on every run.
            result["skipped"] = skipped
            return result
        except Exception as error:
            if touched or index == len(chain.links) - 1:
                raise
            last_error = error
            # The error's TYPE only: its text can hold request data.
            skipped.append({"provider": provider, "error": type(error).__name__})
            logger.warning(
                "plan agent: %s failed before any tool ran (%s); trying the next AI",
                provider,
                type(error).__name__,
            )
    if last_error is not None:
        raise last_error
    return _blank(stopped="out_of_time")
