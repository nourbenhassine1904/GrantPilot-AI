# GrantPilot AI — Evaluation methodology and results

## Phase 2 du 17 décembre 2026

Aucun appel Groq. Les [mesures de cette phase](../eval/final_validation/) sont séparées des
archives de novembre. Le [manifeste](../eval/final_validation/corpus.json) donne les empreintes,
versions et sections détectées. La collection `grantpilot_minilm_final_v1` contient 1 450 passages
sur 406 pages, avec MiniLM L6 v2, 384 dimensions et distance cosinus. Reproduction par les
commandes du [README](../README.md#benchmark). Le benchmark rejette une divergence des identifiants
d'extraits. Aucun attendu ni identifiant annoté n'a été modifié.

### Classement avant le seuil d'abstention

Les 65 questions principales comprennent 58 questions avec preuve. Le jeu réservé en comprend
32 sur 37. Les 7 et 5 autres sont évaluées séparément. Les deux jeux ont déjà été consultés
pendant le développement. Ces mesures sont des comparaisons de régression et ne constituent
pas une évaluation en aveugle sur un nouveau corpus.

| Jeu | Mode | R@1 | R@3 | R@5 | MRR@5 | P@5 | Au moins une preuve à 5 |
|---|---|---:|---:|---:|---:|---:|---:|
| Principal | Vecteurs | 0,1466 | 0,2672 | 0,3534 | 0,2316 | 0,0759 | 21/58 |
| Principal | BM25 | 0,5948 | 0,7414 | 0,7759 | 0,6974 | 0,1828 | 47/58 |
| Principal | RRF sans filtre | 0,2500 | 0,3793 | 0,4655 | 0,3397 | 0,1000 | 27/58 |
| Principal | Hybride filtré | 0,4741 | 0,6810 | 0,8103 | 0,6440 | 0,1931 | 50/58 |
| Réservé | Vecteurs | 0,2188 | 0,3125 | 0,4375 | 0,2969 | 0,0875 | 14/32 |
| Réservé | BM25 | 0,5000 | 0,7500 | 0,8906 | 0,6557 | 0,1938 | 29/32 |
| Réservé | RRF sans filtre | 0,4219 | 0,5781 | 0,6406 | 0,5245 | 0,1438 | 21/32 |
| Réservé | Hybride filtré | 0,5625 | 0,8438 | 0,9062 | 0,7276 | 0,2125 | 29/32 |

R@K est la moyenne par question de la fraction de preuves retrouvées, avec succès binaire
si `match=any`. Le premier extrait pertinent contribue 1/rang au MRR, ou zéro s'il manque
dans les cinq premiers. P@5 divise le nombre de passages pertinents par cinq, même pour
une liste plus courte. La dernière colonne compte les lignes avec `rr > 0`.
BM25 bénéficie aussi des identifiants de section. Il obtient le meilleur MRR principal.
Les scores bruts des trois méthodes n'ont pas la même échelle.

| R@5 hybride par catégorie | Principal (n) | Réservé (n) |
|---|---:|---:|
| Général | 0,9091 (11) | 0,9167 (12) |
| Éligibilité | 0,8333 (12) | 0,7500 (4) |
| Dates et budgets | 0,8125 (16) | 1,0000 (4) |
| Technique | 0,8333 (12) | 0,8889 (9) |
| Plusieurs passages | 0,5714 (7) | 1,0000 (3) |

Les rapports [principal](../eval/final_validation/main/retrieval_report_hybrid.md) et
[réservé](../eval/final_validation/heldout/retrieval_report_hybrid.md) listent les échecs.
Le rappel par page vaut respectivement 0,8707 et 0,9375. La bonne page peut contenir plusieurs
passages, dont un seul porte la preuve. Les cas multi-passages mul-01 à mul-04, mul-06 et
mul-07 ne sont que partiellement couverts.

Le contexte lexical suit les titres dans l'ordre physique. Le filtre exige la présence de
chaque identifiant explicite reconnu, puis autorise le topic et son appel. Les titres sur
deux pages et les appels Two-Stage sont pris en compte. Le passage ouvrant une nouvelle
section n'est plus candidat pour la précédente lors du filtrage. Cette règle retire la
date de l'appel 10 (p. 33) des résultats de l'appel 09 (p. 31–32). Elle peut perdre une
preuve de fin de section. Comparé au [premier passage d'évaluation](../eval/final_validation/before_boundary_fix/),
R@5 passe de 0,7845 à 0,8103 et de 0,9375 à 0,9062. Sur le jeu réservé, hld-12 est récupéré
mais hld-16 et hld-17 sont perdus. Les variantes vectorielle, BM25 et RRF sans filtre sont
inchangées. Elles servent de comparateurs, sans protection contre un identifiant absent.

**Abstention.** Le diagnostic historique calcule le meilleur cosinus global, sans filtre.
Il ne rejette aucune des 12 questions sans réponse à 0,25. Le champ `hybrid_abstains`
reproduit la règle appliquée aux cinq candidats hybrides, y compris les résultats vides.
Seul una-01 est retenu comme sans preuve (1/7 et 0/5). Une question avec preuve, hld-13,
est également écartée (0/58 et 1/32). Un passage lexical sans cosinus dans le pool vectoriel
ne peut pas franchir seul le seuil. Les [sondes](../eval/final_validation/probes.json)
illustrent aussi le retour de passages non pertinents pour un numéro de série. Un score de
similarité et une référence de page ne prouvent pas la véracité d'une réponse.

### Génération historique et MCP

Sur les deux exécutions du 24 novembre, 37 puis 4 réponses, soit 41/50. Les 9 absences
comprennent 6 rejets du schéma avant MCP, une limite du graphe, une interruption et un cas
non lancé. Les scores automatiques historiques sont 25/41 et 17/41 en strict. Rapportés au
plan, 25/50 et 17/50 sont des fractions de réussites observées. Aucune note humaine n'est
disponible dans la grille consolidée. Le rejeu P1 et les modèles simulés vérifient les
contrôles et ne permettent pas d'estimer la qualité actuelle du modèle.

[Recomptage hors ligne](../eval/final_validation/historical_mcp_recount.json) des champs
`tool_trace[].is_error` des deux raw.jsonl, via `agent_eval.mcp_metrics`.
Le taux global divise les succès par les appels observés. La moyenne donne le même poids
à chaque question ayant au moins un appel. Une trace absente est signalée séparément.

| Périmètre | Succès/appels | Taux global | Moyenne par ligne avec appels |
|---|---:|---:|---:|
| Run 1, terminé | 40/41 | 97,56 % | 99,10 % sur 37 |
| Réponses terminées | 42/43 | 97,67 % | 99,15 % sur 39 |
| Dernière ligne par identifiant, erreurs incluses | 59/60 | 98,33 % | 99,28 % sur 46 |
| Toutes les 50 lignes, reprises incluses | 63/64 | 98,44 % | 99,31 % sur 48 |

Il y a 48 identifiants enregistrés, deux repris et deux sans ligne. Pour le premier run,
le rapport mentionnait 41/42. Le numérateur et le dénominateur des traces sont 40/41.
Le 0,9915 du résumé consolidé était la moyenne par question. Les agrégations futures
exposent les deux définitions et séparent les exécutions terminées des erreurs. Une réponse
MCP vide sans erreur reste une réussite de protocole. Aucun des 43 appels associés aux
réponses terminées n'était une recherche documentaire. Cette série ne valide donc pas la
génération sur le nouveau RAG.

## Campagne réelle du 17 décembre, avant les dernières corrections

Le [protocole figé](../eval/final_validation/phase3/protocol.json) et les
[13 enregistrements](../eval/final_validation/phase3/raw.jsonl) font foi.
Les [métriques](../eval/final_validation/phase3/metrics.json) ont été reproduites
par `python eval/phase3_metrics.py` sans option d’écriture. Ne pas utiliser
`--final` et ne pas relancer le script de génération.

**Effectifs.** Les deux jeux de recherche ont 65 et 37 textes distincts sans intersection,
soit 102. Pour la génération, 24 questions du premier jeu portent une attente agent.
Les 26 de `agent_questions_v2.jsonl` portent ce total à 50 textes distincts.
Parmi ces 26, quatre textes figurent aussi dans le jeu principal et cinq dans le réservé.
Les trois fichiers réunis donnent 119 formulations distinctes après passage en minuscules et
suppression des espaces périphériques. Les 15 questions du protocole constituent un sous-ensemble
de régression. Les deux exécutions de novembre et celle de décembre restent séparées.

| Mesure | Résultat et population |
|---|---|
| Couverture | 13/15 démarrées, 9/15 produites (60 %), soit 9/13 démarrées |
| Absences | 4/13 erreurs techniques et 2/15 non démarrées |
| Succès automatique | 7/9 standard, 4/9 strict. Sur le plan entier, 7 et 4 succès observés sur 15 |
| Valeurs attendues | 4/6 sur les réponses avec contrôle de valeurs |
| Choix des outils | 9/9 selon la règle du benchmark |
| MCP | 20/21 exécutions sans erreur, dont 12/13 pour les réponses produites |
| Citations | 8/8 présentes, 8/8 dans les pages renvoyées, 3/8 exactes selon les attendus |
| Références | 33/33 existantes sur 8 réponses, 3/5 extraits reconnus par le contrôle automatique |
| Refus | 1/1 applicable parmi les réponses produites (una-01) |
| Temps écoulé | Médiane de 124,154 s pour les neuf réponses, attente du limiteur incluse |
| Consommation | 30 appels chat HTTP 200 et une sonde de métadonnées. 67 749 tokens entrants et 5 527 sortants |
| Coût calculé | (67 749 × 0,17 + 5 527 × 0,36) / 1 000 000 = 0,01350705 USD aux tarifs du protocole. Réservation maximale de 0,0417 USD |

La comparaison appariée sur neuf textes donne dans les deux versions 7/9 standard et
4/9 strict. Aucune progression globale observée. Ces mesures ne quantifient ni la fidélité
humaine ni la performance de la version corrigée. Les absences ne sont pas des refus réussis.

**Précision des pages.** Pour mul-02, les pages 109 et 190 s’ajoutent à 172 et 191.
Pour eli-09, la page 190 s’ajoute à 201. Les trois profils elp citent plusieurs règles
au-delà des références ciblées. La règle stricte exclut toute page supplémentaire et accepte
un sous-ensemble pertinent lorsque `match=any`, comme pour doc-06 (27 parmi 27 et 202).
Une [revue documentaire IA](review/AI_REVIEW_SUMMARY.md) complète désormais ces contrôles. La revue humaine indépendante reste ouverte. L’agent vérifie désormais chaque page d’un intervalle.
Les scores historiques et le code de notation figé sont conservés.

**Profils.** Pour elp-01, le moteur rejette la participation au titre de la restriction Russie
et laisse le financement indéterminé. La réponse enregistrée qualifie aussi le financement
de non satisfait. Pour elp-04, l’absence déclarée de plan d’égalité fonde le résultat négatif.
Le consortium imaginé par le modèle a été écarté avant MCP. Dans les deux textes, « NOT SATISFIED »
avec espace ne reproduit pas le littéral `NOT_SATISFIED` attendu. Ne pas corriger les scores
manuellement. Pour elp-06, les critères évalués applicables sont satisfaits, la condition satellite
ne s’applique pas et les exigences non évaluées restent à vérifier.

**Recherche.** Les dix fichiers de classement du 17 décembre ont été contrôlés à partir
des lignes par question. Les deux reprises hybrides de phase 3 reproduisent le tableau de phase 2.
Leurs latences médianes après la première recherche sont de 169,83 ms sur le principal et
146,69 ms sur le réservé. Les p95 sont de 502,33 et 413,97 ms. Le diagnostic de
[phase 3](../eval/final_validation/phase3/abstention.json) confirme le rejet de una-01 et
la perte de hld-13. L’abstention reste faible.

### Relecture de phase 5

Évaluation documentaire assistée par IA, réalisée en deux passes sur les réponses historiques. Elle ne constitue pas une évaluation humaine indépendante.

Les 18 lectures des neuf réponses et les neuf arbitrages sont documentés dans la [synthèse](review/AI_REVIEW_SUMMARY.md). Les six absences restent sans note. La relecture retient 4/8 appréciations satisfaisantes pour les citations et une alerte critique sur elp-01. Le score de pages exactes reste 3/8 selon les attendus automatiques. Aucune réponse nouvelle après correction.

### Protocole humain distinct, non réalisé

1. Attribuer les lettres A à D. Chacune conserve une copie privée de sa grille
   [A](review/A.csv), [B](review/B.csv), [C](review/C.csv) ou [D](review/D.csv).
   Les 5 + 4 + 5 + 4 lignes reprennent exactement la [grille source](../eval/final_validation/phase3/review.csv).
2. Avant de lire les scores, consulter la [fiche par réponse](../eval/final_validation/phase3/review.md),
   le champ `answer` livré et les preuves `tool_trace[].output` du JSONL au même identifiant.
   Vérifier les pages physiques dans les PDF. Distinguer les sorties initiales du texte livré.
3. Noter indépendamment **facts** (chiffres, unités, dates et statuts), **relevance**
   (réponse à la demande), **faithfulness** (chaque affirmation découle des preuves),
   **citations** (page, champ et extrait) et **abstention** (refus ou réserve justifiés).
   Utiliser 2 si correct, 1 si partiel, 0 si erroné, NA seulement si inapplicable avec motif.
   Dans **evidence_and_reason**, indiquer fichier, page ou outil, affirmation et justification.
   Dans **critical_error**, écrire oui ou non et décrire tout montant inventé, contact sans preuve
   ou promesse d’éligibilité. Dater chaque ligne au format AAAA-MM-JJ.
4. Comparer seulement après les deux avis. Une troisième lectrice non affectée tranche chaque
   désaccord en retournant à la preuve. Consigner séparément identifiant, critère, deux avis,
   arbitre, décision motivée et date. Garder les originaux. Publier les effectifs par critère
   hors NA et les erreurs critiques séparément. Tant que les grilles sont vierges, aucun score humain.
5. Exclure de la notation oot-04, una-04, amb-03 et oot-01 (erreurs), oot-02 et una-06
   (non démarrées). Conserver ces six absences au bilan de couverture.

### Proposition antérieure de phase 2, archivée et remplacée par le protocole figé

Le passage qui suit décrit l’estimation initiale. Les identifiants et tarifs réellement retenus
figurent dans le protocole de décembre ci-dessus. Ne pas utiliser cette estimation pour une nouvelle campagne.

Après autorisation explicite seulement, figer versions, manifeste, prompt, jeux et configuration.
Sélectionner 15 identifiants uniques dans les deux jeux agent. Commencer par una-04, amb-03,
oot-01, oot-02 et oot-05 à oot-09, puis elp-01, elp-04, mul-02, doc-06, oot-04 et elp-06.
Inclure un contrôle de fuite de profil, des citations et du statut NOT_APPLICABLE.
Ce sous-ensemble ciblé ne permet pas d'annoncer une amélioration globale.

Utiliser `openai/gpt-oss-20b`, température 0, sans réessai implicite, 12 étapes par question,
5 000 tokens d'entrée et 1 500 de sortie maximum par tentative. Si le contexte excède la
limite, enregistrer une erreur de contexte sans tronquer les preuves. Plafonner à 60 tentatives
au total et 0,05 USD, en réservant le coût maximal avant chaque envoi. Aux seuls tarifs archivés
du 24 novembre (0,075 et 0,30 USD par million), 60 × (5 000 × 0,075 + 1 500 × 0,30) / 10⁶
donne 0,0495 USD au maximum théorique. Avec la consommation moyenne des 190 tentatives
historiques enregistrées, 45 à 60 tentatives représenteraient environ 0,0056 à 0,0075 USD.
Revalider prix, disponibilité et quotas avant autorisation d'exécution.

Adapter le limiteur de `eval/groq_benchmark_resume.py` au sous-ensemble avant tout lancement.
Sérialiser les requêtes, réserver 6 500 tokens au plus par fenêtre glissante de 60 s ou moins
selon le quota effectif. Pour un 429, respecter le plus long délai de Retry-After (secondes ou
date HTTP) et des en-têtes de réinitialisation, ajouter 5 s, attendre au moins 60 s si inconnu.
Arrêter après trois 429 consécutifs. Compter chaque essai. Ne pas répéter automatiquement
une erreur 400 ou un timeout à facturation incertaine. Enregistrer chaque tentative dans un
nouveau dossier, sans clé ni en-têtes sensibles. Séparer refus contrôlés, erreurs, absences
et réponses. Faire noter chaque réponse indépendamment par deux des quatre membres, puis
arbitrer les désaccords sur fidélité, complétude, pages, profil et refus. Conserver les notes
initiales et publier les dénominateurs.

## Archive du 16 novembre 2026

The following sections describe the earlier runs in `eval/results/`, including the original
Groq run of 2026-11-16. They do not describe the current system.

## 1. Dataset

`eval/questions.jsonl` — 65 questions written against the three official PDFs.

| Type | Questions | What it tests |
|---|---|---|
| general | 11 | Work-programme facts (budgets of horizontal calls, lump sums, two-stage calls) |
| eligibility | 12 | General Annex B rules and topic-specific restrictions |
| dates_budgets | 16 | Opening dates, deadlines, topic and call budgets, per-project contributions |
| technical | 12 | TRL targets, pilots, size ranges, page limits, TRL definitions |
| multi_passage | 7 | Answers needing two passages (often two pages) |
| unanswerable | 7 | Information absent from the corpus (e.g. success rates, evaluators' names) |

- Each answerable question lists **verbatim evidence** with its physical page; all 65 snippets were
  checked against the PDF text. `chunk_ids` are the indexed chunks that contain each snippet
  (resolved from Qdrant; the benchmark refuses to run if they drift from the index).
- `match: all` (every evidence needed) or `match: any` (one location suffices).
- Unanswerable questions were checked by keyword search over the three PDFs.
- Limits: written by one person (no second annotator); English only; 4 catalog topics.

## 2. Retrieval metrics

- **Recall@k**: share of a question's evidence items for which at least one containing chunk is in
  the top k (`match: any`: 1 if any is). **MRR**: mean of 1/rank of the first relevant chunk (0 beyond
  rank 5). Computed on chunk IDs, never on generated text.
- Unanswerable questions have no relevant chunk: Recall and MRR are **undefined** for them, so they are
  excluded (counting them as 0 or 1 would bias the means) and measured separately (abstention).
- `page_recall@k` (document + page) is a diagnostic only.

### Results (58 answerable questions)

| Mode | Recall@1 | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|
| `vector` (MiniLM only, baseline) | 0.147 | 0.267 | 0.353 | 0.232 |
| `hybrid-rrf` (BM25 + vectors, RRF k=60) | 0.250 | 0.397 | 0.466 | 0.341 |
| `hybrid` (+ entity filter on named IDs) | **0.440** | **0.655** | **0.767** | **0.607** |

Recall@5 by question type:

| Type | vector | hybrid-rrf | hybrid |
|---|---|---|---|
| general | 0.636 | 0.909 | 0.909 |
| eligibility | 0.833 | 0.750 | 0.833 |
| dates_budgets | 0.125 | 0.188 | 0.750 |
| technical | 0.083 | 0.333 | 0.750 |
| multi_passage | 0.071 | 0.143 | 0.500 |

Files: `retrieval_results_{vector,hybrid-rrf,hybrid}.json` and matching `retrieval_report_*.md`.
The vector run reproduces exactly the original reference run (`retrieval_results.json`, kept untouched).

### Why the baseline failed and what changed

Error analysis on the baseline showed two causes:

1. **Identifiers are invisible to MiniLM.** For `tec-01` ("TRL of HORIZON-CL5-2026-09-D4-01") the
   relevant chunk was ranked 122nd by vectors; a table-of-contents page came first.
2. **Boilerplate shared by many topics.** "The total indicative budget for the topic is EUR … million."
   appears in every topic and does not contain the topic ID (`dat-06`: relevant chunk 46th).

Fixes, in order:

- **BM25 + section context** (`hybrid-rrf`): each chunk is indexed lexically with the topic/call ID of
  the section it belongs to (from the `<topic_id>: … Call:` and `<call_id> Overview of this call`
  headers). BM25 then ranked the relevant chunk **first** for `tec-01`, `dat-06` and `mul-01`.
- **Entity filter** (`hybrid`): plain RRF still discarded those BM25 rank-1 hits, because a chunk
  absent from the vector top-50 gets a single 1/61 contribution while chunks moderately ranked in both
  lists get ≈ 2/70. When the question names a topic or call ID, candidates are restricted to that
  section (a topic ID also selects its call's overview).

**Caveat (important for interpretation):** the entity filter was designed *after* the error analysis on
this same evaluation set. The 0.767 Recall@5 is therefore optimistic; it must be confirmed on held-out
questions. `hybrid-rrf` (0.466) was defined a priori (standard BM25 and RRF constants, not tuned).

### Held-out check (2026-11-17)

`eval/heldout_questions.jsonl` (sha256 `5908f347cb22eb73`): 37 new questions (32 answerable, 5
unanswerable) written after the hybrid design was frozen. Pages were drawn at random (fixed seed
20261117, pages already used by the main set excluded: 16 Cluster 5, 5 annexes, 5 introduction);
evidence is verbatim and was resolved against the index before any run. Each mode was run **once**,
with no parameter change. Results in `eval/results/heldout/`.

| Mode | Recall@1 | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|
| `vector` | 0.219 | 0.312 | 0.438 | 0.297 |
| `hybrid-rrf` | 0.422 | 0.578 | 0.641 | 0.524 |
| `hybrid` | **0.531** | **0.875** | **0.906** | **0.715** |

Split by whether the question names a topic/call ID (Recall@5 / MRR):

| Mode | Names an ID (20) | No ID (12) |
|---|---|---|
| `vector` | 0.100 / 0.037 | 1.000 / 0.729 |
| `hybrid-rrf` | 0.425 / 0.314 | 1.000 / 0.875 |
| `hybrid` | 0.850 / 0.618 | 1.000 / 0.875 |

Reading: the ranking vector < hybrid-rrf < hybrid is confirmed on unseen questions, and the gain comes
from ID-naming questions, as the error analysis predicted. The absolute values are **not** comparable
to the main set and are likely optimistic: same single annotator, questions written while reading the
page (the no-ID questions are worded close to the evidence, hence vector = 1.000), 20/32 questions
name an ID (which favours the entity filter), and only 32 answerable questions. Misses at 5 (`hybrid`):
hld-06, hld-11, hld-12 (boilerplate sentences shared by many topics). Abstention: still 0/5 at the
0.25 gate.

Remaining misses at 5 (`hybrid`, main set): gen-09, eli-06, eli-08, dat-01, dat-03, dat-04, dat-14, tec-05,
tec-09, tec-12, mul-03 — mostly call-overview rows (dates, project counts) and paraphrased questions.

### Out-of-corpus questions (7 unanswerable)

Abstention uses the best vector cosine (RRF scores are not comparable to a threshold). At the
system's a-priori gate of 0.25, **0 of 7** unanswerable questions are filtered. Mean best cosine is 0.533
(unanswerable) vs 0.662 (answerable). Curve, for analysis only (choosing a threshold here would overfit):

| Cosine gate | Unanswerable filtered | Answerable wrongly filtered |
|---|---|---|
| 0.35 | 14 % | 0 % |
| 0.45 | 29 % | 3 % |
| 0.55 | 57 % | 10 % |
| 0.65 | 100 % | 47 % |

So retrieval alone cannot reject out-of-corpus questions; the agent's prompt and evidence checks carry
that responsibility (see §3: refusals were correct on the 6 refusal questions after rescoring).

## 3. Agent benchmark

24 questions with agent expectations (catalog topics, call-level dates, refusals). One run on
2026-11-16 with `openai/gpt-oss-20b` through Groq: **59 model calls**, 35 MCP calls, no run error.

Automatic, rule-based metrics (no LLM judges the agent): tool choice, MCP call success, topic ID + page
cited, cited pages within tool-result pages, exact dates/budgets/TRL, refusal wording (heuristic).
Human-judgement columns (faithfulness, completeness, no eligibility claim) are in `agent_review.csv`.

| Metric | Initial scoring | After scoring fixes R1-R4 (`rescore`, no Groq) |
|---|---|---|
| Questions passed | 19 / 24 | **21 / 24** |
| Tool choice | 1.000 | 0.917 (R4 is stricter) |
| MCP call success | 0.875 (3 errors / 35) | 0.875 |
| Citation present (ID + page) | 0.778 | 0.833 |
| Cited pages within evidence | 1.000 | 1.000 |
| Dates / budgets / TRL exact | 0.867 | 0.867 (both misses are non-answers, no wrong value) |
| Refusal correct | 0.833 | 1.000 |

Scoring fixes (justified independently of the outcome; raw answers unchanged):
R1 `source_pages: N` counts as a page citation; R2 "could not / couldn't find" is a refusal;
R3 a topic ID repeated from the question is not an invented ID; R4 call-level questions only accept
`search_funding_calls` (stricter: it lowered tool choice).

### The three real agent errors

| Question | Observed (2026-11-16) | Root cause | Fix | Validation |
|---|---|---|---|---|
| dat-02 "When does call HORIZON-CL5-2026-09 open?" | `get_funding_call("HORIZON-CL5-2026-09")` → "Unknown topic" → gave up | No call/topic ID distinction in prompt or tool descriptions; error gave no hint | Prompt + tool descriptions; the error now names the call's topics and suggests `search_funding_calls` | Groq replay: `search_funding_calls`, 5 May 2026, p. 31 ✔ |
| dat-04 (same for HORIZON-CL5-2027-02) | Same | Same | Same; then `field_pages` (page per field) because the first replay cited p. 38 instead of p. 39 | Groq replay: 3 Dec 2026, **p. 39** ✔ |
| dat-06 budget of D4-01 | Correct 15.75 M EUR, cited as JSON keys, no page | Citation format not imposed; no code check | Required `(topic_id, p. N)`; code warning; 【】 markers normalized | Groq replay: `(…, p. 191)` ✔ |

These replays are single targeted runs (6 + 2 Groq calls). **The full 24-question benchmark has not been
re-run since the fixes**, so 21/24 describes the system *before* them.

## 4. Limitations

- Retrieval: entity filter tuned on the evaluation set (held-out check by the same annotator); out-of-corpus questions are
  not rejected by retrieval; MiniLM is English-centric.
- Agent: single benchmark run, temperature 0 but not strictly deterministic; the confidence level is a
  rule over evidence checks, not a calibrated probability; a cited page is checked against the topic's
  evidence pages, not against the exact field.
- Dataset: one annotator, 65 questions (+ 37 held-out), 4 catalog topics. The agent expectations of
  dat-10, dat-11 and mul-03 were updated on 2026-11-17 (they now expect 10, 5.25 and 2027-05-05 + 5.25
  instead of a refusal, since the per-project contribution is extracted). Rescoring the 2026-11-16 run
  with them gives 18/24: those three refusals were right then and are wrong now.
- Catalog: 4 hand-selected topics from one PDF; multi-stage deadlines are left null.

## 5. Perspectives

1. Second annotator for a truly independent held-out set (paraphrased, fewer named IDs).
2. Re-run the agent benchmark (≈ 48-72 Groq calls) with the fixes and updated expectations.
3. Out-of-corpus detection combining lexical coverage of rare query terms with the vector gate.
4. Extend the catalog extractor to all Cluster 5 topics and to multi-stage calls.
5. Field-level citation checks (map each cited fact to its evidence field).
