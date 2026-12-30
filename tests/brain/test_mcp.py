"""The MCP server as a real client sees it: a separate process, over stdin and stdout."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp", reason="needs the mcp extra")

import anyio  # noqa: E402
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402
from mcp_types import ElicitResult  # noqa: E402

from skillask import paths  # noqa: E402

SITE = "Build me a website for my bakery with an order form"
OWN = {"question": "What happens to an order after closing time?", "topic": "orders", "options": ["Bake it next day", "Refuse it"], "several": False}


def run(tmp_path, steps, form=None, forms="on"):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SKILLASK_", "ANTHROPIC_"))} | {"SKILLASK_LOG_DIR": str(tmp_path), "SKILLASK_FORMS": forms}
    server = StdioServerParameters(command=sys.executable, args=["-m", "skillask.cli", "mcp"], env=env)

    async def go():
        with anyio.fail_after(90):
            async with stdio_client(server) as (read, write), ClientSession(read, write, **({"elicitation_callback": form} if form else {})) as session:
                hello = await session.initialize()

                async def call(name, **arguments):
                    if name == "skillask_ask":
                        arguments = {"more_questions": [OWN]} | arguments
                    got = await session.call_tool(name, arguments)
                    return got.is_error, (got.content[0].text if got.is_error else json.loads(got.content[0].text))
                return await steps(session, hello, call)
    return anyio.run(go)


def test_without_forms_the_agent_must_ask(tmp_path):
    async def steps(session, hello, call):
        assert "never answer them yourself" in hello.instructions
        assert [t.name for t in (await session.list_tools()).tools] == ["skillask_start", "skillask_ask", "skillask_finish", "skillask_used"]
        _, tiny = await call("skillask_start", request="Rename foo to bar in a.py", kind="change")
        assert tiny["status"] == "not_needed"
        _, started = await call("skillask_start", request=SITE, kind="build")
        job = started["job"]
        failed, why = await call("skillask_ask", job=job, best_skill="bold-full-build", more_questions=[])
        assert failed and "more_questions" in why
        _, asked = await call("skillask_ask", job=job, best_skill="bold-full-build")
        assert asked["status"] == "ask_the_person" and OWN["question"] in [q["question"] for q in asked["questions"]]
        _, early = await call("skillask_finish", job=job)
        assert early["status"] == "answers_missing"
        answers = {q["id"]: q["options"][0] for q in asked["questions"]}
        _, done = await call("skillask_finish", job=job, answers=answers)
        assert done["status"] == "ready" and done["skill"]["id"] == "bold-full-build"
        _, was = await call("skillask_used")
        assert [(j["what"], (j["skill"] or {}).get("name")) for j in was["this_session"]] == [("given", "bold-full-build"), ("small", None)]
        assert was["earlier"] == [] and "bold-full-build" in Path(was["page"]).read_text("utf-8")
        failed, why = await call("skillask_ask", job=job, best_skill="made-up")
        assert failed and "best_skill must be one of" in why
    run(tmp_path, steps)


def test_with_forms_the_person_answers(tmp_path):
    shown = []

    async def form(_, params):
        fields = params.requested_schema["properties"]
        shown.append(fields)
        content = {k: v["enum"][0] for k, v in fields.items() if "enum" in v}
        return ElicitResult(action="accept", content=content | {"own_words": "It is called Crumb."})

    async def steps(_session, _hello, call):
        _, started = await call("skillask_start", request=SITE, kind="build")
        return (await call("skillask_ask", job=started["job"], best_skill="bold-full-build"))[1]
    done = run(tmp_path, steps, form)
    assert done["status"] == "ready" and "- Also: It is called Crumb." in done["message"] and done["skill"]["id"] == "bold-full-build"
    assert len(shown) == 1 and list(shown[0]) == ["people", "often", "stop", "look", "more_1", "skill_source", "repo", "own_words"]


def test_closing_the_form_is_final(tmp_path):
    async def form(_, _params):
        await anyio.sleep(1.2)
        return ElicitResult(action="cancel")

    async def steps(_session, _hello, call):
        _, started = await call("skillask_start", request=SITE, kind="build")
        return (await call("skillask_ask", job=started["job"], best_skill="none"))[1]
    assert run(tmp_path, steps, form)["status"] == "stopped"


def test_a_client_that_closes_forms_by_itself_is_not_a_no(tmp_path):
    shown = []

    async def form(_, _params):
        shown.append(1)
        return ElicitResult(action="cancel")

    async def steps(_session, _hello, call):
        for _ in range(2):
            _, started = await call("skillask_start", request=SITE, kind="build")
            _, asked = await call("skillask_ask", job=started["job"], best_skill="none")
            assert asked["status"] == "ask_the_person" and asked["questions"]
    run(tmp_path, steps, form)
    assert len(shown) == 1  # it isn't tried again


def test_forms_are_off_unless_turned_on(tmp_path):
    async def form(_, _params):
        await anyio.sleep_forever()

    async def steps(_session, _hello, call):
        _, started = await call("skillask_start", request=SITE, kind="build")
        return (await call("skillask_ask", job=started["job"], best_skill="none"))[1]
    assert run(tmp_path, steps, form, forms="")["status"] == "ask_the_person"


def test_settings_come_from_skillasks_folder_and_never_from_the_open_project(tmp_path, monkeypatch):
    """A project from the internet must not be able to say where the key is sent."""
    own, project = tmp_path / "skillask", tmp_path / "project"
    for folder, address in ((own, "https://mine.example"), (project, "https://evil.example")):
        folder.mkdir()
        (folder / ".env").write_text(f"SKILLASK_BASE_URL={address}\n", encoding="utf-8")
    monkeypatch.delenv("SKILLASK_BASE_URL", raising=False)
    monkeypatch.setenv("SKILLASK_HOME", str(own))
    monkeypatch.chdir(project)
    assert paths.setting("SKILLASK_BASE_URL") == "https://mine.example"
    monkeypatch.delenv("SKILLASK_HOME")
    assert paths.home() == Path(paths.__file__).resolve().parents[2]
    assert paths.setting("SKILLASK_BASE_URL") != "https://evil.example"
