# MaintiDoc — Fiche de limites

## Ce que le système fait

- Il répond à des questions sur quatre équipements fictifs : PC-200, PC-350, CV-75, CV-110.
- Il cite le document, la version, la page et l'élément utilisés.
- Il consulte l'historique des interventions par un serveur MCP.
- Il prépare un brouillon de ticket. Le ticket n'est créé qu'après validation humaine.

## Ce que le système ne fait pas

- Il ne pilote aucun équipement.
- Il ne garantit aucun diagnostic.
- Il ne remplace ni les procédures de sécurité ni un technicien habilité.
- Il ne crée jamais de ticket sans approbation explicite.

## Conditions d'utilisation

- Utilisateurs : techniciens et responsables de maintenance, identifiés.
- Chaque utilisateur ne voit que les documents de ses groupes d'accès.
- Toute réponse doit être vérifiée dans le document cité avant une intervention.

## Limites connues

| Limite | Conséquence |
|---|---|
| Le corpus est synthétique (44 documents, 132 éléments). | Les résultats sont probablement meilleurs que sur des manuels réels. |
| Les photos de test sont générées à partir des figures. | La recherche visuelle n'est pas validée sur de vraies photos. |
| Le modèle de vision est Qwen2.5-VL 3B, quantifié, sur processeur. | Il cite mal ses sources et choisit mal le statut. Le code corrige ces deux points. |
| Le modèle de vision ne distingue pas le voyant allumé. | L'équipement est identifié par OCR. Le voyant vient de la question. |
| La vérification des citations est lexicale (nombres et mots communs). | Une citation acceptée peut ne pas soutenir toute la réponse. |
| Une seule bonne page par question dans l'évaluation. | Certaines réponses défendables sont comptées comme fausses. |
| Le reranker est adapté sur deux équipements seulement. | La généralisation à d'autres familles n'est pas démontrée. |
| L'authentification est simulée (choix dans une liste). | Aucun mot de passe, aucune API d'authentification. |
| La détection d'injection repose sur des motifs simples. | Une injection formulée autrement n'est pas signalée. La protection réelle vient de l'absence d'outil donné au modèle. |

## Travaux non réalisés par rapport au cadrage

- Jeu complet de 150 scénarios de bout en bout.
- Stockage PostgreSQL et MinIO. Les métadonnées sont dans Qdrant et dans des fichiers JSON.
- API FastAPI. L'interface Streamlit appelle directement le workflow.
- Inférence avec Transformers ou vLLM sur GPU. Le modèle tourne avec Ollama sur processeur.
- Surveillance en production et retour à une version précédente.

## Sécurité

L'absence d'échec dans nos tests ne garantit pas la sécurité du système.