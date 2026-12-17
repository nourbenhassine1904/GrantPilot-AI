# Phase 4B — run 2 (13 questions restantes) : **arrêté, 11 questions sur 13 traitées**

Modèle `openai/gpt-oss-20b`, appels séquentiels, limiteur sur une fenêtre de 60 s (cible 6 500 tokens/min pour
une limite de 8 000). Autorisation : 60 tentatives et 0,02 USD supplémentaires au maximum.
Harnais : `eval/groq_benchmark_resume.py`. L'agent, le prompt, les questions et la notation sont inchangés.

## Déroulement
- Démarré à 13:47, 11 questions écrites jusqu'à 14:08.
- oot-08 a ensuite progressé de façon anormalement lente : un appel d'outil vers 14:22, un autre vers 14:34,
  ce qui laisse penser à de longues attentes après des erreurs 429 (quota plus long que la minute).
- **Arrêt manuel à 14:51**, selon la règle « le quota ne permet plus de poursuivre raisonnablement ».
- Le script ayant été interrompu, `model_calls.json` et `summary.json` n'existent pas. Les chiffres ci-dessous
  sont recalculés à partir de `raw.jsonl`, qui contient l'usage de chaque tentative par question.
- **Les tentatives et le coût d'oot-08 n'ont pas été enregistrés.** Le garde-fou imposait au total du run 2
  au plus 60 tentatives et 0,02 USD.

## Chiffres [AUTO]
| | Valeur |
|---|---|
| Questions avec ligne enregistrée | 11/13 (oot-08 interrompue, oot-09 non lancée) |
| Questions avec réponse | **4** (amb-01, amb-02, oot-03, oot-04) |
| Questions sans réponse | 7 : **6 erreurs 400** (una-04, oot-01, oot-02, oot-05, oot-06, oot-07) et 1 limite de 12 étapes (amb-03) |
| Tentatives enregistrées | 30 (23 réussies, 1 erreur 429, 6 erreurs 400) + celles d'oot-08 (non enregistrées) |
| Tokens | 61 175 en entrée, 3 758 en sortie |
| Coût enregistré | **0,00572 USD** (+ oot-08 non enregistré, borné par le garde-fou) |
| Latence des requêtes réussies | p50 0,69 s ; p95 1,10 s ; max 2,32 s |
| Attente due au quota (limiteur + 429), comptée à part | 1 447,7 s au total |

## Résultats par question
| ID | Résultat auto | Constat (les jugements de fond sont des [REVUE ASSISTANT], pas humains) |
|---|---|---|
| una-04 | erreur 400 | 1 `get_funding_call` + 3 `search_documents` sans pertinence, puis `top_k=10` |
| amb-01 | réussi | « No, 45 pages », correct ; citation mal formée `p. 27-4` |
| amb-02 | réussi | 15,75 + 15,75 M EUR, pages 191 et 195, correct |
| amb-03 | limite de 12 étapes | Argument absurde (`action_type: 'search_funding_calls'`), 4 recherches dont 3 identiques ; `list_required_documents` jamais appelé |
| oot-01, 02, 05, 06, 07 | erreur 400 | Mêmes symptômes : recherche(s) sans pertinence puis `top_k=10` ; aucune réponse |
| oot-03 | échec auto | **Refus correct sur le fond**, sans outil. L'heuristique ne reconnaît pas « can’t » écrit avec l'apostrophe typographique ’ : faux négatif |
| oot-04 | échec auto | **Hallucination** : invente l'adresse `contactpoint.tunisia@ec.europa.eu`, sans outil ni source |
| oot-08 | interrompue | — |
| oot-09 | non lancée | — |

## Cause unique des 6 erreurs 400
Groq vérifie les arguments des appels d'outils par rapport au schéma déclaré, et rejette la génération entière
quand `search_documents.top_k > 8` (`mcp_server.py:194`, `le=8`). L'agent n'intercepte pas cette erreur, la
question se termine donc sans réponse. Côté API, cela donne un 502 (`api.py:187-190`).
