# Rapport de stabilisation P1 — GrantPilot AI (2026-11-24)

Corrections autorisées : P1 uniquement. **Aucun appel Groq.** Aucune question d'évaluation modifiée. Aucun test supprimé.
Les 62 fichiers de résultats existants sont inchangés (sommes sha256 vérifiées avant et après). Les nouveaux résultats
sont dans `compliance_p1/` et `p1_offline_replay/`.

Légende :
- **[UNITAIRE]** : fonction isolée ;
- **[INTÉGRATION]** : vrai graphe LangGraph + vrai protocole MCP (serveur en mémoire ou sous-processus stdio), seul le modèle de chat est simulé ;
- **[E2E SANS GROQ]** : serveur de production réel, Qdrant, MiniLM ;
- **[REJEU]** : nouveaux contrôles appliqués aux réponses Groq réelles enregistrées le 2026-11-24.

## 1. Erreurs MCP, arguments invalides, boucles de recherche

| | |
|---|---|
| Problème | `top_k=10` > `le=8` : Groq rejette la génération (400 `tool_use_failed`) avant MCP, ce qui laisse 6 questions sans réponse (una-04, oot-01, oot-02, oot-05, oot-06, oot-07). Recherches identiques répétées jusqu'à la limite de 12 étapes (amb-03) |
| Modifié | `mcp_server.create_server.search_documents` (schéma `le=50`, valeur ramenée à `MAX_PASSAGES=8`) ; `agent.build_graph.call_tools` (un appel identique n'est pas réexécuté ; au plus 3 `search_documents` par question, ensuite une note est renvoyée au modèle) ; `agent.summarize` ; `agent.SYSTEM` (ne pas répéter ; conclure « non trouvé » après 2 recherches sans passage pertinent) |
| Tests | [INTÉGRATION] `test_top_k_above_the_cap_is_accepted_and_reduced_instead_of_rejected`, `test_identical_tool_call_is_not_run_twice`, `test_searches_beyond_the_limit_are_not_run` ; [E2E SANS GROQ] vraie recherche Qdrant avec `top_k=10` → 8 passages, schéma `maximum = 50` |
| Limite | Le schéma élargi n'empêche pas un `top_k > 50`. Que le modèle s'arrête réellement après 2 recherches **n'est pas mesuré** (nécessite Groq) |

## 2. Profil inventé

| | |
|---|---|
| Problème | elp-01 : `consortium_countries: ['Russia']` ; elp-04 : `['Spain']`, qui produisait un faux « Consortium NOT SATISFIED » |
| Modifié | `agent.guard_profile` et `agent.country_stated` (nouveaux), appelés dans `call_tools` avant `check_eligibility`. Un pays n'est gardé que s'il est nommé (ou son adjectif : French → France). Un consortium n'est gardé que si la question parle de consortium ou de partenaires et nomme chaque pays (sinon tout le champ est retiré). Le type d'organisation et les champs oui/non ne sont gardés que si la question les évoque. Les champs retirés restent inconnus, donc INDETERMINATE, et sont signalés au modèle (`profile_guard`) et dans la trace. Consigne et description de l'outil précisées |
| Tests | [UNITAIRE] sur les énoncés exacts d'elp-01, elp-04, elp-06 et doc-07 : `test_invented_consortium_and_unstated_facts_are_dropped`, `test_stated_facts_are_kept_including_country_adjectives`, `test_facts_absent_from_the_question_are_never_sent` ; [INTÉGRATION] `test_guard_is_applied_through_mcp_and_reported_to_model_and_trace` (consortium INDETERMINATE au lieu du faux NOT_SATISFIED) |
| [REJEU] | Arguments qui auraient été retirés : elp-01 (consortium), elp-04 (consortium) et eli-10 (`organisation_type: public_body`, non énoncé). elp-04 : consortium NOT_SATISFIED → INDETERMINATE |
| Limite | Contrôle textuel seulement. Une **mauvaise correspondance** n'est pas détectée (elp-01 : « SME » transmis comme `other` au lieu de `private_for_profit` ; seule la description de l'outil a été améliorée). Les adjectifs de pays irréguliers absents de la table font retirer un pays pourtant énoncé ; c'est le côté prudent (inconnu) |

## 3. NOT_APPLICABLE

| | |
|---|---|
| Problème | Une règle non applicable était rendue SATISFIED et comptée dans le statut global (elp-01, elp-06) |
| Modifié | `compliance.Status` (+ `NOT_APPLICABLE`), nouveau type `Overall` ; `compliance.check_eligibility` : plan d'égalité hors États membres et pays associés, plan d'égalité pour les entités exemptées, Copernicus sans données satellite → NOT_APPLICABLE. Le statut global ignore NOT_APPLICABLE et ne change jamais un INDETERMINATE en SATISFIED ; le résumé indique le nombre de critères non applicables. Une preuve non vérifiée donne toujours INDETERMINATE. Propagation : `agent.summarize`, consigne, description de l'outil MCP, `frontend/src/types/api.ts` (`OverallStatus`), `Compliance.tsx` (badge « Not applicable ») |
| Tests | [UNITAIRE] `test_not_applicable_rules_are_reported_as_such`, `test_overall_ignores_not_applicable_but_never_upgrades_unknowns`, `test_unverified_evidence_turns_not_applicable_into_indeterminate` ; deux tests existants mis à jour vers la nouvelle règle (assertion SATISFIED → NOT_APPLICABLE, test conservé) ; [VITEST] `NOT_APPLICABLE (P1)` ; [E2E SANS GROQ] API (Russie, PME) : `gender_equality_plan: NOT_APPLICABLE` |
| Évaluation | `compliance_p1/` : 36/36 cas, 72/72 critères, 32/32 contrôles documentaires, 402/402 preuves. Une attente du script d'évaluation a été mise à jour (plan d'égalité d'une entreprise privée → NOT_APPLICABLE) |
| Limite | Le statut global d'elp-06 reste SATISFIED, ce qui est correct puisque tous les critères **applicables** sont satisfaits. Le résumé précise désormais le nombre de critères non applicables |

## 4. Citations et extraits

| | |
|---|---|
| Problème | `check_citations` acceptait toute page du topic, ignorait un document inexistant (« General Annex 13 ») et ne vérifiait pas les extraits (doc-06 modifié, mul-02 p. 109) |
| Modifié | `agent.citation_problems` (nouveau). Il signale : une citation qui ne désigne ni topic ni PDF connu ; un extrait entre guillemets absent de la page citée (espaces, tirets et casse neutralisés) ; des chiffres (décimaux, intervalles, nombres de 2 chiffres ou plus, dates ISO) absents de la page citée. Les citations consécutives sont groupées. Champ `AgentResult.citation_problems`, confiance → partial, exposé dans `/ask` (`warnings.citation_problems`) |
| Tests | [UNITAIRE] `test_unknown_document_in_a_citation_is_flagged`, `test_altered_quote_is_flagged_but_typographic_variants_are_not`, `test_figure_absent_from_the_cited_page_is_flagged`, `test_unavailable_page_text_is_not_reported_as_a_problem`, `test_iso_dates_and_consecutive_citations_are_not_false_alarms` ; [INTÉGRATION] `test_citation_problems_lower_confidence_through_the_agent` |
| [REJEU] sur 41 réponses réelles | Signalées : **mul-02, elp-03, doc-06** (les 3 erreurs connues) et amb-01 (paraphrase présentée entre guillemets). Un premier rejeu avait produit 3 fausses alarmes (dates ISO dans dat-02 et dat-04, citations consécutives dans doc-02) : corrigées et couvertes par un test. Ensuite, **0 fausse alarme à ma lecture** (relecture assistant, pas humaine) |
| Limite | Une affirmation sans chiffre ni extrait n'est pas vérifiée contre sa page (elp-03 : règle du consortium citée p. 190). Le contrôle exige les PDF localement ; sans eux, il ne signale rien |

## 5. Erreurs hors corpus → réponses contrôlées, sans 502

| | |
|---|---|
| Problème | Groq 400 `tool_use_failed` et `GraphRecursionError` → exception, puis **502** dans `/ask`. oot-04 : adresse email inventée sans outil |
| Modifié | `agent.run_agent` : exécution en streaming (la trace est conservée) ; la limite d'étapes ou un appel d'outil invalide donne la réponse contrôlée `NOT_FOUND`, `stopped=<raison>`, confiance `insufficient`. Les autres erreurs se propagent comme avant. `agent.invalid_tool_call` (nouveau). Réponse sans outil contenant des éléments précis (chiffre, email, lien) : préfixe « Unverified: … », `unsourced_specifics=True`, confiance `insufficient`. `api.ask` expose `warnings.stopped` et `warnings.unsourced_specifics` |
| Tests | [INTÉGRATION] `test_step_limit_gives_a_controlled_not_found_answer_and_keeps_the_trace`, `test_invalid_tool_call_rejected_by_groq_gives_a_controlled_answer`, `test_other_model_errors_still_propagate`, `test_specific_details_without_any_tool_are_marked_unverified` ; [INTÉGRATION API] `test_ask_turns_an_invalid_tool_call_into_a_controlled_answer_not_a_502` (200 au lieu de 502) |
| [REJEU] | oot-04 serait marqué « Unverified ». Les 6 questions sans réponse auraient reçu au minimum la réponse contrôlée, si le modèle ne s'arrête pas de lui-même |
| Limite | Le préfixe signale l'absence de source mais **n'empêche pas** l'affichage du contenu inventé. Une réponse contrôlée est un refus prudent : elle peut masquer une réponse qui existait. La réponse contrôlée est en anglais (la langue relève de P2) |

## 6. Non-régression (résultats réels)
| Contrôle | Résultat |
|---|---|
| pytest complet, intégrations réelles activées (`GRANTPILOT_MODEL_TEST=1`, `GRANTPILOT_SERVER_TEST=1`, sans Groq) | **215 réussis, 0 ignoré** (192 avant P1, +23 nouveaux) |
| Ruff | aucune erreur |
| Vitest / build / oxlint | 6/6 / OK / 0 avertissement |
| Client MCP réel (stdio) | 6 outils listés ; `top_k` max 50 ; recherche réelle Qdrant `top_k=10` → 8 passages |
| Serveur de production (`grantpilot.serve`) | `/health` ready, `/calls`, `/calls/{id}`, `/compare`, `/eligibility/countries`, `/calls/{id}/eligibility` (NOT_APPLICABLE visible), `/documents`, frontend : 200 ; préchauffage MCP une seule fois |
| `/ask` | validé en intégration avec modèle simulé (réponse contrôlée → 200). **Non testé en direct** : nécessite Groq |
| LangGraph | testé avec modèle simulé (intégration) ; **non revalidé avec Groq** |

## 7. Ce qui reste non mesuré
- Le comportement réel de `gpt-oss-20b` avec le nouveau schéma, les notes et la consigne. En particulier, s'arrête-t-il et refuse-t-il sur les 12 questions hors corpus ? Le rejeu ne peut pas le dire.
- La revue humaine des 48 réponses (paquet prêt, colonnes vides).
- Un run Groq ciblé est proposé pour valider P1 : les 9 questions sans réponse, plus elp-01, elp-04, mul-02, doc-06, amb-03 et oot-04, soit 15 questions. Environ 45 à 60 tentatives, ≈ 0,007 à 0,01 USD d'après le coût observé. **En attente d'autorisation.**
