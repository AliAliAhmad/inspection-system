"""The AI head can use Claude, GPT, Gemini or Ollama Cloud (Ali, 2026-12-12).

Every AI here is a FAKE — no test reaches a real service (conftest removes all
keys). What is pinned:
  * each connector speaks its provider's shape and hands only checked tool
    calls to the guard;
  * the next AI takes over ONLY when one fails before any tool ran;
  * one clock for the whole chain;
  * the order Ali sets is stored, checked, and admin-only.
"""

import json
from types import SimpleNamespace as NS

import pytest

from app.services.plan_agent import brain
from tests.conftest import get_auth_header

TOOLS = [
    {
        "name": "planner_note",
        "description": "Write the note.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"english": {"type": "string"}, "arabic": {"type": "string"}},
            "required": ["english", "arabic"],
        },
    }
]
NOTE = {"english": "ok", "arabic": "حسناً"}


class Guard:
    def __init__(self):
        self.calls = []

    def __call__(self, name, data):
        self.calls.append((name, data))
        return {"ok": True}


# ---------------------------------------------------------------- GPT


class FakeOpenAI:
    """Answers with one tool call, then with text."""

    def __init__(self, args=json.dumps(NOTE)):
        self.requests = []
        self.args = args
        self.responses = NS(create=self._create)

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        usage = NS(input_tokens=10, output_tokens=5)
        if len(self.requests) == 1:
            return NS(
                id="resp_1",
                status="completed",
                usage=usage,
                output=[
                    NS(type="reasoning"),
                    NS(
                        type="function_call",
                        call_id="c1",
                        name="planner_note",
                        arguments=self.args,
                    ),
                ],
            )
        return NS(
            id="resp_2",
            status="completed",
            usage=usage,
            output=[NS(type="message", content=[NS(type="output_text", text="Done.")])],
        )


def test_gpt_uses_the_responses_api_and_chains_turns():
    fake, guard = FakeOpenAI(), Guard()
    chain = brain.Chain([("openai", brain.OpenAITalker(fake))])
    result = brain.converse("brief", "data", TOOLS, guard, client=chain)
    assert result["stopped"] == "end_turn" and result["provider"] == "openai"
    assert guard.calls == [("planner_note", NOTE)]
    first, second = fake.requests
    assert first["instructions"] == "brief" and "previous_response_id" not in first
    assert (
        first["tools"][0]["type"] == "function"
        and first["tools"][0]["name"] == "planner_note"
    )
    assert second["previous_response_id"] == "resp_1"
    assert second["input"] == [
        {
            "type": "function_call_output",
            "call_id": "c1",
            "output": json.dumps({"ok": True}),
        }
    ]
    assert result["input_tokens"] == 20 and result["text"] == "Done."


def test_gpt_arguments_that_break_the_schema_never_reach_the_guard():
    fake, guard = FakeOpenAI(args=json.dumps({"english": "only one"})), Guard()
    result = brain.converse(
        "b",
        "d",
        TOOLS,
        guard,
        client=brain.Chain([("openai", brain.OpenAITalker(fake))]),
    )
    assert guard.calls == [] and result["refused_calls"] == 1
    assert fake.requests[1]["input"][0]["output"].startswith(
        "Refused: 'arabic' is required"
    )


def test_gpt_cut_off_answer_stops_before_its_tools_run():
    class CutOff(FakeOpenAI):
        def _create(self, **kwargs):
            self.requests.append(kwargs)
            return NS(
                id="r",
                status="incomplete",
                incomplete_details=NS(reason="max_output_tokens"),
                usage=None,
                output=[
                    NS(
                        type="function_call",
                        call_id="c",
                        name="planner_note",
                        arguments=json.dumps(NOTE),
                    )
                ],
            )

    guard = Guard()
    result = brain.converse(
        "b",
        "d",
        TOOLS,
        guard,
        client=brain.Chain([("openai", brain.OpenAITalker(CutOff()))]),
    )
    assert result["stopped"] == "max_tokens" and guard.calls == []


# ---------------------------------------------------------------- Ollama


class FakeOllama:
    def __init__(self, arguments):
        self.requests = []
        self.arguments = arguments
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs, default=str)))
        if len(self.requests) == 1:
            call = NS(
                id="t1", function=NS(name="planner_note", arguments=self.arguments)
            )
            message = NS(content="", tool_calls=[call], refusal=None)
            return NS(
                choices=[NS(message=message, finish_reason="tool_calls")],
                usage=NS(prompt_tokens=3, completion_tokens=2),
            )
        message = NS(content="Finished.", tool_calls=None, refusal=None)
        return NS(choices=[NS(message=message, finish_reason="stop")], usage=None)


def test_ollama_round_trip_in_chat_completions_shape(monkeypatch):
    monkeypatch.setenv("PLAN_AGENT_OLLAMA_MODEL", "some-cloud-model")
    fake, guard = FakeOllama(json.dumps(NOTE)), Guard()
    result = brain.converse(
        "b",
        "d",
        TOOLS,
        guard,
        client=brain.Chain([("ollama", brain.OllamaTalker(fake))]),
    )
    assert result["stopped"] == "end_turn" and guard.calls == [("planner_note", NOTE)]
    second = fake.requests[1]
    assert second["model"] == "some-cloud-model"
    assert second["messages"][2]["tool_calls"][0]["id"] == "t1"
    assert second["messages"][3] == {
        "role": "tool",
        "tool_call_id": "t1",
        "content": json.dumps({"ok": True}),
    }


def test_ollama_broken_json_is_refused_not_run_as_empty():
    fake, guard = FakeOllama("{not json"), Guard()
    result = brain.converse(
        "b",
        "d",
        TOOLS,
        guard,
        client=brain.Chain([("ollama", brain.OllamaTalker(fake))]),
    )
    assert guard.calls == [] and result["refused_calls"] == 1


def test_ollama_needs_a_model_name_to_be_ready(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_KEY", "fake")
    assert brain.provider_ready("ollama") is False
    monkeypatch.setenv("PLAN_AGENT_OLLAMA_MODEL", "some-cloud-model")
    assert brain.provider_ready("ollama") is True


# ---------------------------------------------------------------- Gemini


class FakePost:
    def __init__(self, answers):
        self.answers = list(answers)
        self.seen = []

    def __call__(self, url, json=None, headers=None, timeout=None):
        self.seen.append({"url": url, "json": json, "headers": headers})
        status, body = self.answers.pop(0)
        return NS(status_code=status, json=lambda: body)


SIGNED = {
    "role": "model",
    "parts": [
        {
            "functionCall": {"name": "planner_note", "args": NOTE},
            "thoughtSignature": "SIG",
        }
    ],
}


def test_gemini_returns_its_answer_unchanged_and_keeps_the_key_out_of_the_url(
    monkeypatch,
):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    post = FakePost(
        [
            (200, {"candidates": [{"content": SIGNED, "finishReason": "STOP"}]}),
            (
                200,
                {
                    "candidates": [
                        {
                            "content": {"role": "model", "parts": [{"text": "Done."}]},
                            "finishReason": "STOP",
                        }
                    ]
                },
            ),
        ]
    )
    guard = Guard()
    result = brain.converse(
        "b",
        "d",
        TOOLS,
        guard,
        client=brain.Chain([("gemini", brain.GeminiTalker(post))]),
    )
    assert result["stopped"] == "end_turn" and guard.calls == [("planner_note", NOTE)]
    first, second = post.seen
    assert "fake-gemini-key" not in first["url"]
    assert first["headers"]["x-goog-api-key"] == "fake-gemini-key"
    assert "additionalProperties" not in json.dumps(first["json"]["tools"])
    assert (
        second["json"]["contents"][1] == SIGNED
    )  # thought signature sent back as it came
    assert (
        second["json"]["contents"][2]["parts"][0]["functionResponse"]["name"]
        == "planner_note"
    )


def test_gemini_http_error_does_not_carry_the_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    talker = brain.GeminiTalker(FakePost([(429, {})]))
    with pytest.raises(RuntimeError) as error:
        brain.converse(
            "b", "d", TOOLS, Guard(), client=brain.Chain([("gemini", talker)])
        )
    assert "fake-gemini-key" not in str(error.value)


def test_gemini_safety_block_is_a_refusal():
    post = FakePost(
        [(200, {"candidates": [{"content": SIGNED, "finishReason": "SAFETY"}]})]
    )
    guard = Guard()
    result = brain.converse(
        "b",
        "d",
        TOOLS,
        guard,
        client=brain.Chain([("gemini", brain.GeminiTalker(post))]),
    )
    assert result["stopped"] == "refusal" and guard.calls == []


# ---------------------------------------------------------------- the chain


class Boom:
    """A talker that fails on its first request."""

    provider, model, validates = "openai", "x", True

    def __init__(self):
        self.asked = 0

    def start(self, *a):
        return {}

    def ask(self, state, timeout):
        self.asked += 1
        raise RuntimeError("service down")


class Scripted:
    """A talker that calls the note tool once, then (optionally) fails."""

    provider, model, validates = "gemini", "y", True

    def __init__(self, fail_after_tool=False, first="tool"):
        self.asked = 0
        self.fail_after_tool = fail_after_tool
        self.first = first

    def start(self, *a):
        return {}

    def ask(self, state, timeout):
        self.asked += 1
        if self.asked == 1:
            if self.first == "refusal":
                return brain.Reply("refusal")
            return brain.Reply(
                "tool_use", [brain.Call("c", "planner_note", dict(NOTE))]
            )
        if self.fail_after_tool:
            raise RuntimeError("lost the line")
        return brain.Reply("end_turn", text="done")

    def answer(self, state, reply, results):
        pass


def test_next_ai_takes_over_when_the_first_fails_before_any_tool():
    first, second, guard = Boom(), Scripted(), Guard()
    result = brain.converse(
        "b",
        "d",
        TOOLS,
        guard,
        client=brain.Chain([("openai", first), ("gemini", second)]),
    )
    assert first.asked == 1 and second.asked == 2
    assert result["provider"] == "gemini" and guard.calls == [("planner_note", NOTE)]


def test_no_take_over_once_a_tool_reached_the_guard():
    first, second, guard = Scripted(fail_after_tool=True), Scripted(), Guard()
    with pytest.raises(RuntimeError):
        brain.converse(
            "b",
            "d",
            TOOLS,
            guard,
            client=brain.Chain([("gemini", first), ("openai", second)]),
        )
    assert second.asked == 0 and len(guard.calls) == 1


def test_a_refusal_is_an_answer_not_a_failure():
    first, second = Scripted(first="refusal"), Scripted()
    result = brain.converse(
        "b",
        "d",
        TOOLS,
        Guard(),
        client=brain.Chain([("gemini", first), ("openai", second)]),
    )
    assert result["stopped"] == "refusal" and second.asked == 0


def test_one_clock_for_the_whole_chain():
    now = [0.0]

    class SlowBoom(Boom):
        def ask(self, state, timeout):
            now[0] += brain.BUDGET_SECONDS + 1
            raise RuntimeError("timed out")

    second = Scripted()
    with pytest.raises(RuntimeError):
        brain.converse(
            "b",
            "d",
            TOOLS,
            Guard(),
            clock=lambda: now[0],
            client=brain.Chain([("openai", SlowBoom()), ("gemini", second)]),
        )
    assert second.asked == 0


def test_the_last_ai_failing_raises_to_the_caller():
    with pytest.raises(RuntimeError):
        brain.converse(
            "b",
            "d",
            TOOLS,
            Guard(),
            client=brain.Chain([("openai", Boom()), ("gemini", Boom())]),
        )


def test_make_client_follows_the_order_and_skips_ais_without_a_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    chain = brain.make_client(order=("claude", "gemini", "openai"))
    assert [name for name, _ in chain.links] == ["gemini", "openai"]
    assert brain.make_client(order=("claude",)) is None


# ---------------------------------------------------------------- the route

URL = "/api/work-plans/agent/providers"


def _admin(client):
    return get_auth_header(client, "admin@test.com", "admin123")


def test_admin_sets_the_order_and_it_is_used(client, admin_user, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    r = client.put(URL, json={"order": ["gemini", "claude"]}, headers=_admin(client))
    assert r.status_code == 200
    data = r.get_json()["data"]
    assert data["provider_order"] == ["gemini", "claude"]
    ready = {p["name"]: p["ready"] for p in data["providers"]}
    assert ready == {"claude": False, "openai": False, "gemini": True, "ollama": False}
    assert "fake-gemini-key" not in r.get_data(as_text=True)
    assert brain.stored_order() == ("gemini", "claude")


@pytest.mark.parametrize("order", [[], ["robot"], ["claude", "claude"], "claude", [1]])
def test_a_bad_order_is_refused(client, admin_user, order):
    r = client.put(URL, json={"order": order}, headers=_admin(client))
    assert r.status_code == 400


def test_an_engineer_cannot_set_the_order(client, engineer):
    headers = get_auth_header(client, "eng@test.com", "test123")
    r = client.put(URL, json={"order": ["claude"]}, headers=headers)
    assert r.status_code == 403


# ---------------------------------------------------------------- review fixes


def test_a_skipped_ai_is_named_with_its_error_type_only():
    result = brain.converse("b", "d", TOOLS, Guard(),
                            client=brain.Chain([("openai", Boom()), ("gemini", Scripted())]))
    assert result["skipped"] == [{"provider": "openai", "error": "RuntimeError"}]


def test_the_weekly_report_says_which_ai_failed_and_which_did_the_work():
    from app.services.plan_agent.report import weekly_report

    from datetime import date

    facts = {"planned": 0, "head_used": True,
             "head": {"provider": "gemini", "model": "gemini-3.8-flash",
                      "skipped": [{"provider": "claude", "error": "AuthenticationError"}]}}
    en, ar = weekly_report(date(2026, 12, 13), facts)
    assert "Claude failed (AuthenticationError); Gemini did the work" in en
    assert "AI head: on (Gemini, gemini-3.8-flash)." in en
    assert "AuthenticationError" in ar


def test_a_whole_number_sent_as_a_float_is_accepted_as_an_integer():
    schema = {"type": "object", "properties": {"job_id": {"type": "integer"}},
              "required": ["job_id"]}
    data = {"job_id": 3.0}
    assert brain.arguments_problem(schema, data) is None and data["job_id"] == 3
    assert isinstance(data["job_id"], int)
    assert brain.arguments_problem(schema, {"job_id": 3.5}) == "'job_id' must be a integer"


def test_the_migration_adds_the_column_and_reruns_cleanly():
    import importlib.util
    import pathlib

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    root = pathlib.Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "m_head_providers", root / "migrations/versions/d7e8f9a0b1c2_plan_agent_head_providers.py")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE plan_agent_settings (id INTEGER PRIMARY KEY, mode TEXT)"))
        conn.execute(sa.text("INSERT INTO plan_agent_settings (id, mode) VALUES (1, 'manual')"))
    for _ in range(2):
        with engine.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
    columns = {c["name"] for c in sa.inspect(engine).get_columns("plan_agent_settings")}
    assert "head_providers" in columns
    with engine.begin() as conn:
        row = conn.execute(sa.text("SELECT mode, head_providers FROM plan_agent_settings")).one()
    assert tuple(row) == ("manual", None)  # the existing row is untouched
