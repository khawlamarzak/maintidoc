"""Etape 5b - Le workflow agentique (LangGraph) : repondre, consulter l'historique, preparer un ticket,
ATTENDRE l'humain, puis creer le ticket.

Lancer :   python -m maintidoc.workflow
"""
from __future__ import annotations

from typing import Callable, Optional, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .answer import Pipeline, answer_question

MAX_MCP_CALLS = 3      # budgets du prototype (enonce, section 9)
MAX_MODEL_CALLS = 6


class State(TypedDict, total=False):
    # --- entrees
    question: str
    user_id: str
    user_token: str              # emis par le backend apres authentification
    photo: Optional[str]
    equipment_id: Optional[str]  # exemple : "P-101"
    want_ticket: bool
    # --- produit par les noeuds
    answer: dict
    sources: list
    trace: dict
    history: list
    open_tickets: list
    draft: dict
    ticket: dict
    mcp_calls: int
    events: list                 # journal : une ligne par etape


def build_graph(pipe: Pipeline, call_tool: Callable):
    """pipe = la recherche et le modele. call_tool = le client MCP. Les deux sont remplacables dans les tests."""

    def log(state: State, text: str) -> list:
        return state.get("events", []) + [text]

    def mcp(state: State, tool: str, **arguments):
        """Tout appel MCP passe ici : c'est le code qui applique le budget, pas le modele."""
        if state.get("mcp_calls", 0) >= MAX_MCP_CALLS:
            return {"ok": False, "error": "Budget d'appels MCP dépassé."}
        return call_tool(tool, **arguments)

    # ------------------------------------------------------------ noeuds
    def answer_node(state: State) -> dict:
        result = answer_question(state["question"], state["user_id"], pipe, state.get("photo"))
        answer = result["answer"].model_dump()
        return {"answer": answer, "sources": result["sources"], "trace": result["trace"], "mcp_calls": 0,
                "events": log(state, f"réponse : {answer['status']}")}

    def history_node(state: State) -> dict:
        args = {"equipment_id": state["equipment_id"], "user_token": state["user_token"]}
        history = mcp(state, "get_equipment_history", **args)
        if not history["ok"]:
            return {"history": [], "mcp_calls": state["mcp_calls"] + 1,
                    "events": log(state, f"historique refusé : {history['error']}")}
        tickets = mcp({**state, "mcp_calls": state["mcp_calls"] + 1}, "get_open_tickets", **args)
        return {"history": history["result"], "open_tickets": tickets.get("result", []),
                "mcp_calls": state["mcp_calls"] + 2,
                "events": log(state, f"historique : {len(history['result'])} intervention(s)")}

    def draft_node(state: State) -> dict:
        """Le brouillon est assemble par le code, a partir de la reponse sourcee et de l'historique."""
        cites = ", ".join(f"{c['document_id']} {c['version']} p.{c['page']}" for c in state["answer"]["citations"])
        recent = "\n".join(f"- {h['date']} : {h['description']}" for h in state.get("history", [])[-3:])
        draft = {"equipment_id": state["equipment_id"],
                 "title": f"{state['equipment_id']} : {state['question'][:60]}",
                 "description": f"Constat : {state['answer']['answer']}\nSources : {cites}\n"
                                f"Interventions récentes :\n{recent or '- aucune'}"}
        return {"draft": draft, "events": log(state, "brouillon de ticket préparé")}

    def approval_node(state: State) -> dict:
        # interrupt() ARRETE le graphe ici. Il ne reprend que si un humain repond.
        decision = interrupt({"type": "approval_required", "draft": state["draft"]})
        if not decision.get("approved"):
            return {"events": log(state, "ticket refusé par l'utilisateur")}
        draft = decision.get("draft", state["draft"])            # le contenu que l'humain a vu
        created = mcp(state, "create_ticket", **draft, approval_token=decision.get("approval_token", ""),
                      user_token=state["user_token"])
        if not created["ok"]:
            return {"mcp_calls": state["mcp_calls"] + 1, "events": log(state, f"création refusée : {created['error']}")}
        return {"ticket": created["result"], "mcp_calls": state["mcp_calls"] + 1,
                "events": log(state, f"ticket créé : {created['result']['ticket_id']}")}

    # ------------------------------------------------------------ transitions
    def after_answer(state: State) -> str:
        if state["answer"]["status"] != "answered" or not state.get("equipment_id"):
            return END                                           # clarification ou refus : on s'arrete
        return "history"

    def after_history(state: State) -> str:
        return "draft" if state.get("want_ticket") and state.get("history") is not None and state["answer"]["citations"] else END

    graph = StateGraph(State)
    graph.add_node("answer", answer_node)
    graph.add_node("history", history_node)
    graph.add_node("draft", draft_node)
    graph.add_node("approval", approval_node)
    graph.add_edge(START, "answer")
    graph.add_conditional_edges("answer", after_answer, {"history": "history", END: END})
    graph.add_conditional_edges("history", after_history, {"draft": "draft", END: END})
    graph.add_edge("draft", "approval")
    graph.add_edge("approval", END)
    return graph.compile(checkpointer=MemorySaver())             # la memoire garde l'etat pendant l'attente


def pending_draft(output: dict) -> Optional[dict]:
    """Si le graphe attend une approbation, retourne le brouillon a montrer a l'humain."""
    waiting = output.get("__interrupt__")
    return waiting[0].value["draft"] if waiting else None


def main():
    from mcp_server.service import issue_approval_token, issue_user_token

    from .mcp_client import call_tool

    app = build_graph(Pipeline.load(), call_tool)
    config = {"configurable": {"thread_id": "demo-1"}}
    out = app.invoke({"question": "Que signifie ce voyant orange ?", "user_id": "alice",
                      "user_token": issue_user_token("alice"), "photo": "data/demo/photos/pc200_voyant_orange.jpg",
                      "equipment_id": "P-101", "want_ticket": True}, config)
    print("\n".join(out["events"]))
    draft = pending_draft(out)
    if draft:
        print("\n--- BROUILLON A APPROUVER ---\n" + draft["title"] + "\n" + draft["description"])
        if input("\nApprouver ? (o/n) ").strip().lower() == "o":
            token = issue_approval_token("alice", **draft)       # emis seulement parce que l'humain a dit oui
            out = app.invoke(Command(resume={"approved": True, "draft": draft, "approval_token": token}), config)
        else:
            out = app.invoke(Command(resume={"approved": False}), config)
        print("\n".join(out["events"]))
        print(out.get("ticket"))


if __name__ == "__main__":
    main()