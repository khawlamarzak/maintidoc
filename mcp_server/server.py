"""Etape 5a - Serveur MCP de maintenance. Expose 3 outils. Toute la logique est dans service.py.

Lancer seul (pour verifier) :   python -m mcp_server.server
"""
import json

from mcp.server.fastmcp import FastMCP

from . import service

mcp = FastMCP("maintenance")


def _run(function, *args) -> str:
    """Un refus devient une reponse d'erreur lisible, pas un plantage."""
    try:
        return json.dumps({"ok": True, "result": function(*args)}, ensure_ascii=False)
    except service.Refused as error:
        return json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False)


@mcp.tool()
def get_equipment_history(equipment_id: str, user_token: str) -> str:
    """Retourne les interventions passées sur un équipement."""
    return _run(service.get_equipment_history, equipment_id, user_token)


@mcp.tool()
def get_open_tickets(equipment_id: str, user_token: str) -> str:
    """Retourne les tickets ouverts sur un équipement."""
    return _run(service.get_open_tickets, equipment_id, user_token)


@mcp.tool()
def create_ticket(equipment_id: str, title: str, description: str, approval_token: str, user_token: str) -> str:
    """Crée un ticket. Exige une approbation humaine valide pour ce contenu exact."""
    return _run(service.create_ticket, equipment_id, title, description, approval_token, user_token)


if __name__ == "__main__":
    mcp.run()   # transport stdio : le client lance ce programme et lui parle par l'entree/sortie standard
