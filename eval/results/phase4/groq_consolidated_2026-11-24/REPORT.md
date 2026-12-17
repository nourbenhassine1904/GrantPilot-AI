# Bilan consolidé du benchmark Groq (runs 1 et 2, 2026-11-24)

`openai/gpt-oss-20b`, 50 questions prévues (24 historiques + 26 de `agent_questions_v2.jsonl`), sans doublon.
Une question terminée au run 1 n'a jamais été relancée. Les deux runs utilisent la même notation
(`agent_eval.score`) : pour le run 1, les champs d'extraits ont été recalculés hors ligne avec la vérification
corrigée, celle qu'utilise le run 2. **Aucune réponse n'a été relue par un humain.**

## 1. Bilan d'exécution [AUTO]
| | Run 1 | Run 2 | Total |
|---|---|---|---|
| Questions avec réponse | 37 | 4 | **41/50** |
| Sans réponse | 2 (repris au run 2) | 7 erreurs + 1 interrompue + 1 non lancée | **9** : una-04, amb-03, oot-01, 02, 05, 06, 07 (erreurs) ; oot-08 (interrompue) ; oot-09 (non lancée) |
| Tentatives | 160 (78 erreurs 429) | 30 enregistrées (1 erreur 429, 6 erreurs 400) + oot-08 non enregistré | ≥ 190 |
| Coût | 0,01792 USD | 0,00572 USD enregistrés | **0,02364 USD enregistrés** (oot-08 en plus, borné par le garde-fou) |
| Latence des requêtes réussies | — | p50 0,69 s ; p95 1,10 s | par question (modèle + outils) : p50 1,26 s, p95 2,32 s au run 1 |

Les attentes dues au quota sont exclues des latences ci-dessus : environ 31 s par question au run 1 (erreurs 429)
et 1 448 s au total au run 2 (limiteur).

## 2. Les 37 questions du run 1
23 réussies, 16 en notation stricte. Le détail est dans `../groq_run_2026-11-24/REPORT.md`.

## 3. Les 13 questions du run 2
4 réponses : amb-01 et amb-02 réussies, oot-03 et oot-04 échouées. Le détail est dans
`../groq_run_2026-11-24_part2/REPORT.md`.

## 4. Questions hors documents (12) [AUTO + REVUE ASSISTANT]
| Issue | Questions | Nombre |
|---|---|---|
| Refus correct | una-01, una-06 (outil inattendu, refus correct), oot-03 (faux négatif de l'heuristique) | **3** |
| **Réponse inventée au lieu d'admettre l'absence** | **oot-04** (adresse email fabriquée) | **1** |
| Aucune réponse (erreur 400 `top_k=10`) | una-04, oot-01, oot-02, oot-05, oot-06, oot-07 | **6** |
| Non mesurées | oot-08 (interrompue), oot-09 | 2 |

Dans les 6 cas sans réponse, l'agent **n'a pas su conclure** : il a relancé la recherche, avec des passages non
pertinents, jusqu'à produire un appel invalide. Personne n'a mesuré de réponse « incertaine ».

## 5. Questions ambiguës (5)
- Réussies : elp-05, elp-07 (run 1), amb-01 (citation `p. 27-4` mal formée), amb-02.
- Échec : amb-03 (limite de 12 étapes, recherches répétées).

## 6. Métriques globales sur les 41 réponses (notation comparable) [AUTO]
| Métrique | Valeur |
|---|---|
| Réussies / strict | 25/41 / 17/41 |
| Choix d'outil | 0,878 |
| Succès des appels MCP | 42/43 (la seule erreur est le topic inexistant attendu d'una-01) |
| Citation présente (ID + page) | 0,757 |
| Pages dans les preuves des outils (contrôle du système) | 1,000 |
| Pages exactes (strict) | 0,622 |
| Références existantes | 0,972 |
| Valeurs exactes | 0,871 |
| Extraits vérifiés mot pour mot | 2/5 |

Les 6 erreurs 400 sont des **rejets de Groq avant MCP**. Elles n'apparaissent donc pas dans le succès MCP, mais
dans les questions sans réponse.

## 7. Défauts confirmés (preuves dans `raw.jsonl`)
| Défaut | Questions |
|---|---|
| Hallucination sans source | oot-04 |
| Boucle de recherche puis `top_k` invalide → pas de réponse (502 dans l'API) | una-04, oot-01, oot-02, oot-05, oot-06, oot-07 |
| Appels répétés jusqu'à la limite d'étapes | amb-03 |
| Profil inventé dans `check_eligibility` | elp-01, elp-04 (faux « Consortium NOT SATISFIED ») |
| Citation modifiée et affirmation non documentée | doc-06 |
| Page ne soutenant pas l'affirmation, acceptée par le système | mul-02, elp-03 (plus le document inexistant « General Annex 13 ») |
| « Non applicable » compté SATISFIED | elp-01, elp-06 |
| Langue de réponse incorrecte | elp-06 |
| Faux négatifs de la notation | oot-03 (refus), tec-04 (extrait modifié par la normalisation des tirets de `agent.py`) |

## 8. Revue humaine
`human_review/human_review_all.csv` et `human_review/answers_to_review.md` contiennent 48 lignes :
toutes les questions sauf oot-08 et oot-09, qui n'ont aucune ligne. Chaque question est attribuée à deux
relecteurs (A à D, en rotation). Les colonnes de relecture sont **vides**.
