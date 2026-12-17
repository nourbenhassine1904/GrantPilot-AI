# GrantPilot AI — Procès-verbal technique de Phase 2, 17 décembre 2026

## A. Résumé

Le corpus complet est actif. La recherche, la consultation, la conformité et les six outils MCP
ont fonctionné localement. Aucune génération Groq dans cette phase. Les preuves de régression
et le protocole de génération sont dans [EVALUATION.md](../../docs/EVALUATION.md).

## B. Diagnostic de l'ancien index

La CLI utilise data/raw par défaut. Le pipeline parcourt récursivement les PDF triés,
extrait les pages PyMuPDF en ordre de lecture et découpe chaque page avec LangChain.
Le nom relatif, la page, le rang et le digest du texte déterminent l'UUID. Les lots de 32
sont envoyés avec attente de confirmation. Le nettoyage ne cible que les anciens identifiants
de la même source après ses upserts. Une interruption peut laisser un état partiel.
L'introduction est la dernière dans l'ordre actuel. Un arrêt après le premier fichier
n'explique donc pas ces 61 points. Une ingestion plus ancienne sur un autre dossier ou un
autre état du volume reste plausible. Aucun journal ne permet de trancher.

## C. Fichiers et justification

- Configuration de la collection dans .env (une valeur locale), .env.example et src/grantpilot/config.py.
  Exclusion portable du venv de sauvegarde dans .gitignore.
- Dans src/grantpilot, hybrid.py et cli.py sécurisent les identifiants, agent.py traite les preuves
  insuffisantes et distingue les appels évités, mcp_client.py contrôle le préchauffage.
- benchmark/agent_eval.py, benchmark/retrieval.py, eval/groq_benchmark.py et eval/groq_consolidate.py
  distinguent les agrégations, les traces en erreur et le filtrage réellement appliqué.
- frontend/src/types/api.ts, frontend/src/components/AgentAnswer.tsx et AgentAnswer.test.tsx
  relient les avertissements de l'API à l'interface et testent leur rendu.
- tests/test_agent.py, test_benchmark.py, test_hybrid.py, test_server.py et test_session.py
  couvrent les régressions et protègent la collection de test.
- README.md, docs/ARCHITECTURE.md, docs/EVALUATION.md, eval/verify_corpus.py et ce dossier
  documentent les commandes, le protocole, la vérification et les mesures.

## D. Collections

Qdrant 1.20.0. L'ancienne grantpilot_minilm_v1 est verte et conserve ses 61 points.
Leurs payloads correspondent exactement aux 61 de l'introduction dans la nouvelle.
grantpilot_minilm_final_v1 était absente à la création et est verte avec 1 450 points.
Le retour arrière consiste à remettre QDRANT_COLLECTION=grantpilot_minilm_v1 puis redémarrer
les consommateurs. Ne supprimer aucune collection. Les deux collections étrangères n'ont pas été consultées.

## E. Inventaire

| PDF | Pages présentes / physiques | Passages |
|---|---:|---:|
| cluster5.pdf | 348/348 | 1 200 |
| general_annexes.pdf | 44/44 | 189 |
| general_intro.pdf | 14/14 | 61 |

Ingestion réelle en 78,058 s, ou 84,769 s avec chargement et préparation.
MiniLM all-MiniLM-L6-v2 local sur CPU, 384 dimensions, Cosine. Aucun PDF ou page omis.
Le [contrôle](../verify_corpus.py) vérifie les UUID, les vecteurs normalisés, la page physique,
le texte, le fichier, le chemin, les offsets, le rang et le modèle de chaque passage.
Le tokenizer a signalé un segment intermédiaire long pendant le découpage. Les passages
finaux font au plus 222 tokens spéciaux compris, pour une limite de 256. Les 95 topics et
16 appels reconnus sont des contextes calculés en mémoire. Le [manifeste](corpus.json)
liste ces sections et les versions, sans ajouter de champs aux points.

## F. Retrieval

Voir les [résultats principaux](main/) et [réservés](heldout/), les [sondes](probes.json)
et les [mesures intermédiaires](before_boundary_fix/). Les huit rapports donnent les scores par
catégorie et les échecs. Rappel à cinq de l'hybride avant seuil, 0,8103 sur 58 questions et
0,9062 sur 32. BM25 obtient le meilleur MRR principal, 0,6974 contre 0,6440.
Les séries n'utilisent aucun modèle génératif.

## G. RAG, graphe et MCP

Le filtre exige tous les identifiants demandés avant d'élargir au parent. Un topic inexistant
dans un appel connu donne zéro résultat. L'appel 2026-09 renvoie les pages 31 et 32 après
exclusion d'une échéance de l'appel suivant p. 33. Le budget de D4-01 (15,75 M€) apparaît
p. 32 et 191. L'introduction p. 4 contient 540 M€ pour le Clean Industrial Deal au troisième
rang hybride. Les annexes p. 11–13 documentent financement et consortium.

Le StateGraph conserve MessagesState, les nœuds model et tools, tools_condition et la limite
de 12 étapes. Le modèle de chat est simulé dans les tests. Les six outils réels ont répondu
sur stdio. Les passages ont été recoupés par UUID avec Qdrant. Le plafond de huit est respecté
pour une demande de dix. Les erreurs de préchauffage ne doivent plus produire ready.
Les pages indisponibles, dates impossibles et détails spécifiques sans preuve sont signalés.
Ces contrôles ne vérifient ni toute la sémantique ni l'exactitude d'un profil déduit du texte.

## H. Intégrité des mesures

[Recomptage](historical_mcp_recount.json) sur les traces historiques sans toucher aux archives.
Sur 50 questions, 41 réponses, 25 réussites et 17 strictes. Succès global des appels terminés
42/43, moyenne par question 99,15 % sur 39 questions ayant appelé un outil. Avec les échecs,
59/60 sur les dernières lignes des 48 identifiants enregistrés, 63/64 en conservant les reprises.
Les deux cas sans ligne ne reçoivent aucune mesure inventée.

## I. Tests

pytest avec GRANTPILOT_MODEL_TEST=1, GRANTPILOT_SERVER_TEST=1 et HF_HUB_OFFLINE=1,
224 réussites en 106,54 s, zéro échec ou saut, une dépréciation OpenTelemetry dans FastAPI.
La référence était 213 réussites et deux sauts. Création contrôlée et suppression vérifiée
de la seule collection temporaire du test. Vitest 9/9 contre 6/6, TypeScript et Vite réussis.
Imports et pip check valides. npm ls signale deux installations supplémentaires,
@emnapi/wasi-threads et tslib. Aucune dépendance modifiée.

## J. Validation applicative

FastAPI et le frontend compilé ont été servis ensemble. Health indique catalog=true et mcp=ready.
Quatre topics, détails et documents en HTTP 200 (11, 10, 9 et 10 éléments). Pays, conformité
avec un profil fictif et comparaison en 200. Topic inconnu 404, doublon 400, liste trop courte
422. Les routes React et les ressources compilées répondent en 200. Une reconstruction isolée
avec .env.example, les PDF et Qdrant en mémoire retrouve le manifeste, quatre topics et les
102 questions résolues. Le contrôle a réutilisé le venv et le modèle local. Le dernier démarrage
sur 8000 avec le catalogue d'origine a également atteint ready. Serveurs de test arrêtés.

## K. Exigences du professeur

| Exigence | Preuve et état |
|---|---|
| Documents, RAG, citations, documentation | Pipeline et recherches vérifiés. Limites des citations documentées |
| Tool calling et MCP | Six outils réels. Sélection par LLM post-P1 à vérifier |
| LangChain et LangGraph | Découpage, messages, graphe et tests d'intégration |
| Benchmark retrieval et génération | Retrieval actuel, génération historique, protocole post-P1 préparé |
| Interface Web | Build, rendu automatisé et HTTP vérifiés. Parcours manuel restant |
| GitHub et historique | Branche locale conservée. Publication de cette version en attente |
| Rapport, démonstration et présentation | Commandes prêtes. Rapport universitaire et présentation différés |
| Fine-tuning facultatif | Aucun entraînement |

## L. Limites

Le contrôle navigateur n'a pas pu activer Chrome. Vérifier manuellement dans Explorer la
recherche, l'ouverture de D4-01, les preuves et documents, l'envoi du profil et la comparaison
avec D4-03. Ne pas utiliser l'assistant sans autorisation. Le seuil hybride n'écarte qu'une
des douze questions sans réponse et rejette aussi hld-13. Une question sur le numéro de série
d'un réfrigérateur renvoie des passages hors sujet. Une installation depuis GitHub sur un autre
poste reste à tester une fois cette version publiée. Les PDF et le modèle ne sont pas versionnés.

## M. Protocole de génération

Voir [les identifiants, limites et règles de reprise](../../docs/EVALUATION.md).
Prévoir 15 cas ciblés sur openai/gpt-oss-20b, 60 tentatives au plus, 5 000 tokens d'entrée et
1 500 de sortie par tentative, plafond proposé de 0,05 USD aux tarifs historiques à reconfirmer.
Aucun lancement ni revue humaine post-P1 dans cette phase.

## N. Démonstration

Suivre les [commandes PowerShell](../../README.md#démonstration-locale-sans-groq).
Depuis la racine du poste préparé, dans un nouveau terminal, avec Docker Desktop disponible.

```powershell
docker compose up -d qdrant
$env:QDRANT_URL = 'http://127.0.0.1:6333'
$env:QDRANT_COLLECTION = 'grantpilot_minilm_final_v1'
$env:HF_HOME = (Resolve-Path .cache/huggingface).Path
$env:HF_HUB_OFFLINE = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m grantpilot search "total indicative budget HORIZON-CL5-2026-09-D4-01" -k 3
.\.venv\Scripts\python.exe -m grantpilot.serve --host 127.0.0.1 --port 8000
```

Consulter http://127.0.0.1:8000/api/health puis http://127.0.0.1:8000/explorer.

## O. Empreintes

[70 SHA-256 de référence](baseline_sha256.json) comparés avant et après. Les trois PDF,
les 66 fichiers de résultats historiques et le catalogue d'origine sont identiques.

## P. Git

Branche final-validation, 17 chemins suivis modifiés avant et 30 après. 12 entrées non suivies
avant et 15 après en affichage court. Aucun fichier mis en staging. Aucune publication.
Les fichiers de travail initiaux ont une copie locale ignorée dans .cache/phase2-before-20261217.
Comparer les fichiers individuellement avant tout retour arrière. La copie ne contient pas le
fichier secret .env. Les deux environnements virtuels, les caches et .env sont ignorés.

## Q. Verdict

Démonstration technique locale possible sans Groq. Validation scientifique finale en attente
du contrôle visuel, d'une évaluation réelle post-P1 et de la revue humaine.
