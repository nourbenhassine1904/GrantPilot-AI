# Phase 5 — audit post-corrections P1 et préparation de la validation réelle (2026-11-24)

Aucun appel Groq. Aucun code modifié pendant cet audit. Seuls deux fichiers de données/rapport sont créés :
`eval/p1_validation/scenarios.json` et ce rapport.
Sondes en lecture seule : `p5_probes.py` (scratchpad, hors projet).

## 1. Fichiers modifiés (non commités)
- **P1** : `agent.py`, `mcp_server.py`, `compliance.py`, `api.py`, `frontend/src/types/api.ts`,
  `frontend/src/components/Compliance.tsx`, `tests/test_agent.py`, `test_api.py`, `test_compliance.py`,
  `Compliance.test.tsx`, `eval/compliance_eval.py` (une attente).
- **Phases 3-4**, déjà présentes avant P1 : `benchmark/*.py`, `tests/test_benchmark.py`, `TopicPage.tsx`,
  `services/api.ts`, `package.json` (vitest), scripts `eval/*.py`.

## 2. Les cinq corrections, vérifiées dans le code et par sondes réelles

| # | Logique réellement implémentée | Sonde / constat | Chemins non couverts ou cas limites |
|---|---|---|---|
| 1 MCP / boucles | `top_k` : schéma 1-50, ramené à 8 ; `call_tools` : clé = (outil, arguments JSON triés), appel identique non exécuté ; ≤ 3 `search_documents` exécutés par question | Schéma réel stdio : `maximum 50` ; `top_k=50` → 8 passages ; `top_k=51` → erreur MCP | Requêtes quasi identiques (reformulées) non dédoublonnées, seulement plafonnées. Pas de plafond pour les autres outils (une boucle `get_funding_call` finit sur la limite d'étapes, donc en réponse contrôlée). Un appel en erreur ne peut plus être retenté avec les mêmes arguments |
| 2 Profil | `guard_profile` avant `check_eligibility` (pays nommé, adjectif ou préfixe de 4 lettres ; consortium « tout ou rien » si la question parle de consortium ou de partenaires ; type et champs oui/non si un mot-clé est présent) | **Faux maintiens confirmés** : Mali (« formalities »), India (« indicative »), Oman (« woman »), Poland (« polished »), Australia (« Austrian ») ; type de recherche gardé à cause de « Research and Innovation Action » ; `has_gender_equality_plan=False` gardé pour la question « Do we need a GEP? » ; `controlled_by_china=True` gardé pour « Are Chinese entities eligible? » | Correspondance par sous-chaîne sans frontière de mot ; la présence d'un mot-clé n'est pas la preuve d'un fait énoncé ; mauvaise correspondance (SME → `other`) non détectée |
| 3 NOT_APPLICABLE | 3 cas (plan d'égalité hors États membres et pays associés, entité exemptée, pas de données satellite) ; le statut global ignore N/A ; N/A non vérifié → INDETERMINATE | Kenya + ONG + consortium valide → SATISFIED (N/A ×2), correct selon les règles. **Pays mal orthographié (« Frnace »)** → plan d'égalité NOT_APPLICABLE, Chine et Russie SATISFIED | Un pays non reconnu est traité comme un pays tiers connu (préexistant, aggravé par N/A sur le plan d'égalité). La branche « aucun critère applicable » n'est pas testée (inatteignable en pratique) |
| 4 Citations | `citation_problems` : référence inconnue, extrait non verbatim (avant la citation, même ligne), chiffres et dates ISO absents de la page ; citations consécutives groupées ; confiance → partial | Chiffre faux (17.5) détecté ; « General Annex B » signalé inconnu | **Non détectés** : affirmation sans chiffre sur une mauvaise page, extrait placé *après* la citation, intervalle de pages mal formé (`p. 27-4`). `check_citations` reste au niveau du topic |
| 5 Hors corpus | Limite d'étapes / 400 `tool_use_failed` → réponse `NOT_FOUND`, `stopped`, `insufficient`, trace conservée, HTTP 200 ; réponse **sans aucun appel d'outil** contenant des éléments précis → préfixe « Unverified » | **Outil en erreur puis valeur inventée** (« The deadline is 15 Sep 2028 ») : **pas de préfixe** (condition = aucun appel d'outil, au lieu d'aucune source), confiance insufficient seulement | Les erreurs 429 et les autres 400 donnent toujours un 502 (voulu). `top_k > 50` → erreur, puis réponse contrôlée. `NOT_FOUND` est en anglais |

Interface : `AskResponse.warnings` (TS) ne déclare pas `stopped`, `unsourced_specifics` ni `citation_problems`, et
`AgentAnswer` ne les affiche pas en avertissement dédié (visibles seulement dans les raisons de confiance).

## 3. Tests exécutés (résultats réels)
- pytest complet avec les intégrations réelles activées (MiniLM, Docker/Qdrant/CLI, sans Groq) : **215 réussis, 0 ignoré**.
- Sous-ensemble agent, conformité, API, MCP et session : 98 réussis.
- Ruff : aucune erreur. Vitest : 6/6. Build : OK. oxlint : code de sortie 0.
- Sondes réelles : schéma MCP stdio, recherche Qdrant, garde de profil, éligibilité, citations, scénario outil-erreur.
- **Toutes les validations de l'agent utilisent un modèle simulé. Aucune n'est une validation réelle.**

## 4. Jeu de validation ciblé
`eval/p1_validation/scenarios.json` : **17 scénarios nouveaux** (`p1v-01` à `p1v-17`), avec pour chacun la question,
le défaut ciblé, le comportement attendu, l'appel MCP attendu et des critères objectifs (`checks`).
S'y ajoute un **rejeu de 15 questions historiques inchangées** (una-04, amb-03, oot-01, 02, 04 à 09, elp-01, elp-04,
elp-06, mul-02, doc-06), dont les textes sont lus dans leurs fichiers.

| Correction | Scénarios |
|---|---|
| 1 MCP / boucles | p1v-01, 03, 04, 06, 07 + rejeu una-04, amb-03, oot-01, 02, 05, 06, 07 |
| 2 Profil | p1v-08, 09, 10, 11 + rejeu elp-01, elp-04 |
| 3 NOT_APPLICABLE | p1v-08, 11, 12, 13 + rejeu elp-06 |
| 4 Citations | p1v-07, 14, 15, 16 + rejeu mul-02, doc-06 |
| 5 Hors corpus | p1v-01 à 06 + rejeu oot-04, oot-08, oot-09 |
| Langue (P2, observation seulement) | p1v-17 |

## 5. Budget prévisionnel (aucun appel effectué)
| | Estimation | Base |
|---|---|---|
| Questions | 32 (17 + 15) | |
| Requêtes réussies | ≈ 65-80 | 2,1-2,2 requêtes réussies par question (runs 1 et 2) |
| Tentatives (avec 429) | ≈ 70-85 → **plafond proposé : 100** | limiteur du run 2 : 1 erreur 429 sur 30 tentatives |
| Tokens | ≈ 150-180 K | ≈ 5 K par question observés |
| Coût | ≈ 0,015-0,02 USD → **budget proposé : 0,03 USD** | 0,00048-0,00052 USD par question ; 0,075/0,30 USD par M de tokens |
| Durée | ≈ 70-100 min | limiteur ≈ 1 appel par minute sous 8 000 tokens/min |

**Risque de quota journalier** : le run 2 a calé après environ 260 K tokens consommés dans la journée, probablement à
cause d'une limite de tokens par jour. Il faut lancer le run un autre jour et vérifier les limites sur la console Groq.

## 6. Exécution (après autorisation)
Le harnais `groq_benchmark_resume.py` ne sait reprendre que le run 1 (13 questions fixes). Un **nouveau script**
`eval/groq_p1_validation.py` est nécessaire. Il réutiliserait `PacedModel`, `Limiter` et `RecordingClient` ;
il évaluerait les `checks` des scénarios et `agent_eval.score` pour le rejeu ; il écrirait dans un nouveau dossier.
**Écrire ce script est une modification de code, à autoriser.** Commandes prévues :

```powershell
docker compose up -d
$env:HF_HUB_OFFLINE = "1"
.\.venv\Scripts\python.exe eval/groq_p1_validation.py --dry-run          # modèle simulé, aucun appel Groq
.\.venv\Scripts\python.exe eval/groq_p1_validation.py `
    --scenarios eval/p1_validation/scenarios.json `
    --out eval/results/phase5/p1_validation_<date> --max-calls 100 --budget 0.03
.\.venv\Scripts\python.exe eval/groq_consolidate.py   # inchangé ; un rapport avant/après propre à P1 sera produit à part
```
