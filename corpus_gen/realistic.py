"""Questions REALISTES : posees comme un vrai technicien, sans recopier les mots du manuel.

Lancer :   python -m corpus_gen.realistic
Sortie :   data/eval/questions_realistes.jsonl
"""
import json
from pathlib import Path

from .kb import MODELS

OUT = Path(__file__).resolve().parents[1] / "data" / "eval" / "questions_realistes.jsonl"

# --- Partie ecrite A LA MAIN : le technicien decrit ce qu'il voit, avec ses mots. ---------
# Cle = (modele, nom du voyant). La question ne contient JAMAIS le nom du voyant.
FAMILIER_VOYANTS = {
    ("PC-200", "MARCHE"): "Sur la PC-200 il y a une lumière verte allumée, c'est normal ?",
    ("PC-200", "TEMP"): "Le palier de la pompe PC-200 chauffe et une lumière orange s'est allumée, je fais quoi ?",
    ("PC-200", "DEFAUT"): "La PC-200 s'est arrêtée toute seule avec une lumière rouge, comment savoir pourquoi ?",
    ("PC-200", "AMORCAGE"): "Lumière bleue sur la PC-200 au démarrage, je peux ouvrir le refoulement ?",
    ("PC-200", "FUITE"): "Ça goutte au niveau de l'arbre de la PC-200 et un témoin jaune est allumé.",
    ("PC-350", "MARCHE"): "Témoin vert sur la PC-350, tout va bien ?",
    ("PC-350", "COLMATAGE"): "Lumière orange sur la PC-350, on dirait que la pompe aspire mal.",
    ("PC-350", "DEFAUT"): "La pompe PC-350 est à l'arrêt avec un témoin rouge, que regarder ?",
    ("PC-350", "DISTANCE"): "Témoin bleu sur la PC-350, est-ce que je peux intervenir dessus directement ?",
    ("PC-350", "GRAISSAGE"): "Une lumière jaune s'est allumée sur la PC-350, il faut faire quoi sur les roulements ?",
    ("CV-75", "EN CHARGE"): "Lumière verte sur le compresseur CV-75, ça veut dire qu'il produit de l'air ?",
    ("CV-75", "ENTRETIEN"): "Le CV-75 tourne normalement mais une lumière orange reste allumée, il faut l'arrêter ?",
    ("CV-75", "ARRET DEFAUT"): "Le compresseur CV-75 s'est coupé avec un témoin rouge.",
    ("CV-75", "A VIDE"): "Témoin bleu sur le CV-75 et il ne monte plus en pression, c'est une panne ?",
    ("CV-75", "CONDENSATS"): "Lumière jaune sur le CV-75, il y a de l'eau qui ne s'évacue plus.",
    ("CV-110", "EN CHARGE"): "Le CV-110 a son témoin vert allumé, tout est normal ?",
    ("CV-110", "TEMP HUILE"): "L'huile du compresseur CV-110 est trop chaude et une lumière orange est allumée.",
    ("CV-110", "ARRET DEFAUT"): "Témoin rouge et compresseur CV-110 à l'arrêt, par où commencer ?",
    ("CV-110", "SECHEUR"): "À quoi correspond la lumière bleue sur le CV-110 ?",
    ("CV-110", "FILTRE"): "Témoin jaune sur le CV-110, il faut changer quelque chose bientôt ?",
}

# Cle = (modele, code d'alarme). La question ne contient JAMAIS le code.
FAMILIER_ALARMES = {
    ("PC-200", "A01"): "Le moteur de la PC-200 tire trop de courant et la pompe a disjoncté.",
    ("PC-200", "A05"): "La PC-200 a tourné sans eau, que vérifier avant de relancer ?",
    ("PC-200", "A12"): "La pompe PC-200 s'est arrêtée parce que le roulement était brûlant.",
    ("PC-200", "A17"): "La PC-200 tremble énormément, d'où ça peut venir ?",
    ("PC-200", "A21"): "La PC-200 tourne mais il n'y a presque pas de pression en sortie.",
    ("PC-200", "A30"): "La sonde de température de la PC-200 ne renvoie plus rien.",
    ("PC-350", "A02"): "Le moteur de la PC-350 force et s'est mis en sécurité, quelque chose bloque ?",
    ("PC-350", "A06"): "Plus de liquide à l'entrée de la PC-350, elle s'est arrêtée.",
    ("PC-350", "A14"): "Les roulements de la PC-350 sont très chauds, elle s'est coupée.",
    ("PC-350", "A18"): "La PC-350 fait un bruit de cailloux et vibre.",
    ("PC-350", "A23"): "La PC-350 s'est arrêtée, le panier à l'aspiration a l'air bouché.",
    ("PC-350", "A33"): "La PC-350 ne répond plus depuis la salle de contrôle.",
    ("CV-75", "E03"): "L'air sort beaucoup trop chaud du CV-75 et il s'est arrêté.",
    ("CV-75", "E07"): "La pression du CV-75 est montée trop haut.",
    ("CV-75", "E11"): "Le CV-75 a du mal à aspirer l'air, il s'est mis en défaut.",
    ("CV-75", "E15"): "L'élément qui sépare l'huile de l'air est bouché sur le CV-75.",
    ("CV-75", "E22"): "Le CV-75 refuse de démarrer après un recâblage, il tournerait à l'envers.",
    ("CV-75", "E31"): "Le capteur de pression du CV-75 donne une valeur incohérente.",
    ("CV-110", "E04"): "L'huile du CV-110 a dépassé la limite et le compresseur s'est arrêté.",
    ("CV-110", "E08"): "Trop de pression sur le CV-110, il s'est mis en sécurité.",
    ("CV-110", "E12"): "Le CV-110 manque d'air à l'entrée.",
    ("CV-110", "E16"): "L'air comprimé du CV-110 est humide, il y a de l'eau dans le réseau.",
    ("CV-110", "E24"): "Le variateur du CV-110 est en défaut.",
    ("CV-110", "E35"): "Il manque de l'huile dans le CV-110.",
}


def build() -> list[dict]:
    questions = []

    def add(style, kind, model, question, doc_id, version, page):
        questions.append({"fact_id": f"R{len(questions) + 1:04d}", "kind": f"{kind}/{style}", "model": model,
                          "question": question, "doc_id": doc_id, "version": version, "page": page})

    for model, m in MODELS.items():
        s = model.lower().replace("-", "")
        manuel, fiche = f"manuel_{s}", f"fiche_alarmes_{s}"

        for v in m["voyants"]:  # la reponse est dans le manuel, page 2
            add("familier", "voyant", model, FAMILIER_VOYANTS[(model, v["label"])], manuel, "v1", 2)
            add("couleur_seule", "voyant", model,
                f"Un voyant {v['color']} est allumé sur le {model}, qu'est-ce que ça signifie ?", manuel, "v1", 2)

        for i, a in enumerate(m["alarms"]):  # 3 alarmes par page dans la fiche
            page = 1 if i < 3 else 2
            add("familier", "alarme", model, FAMILIER_ALARMES[(model, a["code"])], fiche, "v1", page)
            add("code_seul", "alarme", model, f"Le {model} affiche {a['code']}, que dois-je faire ?", fiche, "v1", page)

        for p in m["procedures"]:  # la bonne version est la plus recente
            version = "v2" if p["interval_v2"] else "v1"
            add("familier", "procedure", model,
                f"Tous les combien faut-il faire ça sur le {model} : {p['title'].lower()} ?",
                f"proc_{s}_{p['slug']}", version, 1)
    return questions


def main():
    questions = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for q in questions:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    print(f"{len(questions)} questions réalistes -> {OUT.relative_to(OUT.parents[2])}")


if __name__ == "__main__":
    main()