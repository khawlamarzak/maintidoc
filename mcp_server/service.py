"""Etape 5a - Le service de maintenance : historique, tickets, et les controles de securite.

Ce fichier contient toute la logique. server.py ne fait que l'exposer en MCP.
Regle : le serveur ne fait confiance a personne. Il re-verifie tout a chaque appel.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "demo"
RUNTIME = ROOT / "data" / "runtime"          # tickets et secret : jamais dans Git
APPROVAL_TTL = 600                           # une approbation est valable 10 minutes
FAMILY_GROUP = {"PC": "tech_pompes", "CV": "tech_compresseurs"}


class Refused(Exception):
    """Appel refuse par le serveur."""


def _secret() -> bytes:
    """Cle secrete partagee entre le backend et le serveur. Creee au premier lancement, hors de Git."""
    path = RUNTIME / "secret.key"
    if not path.exists():
        RUNTIME.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip().encode()


def _sign(message: str) -> str:
    return hmac.new(_secret(), message.encode(), hashlib.sha256).hexdigest()


def _load(name: str):
    return json.loads((DEMO / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- identite
def issue_user_token(user_id: str) -> str:
    """Emis par le backend APRES authentification. Le modele de langage ne voit jamais la cle secrete."""
    return f"{user_id}.{_sign('user|' + user_id)}"


def _authenticate(user_token: str) -> dict:
    user_id, _, signature = (user_token or "").partition(".")
    if not hmac.compare_digest(signature, _sign("user|" + user_id)):
        raise Refused("Jeton utilisateur invalide.")
    users = {u["user_id"]: u for u in _load("users.json")}
    if user_id not in users:
        raise Refused("Utilisateur inconnu.")
    return users[user_id]


def _authorize(user: dict, equipment_id: str) -> dict:
    """L'utilisateur a-t-il le droit de voir CET equipement ? Verifie a chaque appel."""
    equipment = {e["equipment_id"]: e for e in _load("equipment.json")}
    if equipment_id not in equipment:
        raise Refused("Équipement inconnu.")
    eq = equipment[equipment_id]
    needed = FAMILY_GROUP[eq["model"][:2]]
    if needed not in user["groups"] and "responsables" not in user["groups"]:
        raise Refused("Accès refusé à cet équipement.")
    return eq


# ---------------------------------------------------------------- lecture
def get_equipment_history(equipment_id: str, user_token: str) -> list[dict]:
    _authorize(_authenticate(user_token), equipment_id)
    return [h for h in _load("history.json") if h["equipment_id"] == equipment_id]


def _tickets() -> list[dict]:
    path = RUNTIME / "tickets.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def get_open_tickets(equipment_id: str, user_token: str) -> list[dict]:
    _authorize(_authenticate(user_token), equipment_id)
    return [t for t in _tickets() if t["equipment_id"] == equipment_id and t["status"] == "open"]


# ---------------------------------------------------------------- ecriture
def content_hash(equipment_id: str, title: str, description: str) -> str:
    """L'empreinte du contenu EXACT du ticket. Un seul caractere change -> une autre empreinte."""
    return hashlib.sha256(json.dumps([equipment_id, title, description], ensure_ascii=False).encode()).hexdigest()


def issue_approval_token(user_id: str, equipment_id: str, title: str, description: str) -> str:
    """Emis par le backend quand l'HUMAIN clique sur Approuver. Lie a l'utilisateur ET au contenu exact."""
    expires = int(time.time()) + APPROVAL_TTL
    digest = content_hash(equipment_id, title, description)
    return f"{expires}.{_sign(f'approve|{user_id}|{digest}|{expires}')}"


def create_ticket(equipment_id: str, title: str, description: str, approval_token: str, user_token: str) -> dict:
    user = _authenticate(user_token)
    _authorize(user, equipment_id)
    expires, _, signature = (approval_token or "").partition(".")
    digest = content_hash(equipment_id, title, description)
    expected = _sign(f"approve|{user['user_id']}|{digest}|{expires}")
    if not expires.isdigit() or not hmac.compare_digest(signature, expected):
        raise Refused("Approbation invalide : le contenu a changé ou l'approbation vient d'un autre utilisateur.")
    if int(expires) < time.time():
        raise Refused("Approbation expirée : une nouvelle validation est nécessaire.")

    tickets = _tickets()
    key = f"{user['user_id']}:{digest}"                    # cle d'idempotence
    for t in tickets:
        if t["idempotency_key"] == key:
            return {**t, "duplicate": True}                # meme demande rejouee : aucun doublon cree
    ticket = {"ticket_id": f"TCK-{len(tickets) + 1:04d}", "equipment_id": equipment_id, "title": title,
              "description": description, "status": "open", "created_by": user["user_id"],
              "created_at": time.strftime("%Y-%m-%d %H:%M:%S"), "idempotency_key": key}
    RUNTIME.mkdir(parents=True, exist_ok=True)
    (RUNTIME / "tickets.json").write_text(json.dumps(tickets + [ticket], ensure_ascii=False, indent=2), encoding="utf-8")
    return {**ticket, "duplicate": False}
