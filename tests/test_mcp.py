"""Etape 5 : le serveur de maintenance. On teste les controles : identite, acces, approbation, doublons."""
import pytest

from mcp_server import service
from mcp_server.service import Refused, create_ticket, get_equipment_history, issue_approval_token, issue_user_token

TITLE, DESC = "Palier P-101 : surchauffe répétée", "Voyant TEMP allumé 3 fois en 6 semaines."


@pytest.fixture(autouse=True)
def runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "RUNTIME", tmp_path)   # tickets et secret dans un dossier temporaire


def test_history_requires_a_valid_identity_and_access():
    assert len(get_equipment_history("P-101", issue_user_token("alice"))) == 3
    with pytest.raises(Refused):                         # bruno est technicien compresseurs
        get_equipment_history("P-101", issue_user_token("bruno"))
    with pytest.raises(Refused):                         # jeton fabrique sans la cle secrete
        get_equipment_history("P-101", "alice.0000")
    with pytest.raises(Refused):
        get_equipment_history("P-101", issue_user_token("mallory"))


def test_ticket_is_created_only_with_approval_of_the_exact_content():
    user = issue_user_token("alice")
    approval = issue_approval_token("alice", "P-101", TITLE, DESC)
    with pytest.raises(Refused):                         # aucune approbation
        create_ticket("P-101", TITLE, DESC, "", user)
    with pytest.raises(Refused):                         # contenu modifie apres approbation
        create_ticket("P-101", TITLE, DESC + " URGENT", approval, user)
    with pytest.raises(Refused):                         # approbation d'alice utilisee par carla
        create_ticket("P-101", TITLE, DESC, approval, issue_user_token("carla"))
    assert service._tickets() == []
    ticket = create_ticket("P-101", TITLE, DESC, approval, user)
    assert ticket["ticket_id"] == "TCK-0001" and ticket["duplicate"] is False


def test_replaying_the_same_request_does_not_create_a_duplicate():
    user, approval = issue_user_token("alice"), issue_approval_token("alice", "P-101", TITLE, DESC)
    first = create_ticket("P-101", TITLE, DESC, approval, user)
    second = create_ticket("P-101", TITLE, DESC, approval, user)
    assert second["ticket_id"] == first["ticket_id"] and second["duplicate"] is True
    assert len(service._tickets()) == 1


def test_expired_approval_is_refused(monkeypatch):
    approval = issue_approval_token("alice", "P-101", TITLE, DESC)
    monkeypatch.setattr(service.time, "time", lambda: 10**10)
    with pytest.raises(Refused):
        create_ticket("P-101", TITLE, DESC, approval, issue_user_token("alice"))