"""Interface MaintiDoc.   Lancer :   streamlit run app.py"""
import json
import tempfile
import uuid
from pathlib import Path

import pymupdf
import streamlit as st
from langgraph.types import Command

from maintidoc.config import CORPUS, DEMO
from maintidoc.search import groups_of
from mcp_server.service import issue_approval_token, issue_user_token

st.set_page_config(page_title="MaintiDoc", layout="wide")
USERS = json.loads((DEMO / "users.json").read_text(encoding="utf-8"))
EQUIPMENT = json.loads((DEMO / "equipment.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
STATUS = {"answered": ("Réponse sourcée", st.success), "needs_clarification": ("Clarification nécessaire", st.warning),
          "refused": ("Demande refusée", st.error)}


@st.cache_resource(show_spinner="Chargement des modèles (une seule fois)...")
def load_graph():
    from maintidoc.answer import Pipeline
    from maintidoc.mcp_client import call_tool
    from maintidoc.workflow import build_graph
    return build_graph(Pipeline.load(), call_tool)


def page_image(citation: dict, user_id: str):
    """Le controle d'acces s'applique AUSSI a l'affichage : on re-verifie avant d'ouvrir la page."""
    doc = next(d for d in MANIFEST if d["doc_id"] == citation["document_id"] and d["version"] == citation["version"])
    if not set(doc["access_groups"]) & set(groups_of(user_id)):
        return None
    with pymupdf.open(CORPUS / doc["file"]) as pdf:
        return pdf[citation["page"] - 1].get_pixmap(dpi=90).tobytes("png")


# ------------------------------------------------------------------ barre laterale
with st.sidebar:
    st.title("MaintiDoc")
    st.caption("Aide documentaire. Ne remplace ni les procédures de sécurité ni un technicien habilité.")
    user_id = st.selectbox("Utilisateur (authentification simulée)", [u["user_id"] for u in USERS],
                           format_func=lambda u: next(x["display_name"] for x in USERS if x["user_id"] == u))
    equipment_id = st.selectbox("Équipement concerné", [None] + [e["equipment_id"] for e in EQUIPMENT],
                                format_func=lambda e: "— aucun —" if e is None else
                                f"{e} ({next(x['model'] for x in EQUIPMENT if x['equipment_id'] == e)})")
    want_ticket = st.checkbox("Préparer un ticket si nécessaire", value=True)

# ------------------------------------------------------------------ demande
question = st.text_input("Votre question", "Que signifie ce voyant orange ?")
left, right = st.columns(2)
demo_photos = sorted(p.name for p in (DEMO / "photos").glob("*.jpg"))
choice = left.selectbox("Photo de démonstration", ["— aucune —"] + demo_photos)
upload = right.file_uploader("ou envoyer une photo", type=["jpg", "jpeg", "png"])
photo = None
if upload:
    photo = str(Path(tempfile.mkdtemp()) / upload.name)
    Path(photo).write_bytes(upload.getvalue())
elif choice != "— aucune —":
    photo = str(DEMO / "photos" / choice)
if photo:
    st.image(photo, width=420)

if st.button("Envoyer", type="primary") and question.strip():
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    with st.spinner("Recherche et rédaction..."):
        out = load_graph().invoke({"question": question, "user_id": user_id, "user_token": issue_user_token(user_id),
                                   "photo": photo, "equipment_id": equipment_id, "want_ticket": want_ticket}, config)
    st.session_state.run = {"out": out, "config": config, "user_id": user_id}

# ------------------------------------------------------------------ resultat
run = st.session_state.get("run")
if run:
    out, answer = run["out"], run["out"]["answer"]
    label, box = STATUS[answer["status"]]
    box(f"**{label}** — {answer['answer']}")
    if answer.get("clarification_question"):
        st.info(answer["clarification_question"])
    for note in answer["uncertainties"]:
        st.caption(f"Incertitude : {note}")

    for c in answer["citations"]:
        with st.expander(f"Source : {c['document_id']} {c['version']} — page {c['page']} — {c['element_id']}"):
            image = page_image(c, run["user_id"])
            st.image(image) if image else st.error("Accès refusé à ce document.")

    if out.get("history"):
        st.subheader("Historique des interventions (via MCP)")
        rows = "\n".join(f"| {h['date']} | {h['type']} | {h['description']} |" for h in out["history"])
        st.markdown("| Date | Type | Description |\n|---|---|---|\n" + rows)

    waiting = out.get("__interrupt__")
    if waiting:
        draft = waiting[0].value["draft"]
        st.subheader("Brouillon de ticket — validation humaine requise")
        title = st.text_input("Titre", draft["title"])
        description = st.text_area("Description", draft["description"], height=220)
        approve, refuse = st.columns(2)
        if approve.button("Approuver et créer le ticket", type="primary"):
            final = {"equipment_id": draft["equipment_id"], "title": title, "description": description}
            token = issue_approval_token(run["user_id"], **final)   # emis parce que l'humain a clique, pour CE contenu
            run["out"] = load_graph().invoke(Command(resume={"approved": True, "draft": final, "approval_token": token}),
                                             run["config"])
            st.rerun()
        if refuse.button("Refuser"):
            run["out"] = load_graph().invoke(Command(resume={"approved": False}), run["config"])
            st.rerun()

    if out.get("ticket"):
        t = out["ticket"]
        st.success(f"Ticket **{t['ticket_id']}** créé pour {t['equipment_id']}"
                   + (" (déjà existant : aucun doublon créé)" if t.get("duplicate") else ""))

    with st.expander("Trace technique (versions, durées, étapes)"):
        st.text("\n".join(out.get("events", [])))
        st.json(out.get("trace", {}))
