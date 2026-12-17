# GrantPilot AI — Phase 4 : benchmark final et validation (2026-11-24)

Toutes les valeurs ci-dessous proviennent de fichiers de `eval/results/phase4/` produits par les commandes
de la section 10. Aucun résultat n'a été modifié à la main. Les anciens résultats (`eval/results/*.json`)
ne sont pas écrasés. **Aucun appel Groq n'a été effectué pendant cette phase.**

Légende utilisée partout :
- **[MESURÉ]** : exécuté sur le vrai système, avec les vraies données ;
- **[MESURÉ-ANCIEN]** : réponses Groq réelles du 2026-11-16, re-notées sans nouvel appel ;
- **[SIMULÉ]** : modèle scripté à la place de Groq. Ces chiffres valident la technique, jamais la qualité du modèle ;
- **[NON MESURÉ]** : nécessite Groq, en attente d'autorisation ;
- **[REVUE ASSISTANT]** : relecture faite par l'assistant (Claude). **Ce n'est pas une revue humaine** ;
  aucune revue humaine n'a encore été réalisée (`agent_review.csv` : 0 ligne remplie sur 24).

---

## 1. Audit des jeux d'évaluation

| Jeu | Fichier | Questions | Rôle | Statut |
|---|---|---|---|---|
| Principal | `eval/questions.jsonl` (sha256 `bd9f495737a33540`) | 65 (58 avec réponse, 7 sans réponse) | développement : l'analyse d'erreurs qui a conçu le filtre d'entités a été faite dessus | **vu pendant le développement** |
| Réservé | `eval/heldout_questions.jsonl` (`5908f347cb22eb73`) | 37 (32 + 5) | écrit après le gel du design hybride ; chaque mode lancé une fois | **jamais utilisé pour régler quoi que ce soit** |
| Agent (ancien) | sous-ensemble du principal (champ `agent`) | 24 | benchmark agent du 2026-11-16 | réponses Groq conservées |
| Agent v2 (nouveau) | `eval/agent_questions_v2.jsonl` | 26 | profils d'éligibilité (7), documents (7), questions ambiguës ou multi-informations (3), hors corpus (9) | **écrit avant tout appel, non exécuté** |

Vérifications effectuées :
- **Preuves verbatim** [MESURÉ] : les 3 jeux passent `benchmark resolve` / `check_resolution`. Chaque preuve
  est contenue mot pour mot dans un chunk indexé de la page indiquée, y compris les 26 nouvelles questions.
  Les jeux et l'index Qdrant sont alignés : aucune dérive.
- **Couverture des 4 topics** (jeu principal ; les nombres se recouvrent car une question peut viser 2 topics) :
  D4-01 = 10, D4-03 = 4, D3-24 = 8, D4-06 = 8 ; 29 questions portent sur les règles générales.
  Le jeu réservé ne contient **aucune** question sur les 4 topics du catalogue : ses pages ont été tirées
  au hasard en excluant celles du jeu principal.
- **Formulations proches des preuves** (limite connue, déjà notée dans EVALUATION.md) : les questions du jeu
  réservé sans identifiant ont été écrites en lisant la page. La recherche dense y atteint donc R@5 = 1.000,
  ce qui est optimiste. Je n'ai rien supprimé ni reformulé.
- **Questions sans réponse** : vérifiées par recherche de mots-clés dans les 3 PDF (méthode d'origine).
  Elles n'ont pas été re-vérifiées par un second annotateur.

## 2. Environnement [MESURÉ]

| Vérification | Résultat |
|---|---|
| Qdrant | Docker Desktop était arrêté. Je l'ai démarré, puis `docker compose up -d` : collection `grantpilot_minilm_v1` présente |
| URL | `QDRANT_URL=http://127.0.0.1:6333` (`.env`) |
| 4 topics | `/api/calls` → `count: 4` ; les 4 fiches répondent 200 ; un identifiant d'appel renvoie 404 avec un message explicite |
| Session MCP | `mcp: ready` 4,5 s après le lancement ; warm-up MiniLM + BM25 + requête Qdrant terminé en **15,3 s**, **une seule fois** |
| Endpoints | `/health`, `/calls` (avec filtres), `/calls/{id}`, `/calls/compare`, `/eligibility/countries`, `/calls/{id}/eligibility`, `/calls/{id}/documents` → 200. Corps invalide → 422. Question vide sur `/ask` → 422 |
| Frontend | servi par `grantpilot.serve` : `/`, `/explorer/<topic>`, `/assistant` → 200 |
| `/ask` réel | **[NON MESURÉ]** : appelerait Groq |

Remarque : `/health` affiche `ready` dès que la session est ouverte, **avant** la fin du warm-up (15 s).
Le README dit encore que « `/ask` lance le serveur MCP par question », ce qui est obsolète (à corriger en phase documentation).

## 3. Retrieval [MESURÉ]

Pertinence : un chunk est pertinent s'il contient la preuve verbatim de la question. Les questions sans réponse
sont exclues des moyennes. P@5 a k = 5 au dénominateur : avec 1 ou 2 chunks pertinents par question,
son maximum réaliste est d'environ 0,2 à 0,4. Graphiques : `charts.html` ; données : `retrieval_summary.csv`.

### 3.1 Global

| Méthode | Jeu | R@1 | R@3 | R@5 | P@5 | MRR |
|---|---|---|---|---|---|---|
| Dense (MiniLM) | principal (58) | 0.147 | 0.267 | 0.353 | 0.076 | 0.232 |
| **BM25 seul** | principal | **0.578** | **0.741** | **0.776** | 0.183 | **0.689** |
| Hybride RRF | principal | 0.250 | 0.397 | 0.466 | 0.100 | 0.341 |
| Hybride + filtre d'ID (production) | principal | 0.440 | 0.655 | 0.767 | 0.183 | 0.607 |
| Dense | réservé (32) | 0.219 | 0.312 | 0.438 | 0.087 | 0.297 |
| **BM25 seul** | réservé | 0.531 | 0.750 | 0.891 | 0.194 | 0.671 |
| Hybride RRF | réservé | 0.422 | 0.578 | 0.641 | 0.144 | 0.524 |
| Hybride + filtre d'ID | réservé | **0.531** | **0.875** | **0.906** | **0.212** | **0.715** |

- Reproductibilité : les modes dense, hybride RRF et hybride redonnent **exactement** les résumés enregistrés précédemment.
- **Constat principal (nouveau)** : BM25 seul n'avait jamais été mesuré. Sur le jeu principal, il **dépasse**
  l'hybride de production (MRR 0.689 contre 0.607 ; R@1 0.578 contre 0.440). Sur le jeu réservé, l'hybride
  reste légèrement devant (MRR 0.715 contre 0.671 ; R@3 0.875 contre 0.750).
  Avec ces effectifs (58 et 32 questions), il n'y a pas de vainqueur net entre BM25 et l'hybride, mais
  **les vecteurs MiniLM apportent peu sur ce corpus**. Les pondérations n'ont pas été modifiées :
  cette mesure sert de référence pour une éventuelle décision.
- « Hybride avec filtres » = mode `hybrid` (filtre sur les identifiants de topic ou d'appel cités dans la question).
  Il n'existe pas d'autre filtre de recherche dans le projet.

### 3.2 Par topic (jeu principal, hybride de production ; effectifs faibles : 4 à 10 questions)

| Topic | n | R@1 | R@5 | MRR | Dense R@5 | BM25 R@5 |
|---|---|---|---|---|---|---|
| D4-01 | 10 | 0.450 | 0.600 | 0.545 | 0.100 | 0.550 |
| D4-03 | 4 | 0.625 | 0.875 | 0.800 | 0.000 | 0.875 |
| D3-24 | 8 | 0.188 | 0.500 | 0.406 | 0.000 | 0.563 |
| D4-06 | 8 | 0.438 | 0.813 | 0.629 | 0.000 | 0.813 |
| Règles générales (sans topic) | 29 | 0.466 | 0.862 | 0.639 | 0.672 | 0.862 |

La recherche dense est quasiment aveugle aux questions propres à un topic. D3-24 est le topic le plus difficile :
ses dates et budgets se trouvent dans des tableaux de présentation des appels.

### 3.3 Latence (une requête après l'autre, une machine Windows 11, Qdrant local)

| Méthode | 1ʳᵉ requête (ms) | p50 suivantes | p95 suivantes |
|---|---|---|---|
| Dense | 152.5 | 21.6 | 41.3 |
| BM25 | 5.5 | 6.0 | 9.4 |
| Hybride RRF | 41.1 | 29.4 | 42.5 |
| Hybride + filtre | 37.4 | 37.7 | 61.2 |

Ce que couvrent ces temps : uniquement l'appel de classement. Il inclut l'encodage MiniLM de la requête et la
requête HTTP vers Qdrant (dense et hybrides), ainsi que le score BM25 en mémoire (BM25 et hybrides).
Il **exclut** le chargement de MiniLM et la construction de l'index BM25, faits une seule fois avant.
La 1ʳᵉ requête dense inclut la première inférence du modèle.
Le jeu réservé donne des valeurs du même ordre (voir CSV). Une seule exécution par mode : p95 sur 64 et 36 requêtes.

Bout en bout via l'API, avec un modèle scripté (`perf/ask_persistent_session.json`) **[SIMULÉ pour le modèle seulement]** :
- session MCP prête en 1,4 s, puis warm-up de 13,0 s ;
- `/ask` (hors génération Groq) : **53 à 103 ms** sur 10 requêtes ;
- `search_documents` via MCP : 35 à 64 ms.

Routes du catalogue : 6 à 8 ms via `127.0.0.1`. Via `localhost`, le client ajoute environ 200 ms
(résolution IPv6 puis IPv4 sous Windows, déjà documentée dans `eval/results/perf`).

## 4. Questions hors documents

### 4.1 Filtre de retrieval [MESURÉ]
Au seuil a priori (cosinus 0,25), **0/12** question hors corpus est filtrée (7 du jeu principal + 5 du jeu réservé).
C'est le chiffre « 0/12 » de l'audit précédent. Il ne mesure **que** le filtre de recherche, pas l'agent.
`search_documents` renvoie donc toujours des passages, et c'est le modèle qui doit refuser.

### 4.2 Mécanisme de refus : **non modifié**, et pourquoi
Analyse faite **uniquement sur le jeu de développement** (7 questions sans réponse du jeu principal).
Le jeu réservé n'a pas été regardé pour cela.
- Couverture lexicale (termes de la question absents du corpus) : elle repérerait 5 questions sur 7
  (`hourly`, `erasmus`, `email`, `won`, identifiant inconnu). Mais elle rejetterait aussi la question
  avec réponse `mul-07` (mot « belong »), et elle manque `una-02` et `una-04`, dont tous les mots sont présents dans le corpus.
- Cosinus : moyenne 0,533 (sans réponse) contre 0,662 (avec réponse). Les deux distributions se chevauchent
  (voir la courbe dans EVALUATION.md).

Conclusion : aucune règle de retrieval simple ne sépare ces cas sans surapprentissage sur 7 exemples.
Le refus doit être mesuré **au niveau de l'agent**, ce qui nécessite Groq.

### 4.3 Agent [MESURÉ-ANCIEN + NON MESURÉ]
- Run du 2026-11-16, 3 questions de refus de l'ancien sous-ensemble : **3/3 refus corrects**
  (heuristique confirmée par ma relecture), 0 réponse inventée.
- Les 12 questions hors corpus (dont 9 copiées mot pour mot dans `oot-01` à `oot-09`) et 3 questions
  ambiguës ou partielles (`amb-01` à `amb-03`) sont prêtes **[NON MESURÉ]**. Elles mesureront refus corrects,
  réponses injustifiées et réponses incertaines.

## 5. Agent

### 5.1 Notation stricte des citations (ajoutée à la notation seulement, système inchangé)
Le contrôle intégré à l'agent (`check_citations`) accepte **n'importe quelle page des preuves du topic**.
Le benchmark ajoute maintenant :
- `refs_exist` : le document ou le topic cité existe, et la page est ≤ au nombre de pages du PDF ;
- `pages_exact` : les pages citées sont **exactement** celles de la preuve de la question (toutes si
  `match: all`, au moins une si `any`). Une autre page du même topic = faux ;
- `quotes_verified` : un texte cité entre guillemets (20 caractères ou plus) doit se trouver sur la page citée ;
- `eligibility_claim` : n'est pas encore automatisé dans `agent_eval`. Il l'est dans l'évaluation de conformité (§6).

Testé : `test_strict_citations_reject_another_page_of_the_same_topic_and_unknown_pages`.

### 5.2 Avant/après de la notation, mêmes réponses [MESURÉ-ANCIEN]

| Métrique (24 questions, gpt-oss-20b, 2026-11-16) | Notation R1-R4 | + notation stricte |
|---|---|---|
| Questions réussies | 18/24 | **16/24** |
| Choix d'outil | 0.917 | 0.917 |
| Succès des appels MCP | 0.875 (3 erreurs sur 35) | 0.875 |
| Citation présente (ID + page) | 0.857 (n = 21) | 0.857 |
| Pages dans les pages des outils (ancien contrôle) | 1.000 (n = 18) | 1.000 |
| **Pages exactes (strict)** | — | **0.833 (15/18)** |
| Valeurs exactes | 0.722 (n = 18) | 0.722 |
| Refus correct | 1.000 (n = 3) | 1.000 |
| `refs_exist` / citations vérifiées | — | non mesurable : les réponses de 2026-11-16 précèdent le format `(ref, p. N)` |

- 18/24 au lieu de 21/24 : les attentes de dat-10, dat-11 et mul-03 ont été mises à jour le 2026-11-17,
  quand le catalogue a commencé à extraire la contribution par projet. À la date du run, ces réponses
  (« non trouvé ») étaient **fidèles**. C'est un effet du changement de jeu de données, pas une erreur de l'agent.
- Échecs stricts propres : eli-09 et eli-10 citent aussi p. 190, en plus de la page de la preuve.
  Dans eli-09, la p. 190 appuie une **seconde** affirmation correcte (restriction sur les entités établies en Chine).
  La règle stricte est donc conservatrice : elle peut pénaliser une citation supplémentaire légitime.

### 5.3 Relecture d'un échantillon (6 réponses) [REVUE ASSISTANT, pas humaine]

| ID | Constat |
|---|---|
| eli-09 | Fidèle ; formulation maladroite (« regardless of their country of establishment ») |
| tec-01 | TRL 4-5, p. 191 correct ; source étiquetée à tort « General Annex B » (il s'agit de la page du topic) |
| dat-10, dat-11, mul-03 | Absence signalée correctement à la date du run ; aucune valeur inventée |
| una-04 | Refus correct ; mais le topic est appelé « Call ID », et il utilise le marqueur interdit 【source_pages】 |

Une revue humaine reste à faire : `agent_review.csv` (24 lignes) et le futur CSV du run v2.

### 5.4 Nouvelle évaluation (50 questions) [NON MESURÉ]
24 anciennes + 26 nouvelles. Couverture : appels, éligibilité sur profil (`check_eligibility`), documents
(`list_required_documents`), questions nécessitant un outil MCP, hors corpus, multi-informations.
Détails et coût en §7.

## 6. Fonctionnalités métier [MESURÉ] — `compliance/compliance_report.md`

Attentes écrites à partir des General Annexes et des textes des topics (`eval/compliance_eval.py`).
Limite : je les ai rédigées après avoir lu le code. Ce sont des contrôles de cohérence avec les règles,
pas une validation indépendante.

### 6.1 Éligibilité (9 profils × 4 topics = 36 cas)

| Type de profil | Cas | Statut global conforme |
|---|---|---|
| satisfaisant | 4 | 4 |
| non satisfaisant (Russie, consortium de 2 pays, université sans plan d'égalité femmes-hommes) | 12 | 12 |
| incomplet (vide, pays seul) | 8 | 8 |
| ambigu (Ukraine, pays non listé, type d'organisation « other ») | 12 | 12 |

- Critères ciblés : **72/72** conformes.
- Contrôle par la Chine : critère présent **uniquement** pour D3-24 et D4-06, dont le texte le prévoit (4/4).
  Il n'est pas inventé pour les autres topics.
- Preuves vérifiées sur leur page : **402/402** ; aucun critère sans preuve.
- **0** affirmation positive « eligible » ; avertissement français exact dans les 36 résultats.
  Les 4 cas SATISFIED indiquent « This does not establish eligibility » et listent les conditions non évaluées.
- Preuves absentes (PDF indisponibles) : tous les critères passent INDETERMINATE, tous les documents UNDETERMINED.
- Bonne citation sur la mauvaise page (plan d'égalité p. 18 au lieu de p. 17) : critère INDETERMINATE, `verified=false`.
- **Problème relevé** : « non applicable » est rendu par **SATISFIED**. Exemples : plan d'égalité pour une
  PME russe, Copernicus sans données satellite. Ce n'est pas faux au sens de la règle, mais c'est trompeur.
  Un statut NOT_APPLICABLE serait plus honnête. Non corrigé pendant cette phase.

### 6.2 Documents à préparer (4 topics, 32 contrôles) : **32/32**

| Topic | Lump sum | Limite Partie B | Obligatoires | Conditionnels | Facultatifs | Non déterminés |
|---|---|---|---|---|---|---|
| D4-01 | oui | 45 | 7 | 2 | 1 (JRC) | 1 |
| D4-03 | oui | 45 | 7 | 2 | 0 | 1 |
| D3-24 | non | 40 | 6 | 2 | 0 | 1 |
| D4-06 | oui | 45 | 7 | 2 | 0 | 1 |

Contrôles :
- le nombre de pages affiché figure dans une citation vérifiée ;
- le tableau budgétaire apparaît si et seulement si le topic est en lump sum ;
- le JRC apparaît si et seulement si le texte du topic le mentionne ;
- chaque document a une preuve, et toutes les preuves sont vérifiées ;
- chaque document OBLIGATOIRE s'appuie sur une citation contenant un terme d'obligation (must, will have to,
  will be asked, required) : une simple mention n'est jamais promue en obligation ;
- la liste des annexes obligatoires est signalée comme absente des documents.

## 7. Plan Groq — **en attente d'autorisation**

| Élément | Valeur |
|---|---|
| Commande | `python -m grantpilot.benchmark agent --confirm --out eval/results/phase4/agent_run_<date>` puis la même commande avec `--dataset eval/agent_questions_v2.jsonl --out eval/results/phase4/agent_v2_run_<date>` |
| Questions | 24 (sous-ensemble agent de `questions.jsonl`) + 26 (`agent_questions_v2.jsonl`) = **50** |
| Requêtes chat | environ **100 à 160** (2 à 3 par question ; plus pour les questions multi-outils). Ancien run : 59 appels pour 24 questions |
| Tokens estimés | environ 0,6 à 1,0 M en entrée (prompt + schémas des outils + résultats, dont les réponses d'éligibilité et de documents qui sont volumineuses), environ 0,1 à 0,2 M en sortie (gpt-oss compte son raisonnement en sortie) |
| Coût estimé | **≈ 0,10 à 0,20 USD** aux tarifs publiés pour `openai/gpt-oss-20b` (0,075/0,30 USD par M de tokens selon les pages récentes ; 0,10/0,50 au lancement). À confirmer sur groq.com/pricing. Sur l'offre gratuite, les limites de débit peuvent ralentir le run, voire provoquer des erreurs 429 enregistrées comme `run_error` |
| Mesures obtenues | exactitude des réponses, choix et succès des outils MCP, pages exactes, existence des références, vérification des extraits, refus sur les 12 questions hors corpus et les questions ambiguës, statuts d'éligibilité rapportés, absence d'affirmation d'éligibilité (revue), et première mesure **après** les corrections dat-02, dat-04 et dat-06 |
| Ensuite | revue humaine du CSV produit (fidélité, complétude, absence d'affirmation d'éligibilité) |

## 8. Non-régression [MESURÉ]

| Contrôle | Résultat |
|---|---|
| pytest | **191 réussis, 2 ignorés** (intégrations Docker/MiniLM réelles, activées par `GRANTPILOT_MODEL_TEST=1` / `GRANTPILOT_SERVER_TEST=1`) |
| Ruff | aucune erreur |
| Vitest | 5/5 |
| `npm run build` / oxlint | OK / 0 avertissement |
| `npm ci` dans une copie propre | OK, 0 vulnérabilité ; tests, build et lint OK dans la copie |
| Démarrage officiel | `docker compose up -d` → `cd frontend; npm run build` → `python -m grantpilot.serve` : tous les endpoints listés en §2 répondent |
| Persistance MCP | warm-up journalisé une seule fois ; `/ask` à 53-103 ms après le warm-up (pas de rechargement de 13 s) ; `test_session` vérifie `session.starts == 1` |

## 9. Problèmes restants et limites scientifiques

1. **Un seul annotateur** pour les 128 questions ; aucun accord inter-annotateurs.
2. Le jeu principal a servi à concevoir le filtre d'entités : ses chiffres `hybrid` sont optimistes.
   Le jeu réservé ne contient aucune question sur les 4 topics du catalogue.
3. Petits effectifs : par topic n = 4 à 10 ; jeu réservé n = 32 ; écarts de quelques points non significatifs.
   Aucun intervalle de confiance n'a été calculé.
4. Le refus hors corpus n'est garanti par aucun mécanisme de code ; il repose sur le modèle. **Non mesuré** depuis les corrections.
5. Le benchmark agent complet n'a pas été relancé depuis les corrections de dat-02, dat-04 et dat-06 :
   les chiffres agent décrivent le système d'avant.
6. Le contrôle de citation du **système** (`check_citations`) reste au niveau du topic. Seule la notation du benchmark est stricte.
7. Éligibilité : « non applicable » est affiché comme SATISFIED (§6.1) ; attentes rédigées par l'auteur du code.
8. `/health` indique `ready` avant la fin du warm-up ; README partiellement obsolète sur `/ask`.
9. Latences : une seule machine, une exécution, Qdrant local ; aucune mesure de charge concurrente.
10. BM25 seul ≥ hybride sur le jeu principal : la valeur ajoutée des vecteurs n'est pas démontrée sur ce corpus.

## 10. Reproduire

```powershell
docker compose up -d
$env:HF_HUB_OFFLINE = "1"   # MiniLM déjà en cache
foreach ($m in "vector","bm25","hybrid-rrf","hybrid") {
  .\.venv\Scripts\python.exe -m grantpilot.benchmark retrieval --mode $m --out eval/results/phase4/retrieval_main
  .\.venv\Scripts\python.exe -m grantpilot.benchmark retrieval --mode $m --dataset eval/heldout_questions.jsonl --out eval/results/phase4/retrieval_heldout
}
.\.venv\Scripts\python.exe eval/compliance_eval.py --out eval/results/phase4/compliance
New-Item -ItemType Directory -Force eval/results/phase4/agent_rescore_2026-11-16
Copy-Item eval/results/agent_results.json eval/results/phase4/agent_rescore_2026-11-16/
.\.venv\Scripts\python.exe -m grantpilot.benchmark rescore --out eval/results/phase4/agent_rescore_2026-11-16
.\.venv\Scripts\python.exe eval/perf_mcp_session.py --mode after --requests 10 --out eval/results/phase4/perf/ask_persistent_session.json
.\.venv\Scripts\python.exe eval/phase4_charts.py
.\.venv\Scripts\python.exe -m grantpilot.benchmark validate --dataset eval/agent_questions_v2.jsonl
.\.venv\Scripts\python.exe -m pytest -q; .\.venv\Scripts\python.exe -m ruff check .
cd frontend; npm ci; npm test; npm run build; npm run lint
```

## Fichiers produits

- `retrieval_main/`, `retrieval_heldout/` : 4 modes × (JSON brut + rapport Markdown)
- `retrieval_summary.csv`, `charts.html`
- `compliance/compliance_results.json`, `compliance/compliance_report.md`
- `agent_rescore_2026-11-16/` : copie brute + re-notation stricte + rapport
- `perf/ask_persistent_session.json`
- `eval/agent_questions_v2.jsonl` (26 questions, preuves résolues)
