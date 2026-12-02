"""Etape 5 : le workflow. Faux modele, vrai service de maintenance (sans le transport MCP)."""
import pytest
from langgraph.types import Command

from mcp_server import service
from mcp_server.service import issue_approval_token, issue_user_token
from maintidoc.workflow import build_graph, pending_draft
from tests.test_answer import make_pipe

GOOD = {"status": "answered", "used_sources": [1],
        "answer": "Le voyant orange TEMP signale que la température du palier dépasse 75 °C."}
QUESTION = "Que signifie le voyant orange TEMP sur le PC-200 ?"


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "RUNTIME", tmp_path)
    calls = []

    def call_tool(tool, **arguments):                     # meme forme de reponse que le vrai client MCP
        calls.append(tool)
        try:
            return {"ok": True, "result": getattr(service, tool)(**arguments)}
        except service.Refused as error:
            return {"ok": False, "error": str(error)}
    graph = build_graph(make_pipe(GOOD, []), call_tool)
    graph.calls = calls
    return graph


def start(app, thread, user="alice", **extra):
    state = {"question": QUESTION, "user_id": user, "user_token": issue_user_token(user), "equipment_id": "P-101",
             "want_ticket": True, **extra}
    config = {"configurable": {"thread_id": thread}}
    return app.invoke(state, config), config


def test_workflow_stops_and_waits_for_the_human_before_creating_anything(app):
    out, _ = start(app, "t1")
    draft = pending_draft(out)
    assert draft and draft["equipment_id"] == "P-101" and "manuel_pc200" in draft["description"]
    assert len(out["history"]) == 3 and "create_ticket" not in app.calls and service._tickets() == []


def test_approved_draft_creates_exactly_one_ticket_within_the_mcp_budget(app):
    out, config = start(app, "t2")
    draft = pending_draft(out)
    token = issue_approval_token("alice", **draft)
    out = app.invoke(Command(resume={"approved": True, "draft": draft, "approval_token": token}), config)
    assert out["ticket"]["ticket_id"] == "TCK-0001" and out["mcp_calls"] == 3
    assert app.calls == ["get_equipment_history", "get_open_tickets", "create_ticket"]


def test_refusal_or_modified_content_creates_nothing(app):
    out, config = start(app, "t3")
    out = app.invoke(Command(resume={"approved": False}), config)
    assert "ticket" not in out and service._tickets() == []

    out, config = start(app, "t4")
    draft = pending_draft(out)
    token = issue_approval_token("alice", **draft)
    changed = {**draft, "description": draft["description"] + " Remplacer toute la pompe."}
    out = app.invoke(Command(resume={"approved": True, "draft": changed, "approval_token": token}), config)
    assert "ticket" not in out and any("création refusée" in e for e in out["events"]) and service._tickets() == []


def test_no_ticket_flow_when_the_answer_is_not_sourced_or_access_is_refused(app):
    out, _ = start(app, "t5", user="bruno")              # bruno n'a pas acces aux pompes
    assert out["answer"]["status"] == "refused" and pending_draft(out) is None and app.calls == []