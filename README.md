# GrantPilot AI — Mission 01

Python 3.12 : PDF → PyMuPDF → chunks LangChain → MiniLM local (CPU, 384 dimensions)
→ Qdrant → recherche → réponse sourcée par Groq via une chaîne LangChain.

Les pages restent séparées. `page` est le numéro physique du PDF, à partir de **1**,
pas le numéro imprimé dans le document. Chaque chunk conserve `filename`, `source`
(chemin relatif à `--data-dir`), `page`, `start_index`, `chunk_index` et un UUID stable.
Le découpage respecte paragraphes et phrases lorsque possible, avec un budget de
220 tokens MiniLM et un chevauchement cible de 32 tokens, sous la limite du modèle.

## Exécution sous PowerShell

Depuis la racine du dépôt, avec Docker Desktop démarré en mode conteneurs Linux :

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
docker compose up -d
docker compose ps
Invoke-RestMethod http://localhost:6333/readyz
```

Copier vos vrais PDF dans `data/raw/` (sous-dossiers acceptés), puis :

```powershell
.\.venv\Scripts\python.exe -m grantpilot ingest
.\.venv\Scripts\python.exe -m grantpilot search "Quels organismes peuvent déposer un dossier ?" -k 5
```

Ces deux commandes fonctionnent **sans clé Groq**. Le premier usage télécharge
`sentence-transformers/all-MiniLM-L6-v2` depuis Hugging Face ; les embeddings sont
ensuite calculés localement. Le cache configuré dans `.env` reste dans `.cache/`.

Pour les réponses, renseigner `GROQ_API_KEY` dans `.env` :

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
nommé. `docker compose down` conserve les données. Les questions et les chunks
retrouvés sont envoyés à Groq uniquement pour `ask`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
# Facultatif : vrai MiniLM, téléchargement initial nécessaire, sans Groq ni Docker
$env:GRANTPILOT_MODEL_TEST = "1"
.\.venv\Scripts\python.exe -m pytest -q tests/test_local_model.py
Remove-Item Env:GRANTPILOT_MODEL_TEST
# Facultatif : Qdrant Docker + vrai MiniLM + CLI, collection temporaire nettoyée
$env:GRANTPILOT_SERVER_TEST = "1"
.\.venv\Scripts\python.exe -m pytest -q tests/test_server.py
Remove-Item Env:GRANTPILOT_SERVER_TEST
```

Les tests standard créent de vrais PDF temporaires et utilisent Qdrant en mémoire,
un encodeur déterministe et un modèle de réponse simulé. Ils vérifient extraction,
pages vides/chiffrées, métadonnées, découpage, réingestion, recherche sans Groq,
chaîne LangChain et refus des fausses citations. Les tests facultatifs valident
MiniLM réel et le service Docker avec la CLI. La pertinence sur votre corpus et
un appel réel à Groq restent à vérifier avec vos PDF et votre clé.

APIs de référence : [PyMuPDF](https://pymupdf.readthedocs.io/en/latest/recipes-text.html),
[découpage LangChain](https://docs.langchain.com/oss/python/integrations/splitters/recursive_text_splitter),
[Qdrant query points](https://api.qdrant.tech/api-reference/search/query-points),
[modèles Groq](https://console.groq.com/docs/models).
