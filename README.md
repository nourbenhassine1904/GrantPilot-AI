# GrantPilot AI — Agentic Funding Opportunity & Compliance Intelligence

Python 3.12 : PDF → PyMuPDF → chunks LangChain → MiniLM local (CPU, 384 dimensions)
→ Qdrant → recherche hybride (BM25 + vecteurs) → réponse sourcée par Groq via une chaîne LangChain.

## Soutenance du 18 décembre 2026

[Livrables et ordre de lecture](deliverables/INDEX.md) · [Rapport](docs/FINAL_REPORT.md) · [Revue IA](docs/review/AI_REVIEW_SUMMARY.md) · [Bilan de livraison](docs/FINAL_VALIDATION.md)

Le parcours local est prêt avec réserves. Les deux passes de la même IA concernent neuf textes historiques. Aucune validation humaine indépendante ou nouvelle mesure de qualité après correction n’est revendiquée.

Commencer par le [guide hors ligne](docs/DEMO_GUIDE.md). Il utilise les trois PDF, le catalogue,
MiniLM et la collection déjà présents sur le poste. Une copie Git seule ne contient pas ces données.
Le client [demo_offline.py](eval/demo_offline.py) exécute les six outils MCP et le graphe avec
deux tours de modèle enregistrés. La génération en direct reste désactivée pour cette démonstration.

[Rapport](docs/FINAL_REPORT.md) · [Plan à quatre voix](docs/PRESENTATION_PLAN.md) ·
[Architecture](docs/ARCHITECTURE.md) · [Évaluation et revue](docs/EVALUATION.md) ·
[Validation, intégrité et préparation Git](docs/FINAL_VALIDATION.md)

Le 17 décembre, le classement hybride a obtenu un Recall@5 de 0,8103 sur 58 questions
avec preuve et de 0,9062 sur 32 questions réservées avec preuve. La campagne Groq historique a
produit 9 réponses sur 15, dont 7 réussites automatiques et 4 strictes. Ces résultats précèdent
les dernières corrections. La fidélité reste à évaluer par deux lectrices indépendantes par réponse.

> Qdrant : utiliser `QDRANT_URL=http://127.0.0.1:6333`. Sous Windows, `localhost` tente d'abord
> IPv6 alors que Qdrant n'écoute qu'en IPv4 (`compose.yaml`) : environ 2 s perdues par requête.

Les pages restent séparées. `page` est le numéro physique du PDF, à partir de **1**,
pas le numéro imprimé dans le document. Chaque chunk conserve `filename`, `source`
(chemin relatif à `--data-dir`), `page`, `start_index`, `chunk_index` et un UUID stable.
Le découpage respecte paragraphes et phrases lorsque possible, avec un budget de
220 tokens MiniLM et un chevauchement cible de 32 tokens, sous la limite du modèle.

## Lancement sur le poste préparé

Trois modes, choisis explicitement au lancement. Aucun mode ne bascule seul vers un autre fournisseur.

| Mode | Commande | Génération | Coût |
|---|---|---|---|
| **Replay** (défaut) | `-Mode Replay` | réponses du modèle enregistrées (Groq `openai/gpt-oss-20b`, 17/12/2026) ; outils MCP, LangGraph et vérifications exécutés à chaque fois | 0 |
| **Ollama Local** | `-Mode Ollama` | `qwen3:4b-instruct` sur ce poste, mêmes outils MCP et même graphe | 0 (local) |
| **Groq Live** | `-Mode Groq` | `openai/gpt-oss-20b` via Groq, clé lue dans `.env` | offre gratuite uniquement ; un 429 est affiché, jamais contourné |

```powershell
Set-Location C:\GrantPilot-AI
docker compose up -d --no-recreate --pull never qdrant
powershell.exe -NoProfile -File .\deliverables\Start-GrantPilot.ps1 -Mode Replay -Port 18210
# ou : -Mode Ollama   (Ollama démarré, modèle installé : ollama pull qwen3:4b-instruct)
# ou : -Mode Groq     (GROQ_API_KEY renseignée dans .env, offre gratuite confirmée)
```

Le lanceur vérifie les fichiers, la collection Qdrant (`grantpilot_minilm_final_v1` ou `grantpilot_minilm_v1`, 1 450 × 384, Cosine), et pour Ollama la présence du modèle. Attendre `catalog=True` et `mcp=ready` (environ 40–70 s) :

```powershell
Invoke-RestMethod http://127.0.0.1:18210/api/health
```

Ouvrir [AI Assistant](http://127.0.0.1:18210/assistant). Le bandeau indique le mode actif. Les **scénarios Replay** (9 questions enregistrées) sont disponibles dans tous les modes : chaque réponse rejouée est étiquetée « recorded model answer · MCP tools and checks run now · not a live generation ». En mode Replay, la zone de saisie est remplacée par les commandes d'activation d'un mode live.

Vérification terminal optionnelle (serveur déjà démarré) : `powershell.exe -NoProfile -File .\deliverables\Start-GrantPilot.ps1 -Replay -Port 18210`. `-Live` reste accepté et équivaut à `-Mode Ollama`.

Ollama sur le poste de test (i5-10300H, 16 Go, GTX 1650 4 Go) : 60–90 s par question, modèle réparti 78 % GPU / 22 % CPU. Fermer les applications lourdes avant la démonstration. Ctrl+C arrête le serveur ; laisser Qdrant actif. Si le port est occupé, choisir un port libre.

[Sauvegardes et restauration sans ingestion](docs/RESTORATION.md) · [Procès-verbal final](docs/FINAL_VALIDATION.md)

## Exécution sous PowerShell

Après récupération de la version comprenant les changements de Phase 2, ouvrir un nouveau PowerShell à la racine. Versions testées avec Docker Desktop en mode Linux, Python 3.12.3, Node 22.12.0 et npm 10.9.0.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
docker compose up -d
docker compose ps
Invoke-RestMethod http://127.0.0.1:6333/readyz
```

Pour reproduire les mesures, placer directement dans `data/raw/` les trois originaux
`general_intro.pdf`, `general_annexes.pdf` et `cluster5.pdf` fournis par l'équipe hors Git.
Comparer leurs SHA-256 au manifeste avant l'ingestion. Les PDF, le cache MiniLM, le volume
Qdrant et SQLite ne sont pas inclus dans le clone. Utiliser un nom de collection libre sur
le serveur local. Si le nom existe, choisir un autre nom dans la commande et dans le fichier
local `.env`. Ne pas réingérer dans une collection existante pour cette procédure.

```powershell
Get-FileHash data/raw/*.pdf -Algorithm SHA256
$env:QDRANT_URL = 'http://127.0.0.1:6333'
$env:QDRANT_COLLECTION = 'grantpilot_minilm_final_v1'
if ((Invoke-RestMethod "$env:QDRANT_URL/collections/$env:QDRANT_COLLECTION/exists").result.exists) { throw "Nom déjà utilisé" }
.\.venv\Scripts\python.exe -m grantpilot ingest --data-dir data/raw
if ($LASTEXITCODE) { throw "Ingestion interrompue" }
.\.venv\Scripts\python.exe eval/verify_corpus.py
if ($LASTEXITCODE) { throw "Corpus non validé" }
.\.venv\Scripts\python.exe -m grantpilot catalog import
.\.venv\Scripts\python.exe -m grantpilot search "Quels organismes peuvent déposer un dossier ?" -k 5
```

Ces commandes fonctionnent **sans clé Groq**. Le premier usage télécharge
`sentence-transformers/all-MiniLM-L6-v2` depuis Hugging Face ; les embeddings sont
ensuite calculés localement. Le cache configuré dans `.env` reste dans `.cache/`.

Vérifier les chiffres et empreintes affichés avant de servir le corpus. Les variables du processus
priment sur `.env`. En cas de retour arrière sur le poste d'origine, définir
`$env:QDRANT_COLLECTION = 'grantpilot_minilm_v1'` et redémarrer le serveur pour reconstruire
le cache BM25. Pour persister ce choix, remplacer uniquement la ligne `QDRANT_COLLECTION`
dans `.env` et rouvrir PowerShell. L'ancien index ne couvre que l'introduction.

Pour les réponses, après autorisation, renseigner `GROQ_API_KEY` dans `.env` :

```powershell
notepad .env
.\.venv\Scripts\python.exe -m grantpilot ask "Quels organismes peuvent déposer un dossier ?" -k 5
```

`grantpilot` est aussi disponible comme commande après installation. Les paramètres
Qdrant et le modèle Groq sont dans `.env.example`. Le seuil cosinus, configurable
avec `--score-threshold 0.25`, est un filtre de similarité, **pas une probabilité de
pertinence**. Sans résultat, `ask` signale le manque de preuves sans appeler Groq.
Les erreurs produisent un code de sortie non nul. `search` affiche les chunks,
scores et métadonnées en JSON.

## Citations et limites

Groq peut reformuler les informations, avec un identifiant de chunk retrouvé et,
facultativement, une citation directe. Les reformulations sont identifiées comme
telles et accompagnées du passage source. Le code construit les références à partir
des métadonnées retrouvées, sans accepter de document ou de page inventé par Groq.
Format : `"extrait exact" [3] ["sous-dossier/document.pdf", p. 7]`.

Une citation directe doit correspondre au chunk référencé. Seules les différences
de blancs dues à la mise en page (sauts de ligne, espaces, tabulations) sont tolérées
pour localiser l'extrait ; le texte affiché est ensuite repris **exactement du chunk
original**, avec ses blancs. Aucun changement de mot ou de ponctuation n'est accepté.
Sans citation directe, le passage source complet est affiché. Si une citation est
altérée, elle est rejetée avec sa reformulation associée ; seul le passage original
du chunk référencé est affiché, avec un avertissement. Aucune correction de mots,
de ponctuation ou d'appels de note n'est effectuée. Une référence inconnue, une
métadonnée invalide ou une sortie structurée illisible provoque une abstention
explicite, sans afficher les affirmations de cette réponse.
Le manque de preuves complet ou partiel est également indiqué.

Cette vérification garantit la provenance textuelle des extraits, pas la justesse
sémantique d'une reformulation, la pertinence de la sélection, son exhaustivité ou
l'exactitude juridique du PDF. Relire le contexte,
les exclusions et les contradictions dans les documents d'origine. MiniLM est
principalement anglophone : la qualité sur les PDF/questions en français reste à
vérifier. Aucun OCR : les pages sans texte sont signalées, sans renumérotation ;
les PDF illisibles, entièrement scannés ou protégés sont refusés. Les tableaux et
mises en page complexes nécessitent une vérification manuelle.

La réingestion remplace les anciens chunks des fichiers traités, sans doublons,
après l'envoi réussi des nouveaux chunks. Utiliser un même `--data-dir` pour une
collection donnée. La suppression d'un PDF du dossier ne supprime pas ses anciens
chunks : pour reconstruire un corpus, choisir un nouveau `QDRANT_COLLECTION`.
L'ingestion n'est pas transactionnelle et doit être exécutée sans recherche
concurrente. En cas d'interruption, relancer l'ingestion avant d'interroger.

Qdrant écoute uniquement sur `127.0.0.1:6333` et persiste dans un volume Docker
nommé. Les commandes de génération (`ask`, agent, client avec `--ask`, benchmarks live)
et la route `/ask` peuvent transmettre questions, schémas et preuves à Groq.
Les exemples de génération ci-dessous sont réservés à une session ultérieure autorisée.

## Catalogue des appels (SQLite)

Le catalogue structure les topics de financement d'un programme de travail Horizon Europe :
`call_id`, titre, programme, domaine (titre de la *Destination*), type d'action, ouverture,
date limite, budget indicatif, exigences, document et pages sources. Chaque valeur est liée
à une citation exacte du PDF avec sa page physique (`evidence_quotes`), revérifiée à l'import ;
une information introuvable reste `null` (ou liste vide), rien n'est déduit de l'identifiant.
`indicative_budget` est le **budget indicatif total du topic, en millions d'EUR** (pas la
contribution par projet). Aucun appel à Qdrant, au modèle ou à Groq.

```powershell
.\.venv\Scripts\python.exe -m grantpilot catalog import            # 4 topics vérifiés de cluster5.pdf
.\.venv\Scripts\python.exe -m grantpilot catalog import --topic HORIZON-CL5-2027-05-D4-06 --pdf data/raw/cluster5.pdf
.\.venv\Scripts\python.exe -m grantpilot catalog list
.\.venv\Scripts\python.exe -m grantpilot catalog show HORIZON-CL5-2026-09-D4-01
.\.venv\Scripts\python.exe -m grantpilot catalog search smart --action-type research --deadline-to 2026-12-31
.\.venv\Scripts\python.exe -m grantpilot catalog compare HORIZON-CL5-2026-09-D4-01 HORIZON-CL5-2027-05-D4-06
```

L'import est idempotent (mise à jour par `topic_id`). La base est `data/processed/catalog.db`
(modifiable avec `--db`), ignorée par Git. Un topic inconnu donne
`Error (ValueError): Unknown topic in catalog: ...` et un code de sortie 1. Pour rediriger la
sortie JSON sous Windows, définir `$env:PYTHONIOENCODING = "utf-8"`.

**PDF sources** : `data/raw/*` est ignoré par Git, les PDF ne sont donc pas dans le dépôt.
Télécharger le programme de travail Horizon Europe 2026-2027 depuis le Funding & Tenders
Portal de la Commission européenne (documents de référence Horizon Europe) et enregistrer
dans `data/raw/` : `general_intro.pdf` (introduction générale), `general_annexes.pdf`
(annexes générales) et `cluster5.pdf` (partie 8, *Climate, Energy and Mobility*). Les tests
sur les documents réels (`tests/test_catalog.py`) sont ignorés automatiquement si
`data/raw/cluster5.pdf` est absent ; les autres tests n'en ont pas besoin.

## Outils MCP (Model Context Protocol)

`src/grantpilot/mcp_server.py` expose six outils en lecture seule via le SDK MCP officiel
(transport stdio) : `search_funding_calls` (mot-clé et filtres facultatifs `programme`, `domain`,
`action_type`, `deadline_from`, `deadline_to`), `get_funding_call(topic_id)` (fiche complète avec
exigences et preuves), `compare_funding_calls(topic_ids)` (au moins deux identifiants),
`check_eligibility` (profil facultatif), `list_required_documents` (pièces et preuves) et
`search_documents(query, top_k)` : passages verbatim des PDF officiels (document + page) via la
recherche hybride, chargée au premier appel (Qdrant requis). Un topic inconnu renvoie un résultat
d'erreur MCP (`is_error`) explicite ; une recherche sans résultat renvoie `[]`. Détails des outils :
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#4-mcp-architecture-and-tools).

```powershell
.\.venv\Scripts\python.exe -m grantpilot.mcp_server        # serveur stdio (pour un client MCP)
.\.venv\Scripts\python.exe -m grantpilot.mcp_client        # démo : lance le serveur, liste et appelle les outils
.\.venv\Scripts\python.exe -m grantpilot.mcp_client --ask "Which topics close before 2027?"
```

Le client démarre lui-même le serveur en sous-processus et ferme la connexion à la fin.
`--ask` nécessite `GROQ_API_KEY` : le modèle Groq reçoit la question et les schémas des outils,
choisit le ou les outils, et le client exécute ces appels via MCP. Les résultats des outils ne
sont pas renvoyés au modèle (pas de réponse rédigée). Sans `--ask`, aucune clé n'est requise ;
les tests MCP n'utilisent ni clé ni PDF.

## Agent LangGraph

`src/grantpilot/agent.py` : graphe `START → model → (tools → model)* → END`. Le nœud `model`
envoie la conversation à Groq avec les schémas des outils MCP ; s'il demande des outils,
le nœud `tools` les exécute via le client MCP (serveur lancé en sous-processus) et renvoie
leurs résultats au modèle, qui rédige la réponse finale. Sans besoin du catalogue, le modèle
répond directement. Nécessite `GROQ_API_KEY` et un catalogue importé.

```powershell
.\.venv\Scripts\python.exe -m grantpilot.agent "Which topics close before 2027?"
```

La sortie affiche la question, les outils appelés (et leurs erreurs), la réponse, puis les
sources **extraites par le code des résultats d'outils** (topic_id, document, pages, citations
exactes), jamais du texte du modèle. Un identifiant de topic cité par le modèle mais absent
des résultats d'outils est signalé par un avertissement, de même qu'une réponse fondée sur le
catalogue qui ne cite aucune page (format attendu : `(topic_id, p. N)`). Un identifiant d'appel
(`HORIZON-CL5-2026-09`) transmis à `get_funding_call` renvoie une erreur qui liste les topics de
cet appel et indique `search_funding_calls`. Les consignes interdisent d'inventer
critères, dates ou budgets et d'affirmer l'éligibilité d'un utilisateur, mais la formulation
reste celle du LLM : vérifier la réponse avec les sources affichées.

## API FastAPI

```powershell
.\.venv\Scripts\python.exe -m grantpilot.api          # http://127.0.0.1:8000, doc interactive : /docs
```

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/health` | état du service et présence du catalogue |
| GET | `/calls?keyword=&programme=&domain=&action_type=&deadline_from=&deadline_to=` | recherche (`count`, `results`) |
| GET | `/calls/{topic_id}` | fiche complète avec `evidence_quotes` (page + citation exacte) |
| POST | `/calls/compare` `{"topic_ids": [...]}` | comparaison (2 à 10 topics) |
| GET | `/eligibility/countries` | liste des pays et source |
| POST | `/calls/{topic_id}/eligibility` | précontrôle indicatif avec preuves |
| GET | `/calls/{topic_id}/documents` | pièces requises et limites documentées |
| POST | `/ask` `{"question": "..."}` | agent : réponse, outils appelés, sources, avertissements |

Chaque topic renvoie `field_pages` (pages de preuve par champ) et `source_pages`. Codes :
404 topic inconnu (message indiquant si l'identifiant est un appel), 422 paramètres invalides,
503 catalogue absent ou `GROQ_API_KEY` manquante pour `/ask`, 502 échec de l'agent (type seul).
Les routes du catalogue n'utilisent ni Groq ni Qdrant ; l’API partage une session MCP entre les questions.
CORS : `GRANTPILOT_CORS_ORIGINS` (origines séparées par des virgules, vide = désactivé ;
par défaut le serveur Vite local `http://localhost:5173`).

## Lancer l'application complète

```powershell
# Développement (2 terminaux) : API + frontend avec rechargement à chaud
.\.venv\Scripts\python.exe -m grantpilot.api           # http://127.0.0.1:8000
npm.cmd --prefix frontend run dev                  # http://localhost:5173 (proxy /api -> 8000)

# Processus unique (build de production) : interface sur /, API sur /api, doc sur /api/docs
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m grantpilot.serve         # http://127.0.0.1:8000
```

Le mode processus unique sert le build React et l'API sur la même origine (pas de CORS) ;
les routes de l'interface (`/explorer`, `/compare`…) renvoient `index.html`.

## Benchmark

`eval/questions.jsonl` (versionné) : 65 questions (general 11, eligibility 12, dates_budgets 16,
technical 12, multi_passage 7, unanswerable 7). Chaque question répondable cite un extrait
**verbatim** et sa page physique, vérifiés dans les PDF ; `chunk_ids` liste les chunks indexés
qui contiennent cet extrait. Les questions `unanswerable` n'ont aucune référence dans le corpus.

```powershell
.\.venv\Scripts\python.exe -m grantpilot.benchmark validate    # schéma et répartition, hors ligne
$out = "eval/local_runs/" + [guid]::NewGuid().ToString()
foreach ($mode in 'vector','bm25','hybrid-rrf','hybrid') {
    .\.venv\Scripts\python.exe -m grantpilot.benchmark retrieval --mode $mode --out "$out/main"
    .\.venv\Scripts\python.exe -m grantpilot.benchmark retrieval --mode $mode --dataset eval/heldout_questions.jsonl --out "$out/heldout"
}
.\.venv\Scripts\python.exe -m grantpilot.benchmark agent       # affiche le nombre d'appels Groq prévus
```

Éviter `resolve` sur les jeux figés et travailler avec un `--out` distinct. Sur une copie, `rescore` lit `agent_results.json` et écrit
`agent_results_rescored.json` / `agent_report_rescored.md`. Règle de réussite : toutes les
vérifications applicables sont vraies et aucun topic_id non vérifié (un identifiant repris de
la question n'en est pas un). Les nouvelles exécutions enregistrent aussi les arguments des outils.

**Retrieval** (top 5, sans seuil) : Recall@k = part des extraits attendus d'une question dont au
moins un chunk contenant figure dans les k premiers (1/0 si `match: any`) ; MRR = moyenne de
1/rang du premier chunk pertinent (0 s'il n'est pas dans le top 5). Les questions sans document
pertinent sont **exclues** de Recall et MRR (non définis) et mesurées à part : taux d'abstention
au seuil 0.25 de la CLI. `page_recall@k` (document + page) sert de diagnostic. Si les
`chunk_ids` ne correspondent plus à l'index, le benchmark s'arrête.

**Agent** : métriques à règles fixes (outil choisi, succès des appels MCP, topic_id et pages
cités, pages cohérentes avec les résultats d'outils, dates/budgets/TRL exacts, refus — heuristique).
Fidélité, complétude et absence d'avis d'éligibilité : revue humaine (`agent_review.csv`).
Aucun LLM ne note l'agent. Résultats et rapports : `eval/results/`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
# Facultatif : vrai MiniLM, téléchargement initial nécessaire, sans Groq ni Docker
$env:GRANTPILOT_MODEL_TEST = "1"
.\.venv\Scripts\python.exe -m pytest -q tests/test_local_model.py
Remove-Item Env:GRANTPILOT_MODEL_TEST
# Contrôle du serveur existant en lecture seule
.\.venv\Scripts\python.exe eval/verify_corpus.py
```

Les tests standard créent de vrais PDF temporaires et utilisent Qdrant en mémoire,
un encodeur déterministe et un modèle de réponse simulé. Ils vérifient extraction,
pages vides/chiffrées, métadonnées, découpage, réingestion, recherche sans Groq,
chaîne LangChain et refus des fausses citations. Les tests facultatifs valident
MiniLM réel et le service Docker avec la CLI. Laisser `GRANTPILOT_SERVER_TEST=0` pour
la soutenance car ce test crée puis supprime sa propre collection.

APIs de référence : [PyMuPDF](https://pymupdf.readthedocs.io/en/latest/recipes-text.html),
[découpage LangChain](https://docs.langchain.com/oss/python/integrations/splitters/recursive_text_splitter),
[Qdrant query points](https://api.qdrant.tech/api-reference/search/query-points),
[modèles Groq](https://console.groq.com/docs/models).
