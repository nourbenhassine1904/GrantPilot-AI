# Démonstration du 18 décembre 2026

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

Vérifier le filtre **Innovation Actions** dans Funding Explorer. Trois fiches doivent apparaître, puis D4-03 seule avec le mot-clé HORIZON-CL5-2026-09. Réinitialiser les filtres.

### Une minute pendant la diapositive 13

- **0–15 s** · Préparer [le comparatif](http://127.0.0.1:18210/compare?ids=HORIZON-CL5-2026-09-D4-01,HORIZON-CL5-2026-09-D4-03). Dire « Même clôture, deux types d’action. »
- **15–35 s** · Préparer [la fiche](http://127.0.0.1:18210/explorer/HORIZON-CL5-2026-09-D4-01) sur un contrôle vide déjà exécuté. Saisir Russia puis relancer. Dire « La restriction de participation est documentée. Le financement reste à vérifier. »
- **35–55 s** · Afficher la fin du rejeu et le PDF local à la page 191. Dire « L’outil a consulté SQLite sur ce poste. Les deux tours du modèle sont enregistrés. Le total est de 15,75 M€. »
- **55–60 s** · Revenir à la diapositive 14. Si l’application bloque, utiliser les captures de la livraison et annoncer que la manipulation est remplacée par des traces.

## Procédure manuelle et parcours complet sans Groq

Prévoir deux fenêtres PowerShell et Chrome sur le poste préparé. Le catalogue local,
les trois PDF, les dépendances, les poids MiniLM, le build React et le volume Qdrant
doivent rester en place. Ne pas réingérer pendant la démonstration.

### Avant l’entrée du jury

Dans chaque fenêtre, l’activation du venv est facultative car les commandes visent son exécutable directement. Elle s’effectue après avoir rejoint le dépôt.

```powershell
Set-Location C:\GrantPilot-AI
.\.venv\Scripts\Activate.ps1
```

Ouvrir Docker Desktop depuis le menu Démarrer s’il est fermé. Dans la première fenêtre,
vérifier le conteneur et la collection. Si le conteneur existe déjà et tourne, passer
directement à `docker compose ps`. La commande `up` ne télécharge pas d’image.

```powershell
Set-Location C:\GrantPilot-AI
docker compose up -d --no-recreate --pull never qdrant
docker compose ps qdrant
$q = (Invoke-RestMethod 'http://127.0.0.1:6333/collections/grantpilot_minilm_final_v1').result
$q | Select-Object status,points_count
$q.config.params.vectors
if ($q.status -ne 'green' -or $q.points_count -ne 1450 -or $q.config.params.vectors.size -ne 384 -or $q.config.params.vectors.distance -ne 'Cosine') { throw 'Index final à vérifier' }
```

Exécuter ce bloc **dans les deux fenêtres**. Les variables et le retrait de la clé
restent limités au terminal courant. Le fichier `.env` demeure intact.

```powershell
Set-Location C:\GrantPilot-AI
$py = '.\.venv\Scripts\python.exe'
$env:QDRANT_URL = 'http://127.0.0.1:6333'
$env:QDRANT_COLLECTION = 'grantpilot_minilm_final_v1'
$env:HF_HOME = (Resolve-Path .cache/huggingface).Path
$env:HF_HUB_OFFLINE = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:GRANTPILOT_MODE = 'offline'
$env:TRANSFORMERS_OFFLINE = '1'
$env:PYTHONUTF8 = '1'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
& $py -V
Test-Path data/processed/catalog.db
Test-Path frontend/dist/index.html
```

Les deux contrôles doivent renvoyer True. Si le frontend manque, compiler avant le
passage avec `npm.cmd --prefix frontend run build -- --emptyOutDir=false`.
Dans la première fenêtre, lancer l’API et le frontend compilé ensemble.

```powershell
& $py -m grantpilot.serve --host 127.0.0.1 --port 18210
```

Dans la seconde, attendre `catalog=True` et `mcp=ready`. Relancer le contrôle si
le préchauffage est en cours. Il a pris environ 29 s lors de la répétition.

```powershell
$api = 'http://127.0.0.1:18210/api'
Invoke-RestMethod "$api/health"
(Invoke-RestMethod "$api/calls").count
```

### Devant le jury

1. Ouvrir [Funding Explorer](http://127.0.0.1:18210/explorer). Montrer quatre fiches
   structurées et distinguer ce catalogue du corpus de 406 pages.
2. Cliquer sur Smart Buildings, `HORIZON-CL5-2026-09-D4-01`. L’appel est clos.
   Montrer la date du 15 septembre 2026 p. 31 et le budget total de 15,75 M€ p. 191.
   Comparer avec 5,25 M€ par projet. Ouvrir `data/raw/cluster5.pdf` à la page
   physique 191. Parcourir les exigences, les pièces et le tableau des preuves.
3. Dans la seconde fenêtre, exécuter la recherche locale. Montrer `source`, `page`,
   `chunk_id`, `start_index` et le texte. Le tableau p. 32 complète la fiche p. 191.

```powershell
& $py -m grantpilot search "total indicative budget HORIZON-CL5-2026-09-D4-01" -k 3
```

4. Ouvrir [Compare Opportunities](http://127.0.0.1:18210/compare), cocher D4-01
   et D4-03 de l’appel 2026-09. Le tableau apparaît automatiquement. Comparer
   Research and Innovation Actions et Innovation Actions. Vérifier aussi le JSON.

```powershell
$t = 'HORIZON-CL5-2026-09-D4-01'
$body = @{topic_ids=@($t,'HORIZON-CL5-2026-09-D4-03')} | ConvertTo-Json
(Invoke-RestMethod "$api/calls/compare" -Method Post -ContentType 'application/json' -Body $body).action_type
```

5. Revenir sur D4-01, section **Eligibility pre-check**. Cliquer **Run pre-check**
   sans saisie. Attendre **Indeterminate**. Saisir `Russia`. L’ancien résultat
   doit disparaître immédiatement. Relancer et montrer **Not satisfied**, le motif,
   les preuves des annexes et la réserve. Remplacer par `Frnace` et vérifier
   l’incertitude. Dans **Documents to prepare**, ouvrir les preuves de la partie A.
6. Pour le cas favorable limité aux règles contrôlées, ouvrir D3-24 de 2027-02.
   Saisir `France`, `Public body`, plan d’égalité **Yes**, contrôle chinois **No**,
   satellite **No**, partenaires `France, Germany, Spain`. Montrer **Satisfied**,
   la condition satellite **Not applicable** et les conditions non évaluées.
   Rappeler que l’autorité de financement reste seule décisionnaire.
7. Présenter les outils. Le premier client démarre le serveur stdio, découvre six
   schémas et appelle trois outils du catalogue. Le second exerce les six, vérifie
   le topic inconnu et rejoue dat-06 dans LangGraph. Le chargement du second client
   est indépendant de celui de l’API. Lancer ce bloc à l’avance si le temps est court.

```powershell
& $py -m grantpilot.mcp_client
& $py eval/demo_offline.py
```

8. Annoncer « Les deux tours de modèle sont enregistrés. Le graphe et la consultation
   MCP s’exécutent maintenant. » Suivre la trace question → choix enregistré →
   `get_funding_call` → réponse archivée → contrôle p. 191. Ne pas présenter
   le niveau de confiance comme une probabilité. En mode hors ligne, l’onglet Assistant indique que la génération est désactivée.
9. Montrer le [tableau de recherche](EVALUATION.md) et les résultats de génération.
   Distinguer 102 questions de recherche, 50 questions agent et 9 réponses du dernier
   échantillon de 15. Montrer 3/8 pages exactes et les six absences. Ouvrir si besoin
   [la grille de lecture des réponses enregistrées](../eval/final_validation/phase3/review.md).

### Arrêt et récupération

- Les clients quittent seuls. Dans la première fenêtre, utiliser Ctrl+C. Vérifier que
  `Test-NetConnection 127.0.0.1 -Port 18210 -InformationLevel Quiet` renvoie False.
  En cas de terminal bloqué, identifier le PID avec `netstat.exe -ano -p TCP | Select-String '127\.0\.0\.1:18210'`.
  Comparer avec le PID Uvicorn affiché au lancement. Seulement pour ce processus démarré
  par vous et confirmé à l’écoute, exécuter `Stop-Process -Id (Read-Host 'PID Uvicorn confirmé')`.
  Fermer les deux terminaux. Laisser tourner le conteneur déjà actif avant la séance.
  Si vous l’avez démarré pour la séance et qu’il est inutilisé, `docker compose stop qdrant`
  préserve le volume. Aucun nettoyage de données.
- Si le port est occupé, choisir `--port 18211` et remplacer 18210 dans les liens et contrôles.
- Si Qdrant manque, contrôler Docker Desktop, le projet Compose, le volume et la collection.
  Redémarrer le service puis le site après rétablissement. Ne pas basculer sur les 61 passages.
  En mode dégradé, utiliser le catalogue, la comparaison, les règles, les PDF et le premier
  client MCP. Montrer les résultats archivés pour la recherche. Si SQLite ou les PDF manquent,
  limiter la présentation aux archives et annoncer la panne.
- Si Groq est indisponible ou refuse une requête, ne pas réessayer. Le parcours local fonctionne
  indépendamment du fournisseur. Un 503 sur `/api/ask` est attendu sans clé.

## Graphe LangGraph réel (hors ligne)

Le graphe affiché est celui que `agent.build_graph()` compile pour chaque question : `START → model`, puis
`model → tools` si le modèle demande des outils (arête conditionnelle `tools_condition`), `tools → model`, et
`model → END` sinon. Les six outils MCP sont liés au nœud `model`.

```powershell
$env:LANGSMITH_TRACING = 'false'; $env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe eval\export_graph.py      # régénère docs\graph\ (aucun appel modèle ni réseau)
Start-Process .\docs\graph\agent_graph.html          # page locale, sans script ni ressource externe
```

Fichiers : `docs/graph/agent_graph.html` (SVG hors ligne), `docs/graph/agent_graph.mmd` (Mermaid issu de
`get_graph().draw_mermaid()`), `docs/graph/agent_graph.md` (rendu Mermaid par GitHub).

LangGraph Studio n'est pas intégré : son interface est servie par `smith.langchain.com` et la documentation
officielle demande une clé LangSmith (compte gratuit) ; l'installation de `langgraph-cli[inmem]` mettrait aussi à
jour `langsmith`, `protobuf` et OpenTelemetry dans l'environnement validé. À n'envisager qu'avec l'accord de
l'équipe, dans un environnement séparé, avec `LANGSMITH_TRACING=false`.
