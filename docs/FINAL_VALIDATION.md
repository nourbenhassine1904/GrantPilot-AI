# Validation finale de GrantPilot AI

**17 décembre 2026 · TEK-UP · Groupe 5 · Prêt avec limitations**

Périmètre vérifié avec le courriel du 16 octobre (AI Engineering, Nadjib Mohamed Mehdi Bendaoud), la page 2 de *AI Engineering Project Topics* et la feuille d’inscription. Le courriel autorise un sujet proposé par le groupe et précise que le fine-tuning est facultatif. Les documents de cours et la feuille d’inscription restent privés.

## Conformité aux consignes

| Exigence | Module ou livrable | Test ou preuve | Statut |
|---|---|---|---|
| Groupe de deux à quatre | [Rapport](../deliverables/GrantPilot_AI_Rapport_Final.pdf) et diaporama | Groupe 5, Nour Ben Hassine, Hadir Felli, Nouhe Ben Khelil, Nouha Briki | Vérifié |
| Ingestion, mises à jour et métadonnées | `documents.py`, `index.py`, `catalog/store.py` | `test_reingestion_replaces_old_chunks_and_keeps_same_named_sources_distinct`, `test_import_is_idempotent_and_updates_in_place`, [manifeste](../eval/final_validation/corpus.json) | Validé en isolation. Collection finale lue sans réingestion |
| RAG, preuves et documentation | `hybrid.py`, `rag.py`, `agent.py`, [architecture](ARCHITECTURE.md) | Recherche p. 32 et 191, champ du budget p. 191, abstention sur identifiant inconnu, tests de citations | Validé sur les cas contrôlés |
| Tool Calling, serveur MCP et client avec ≥ 2 outils | `mcp_server.py`, `mcp_client.py` | [Client stdio](../eval/demo_offline.py) avec six outils réels, sélection en direct de `get_funding_call` | Validé |
| LangChain ou LangGraph | `agent.py` | Graphe, messages d’outils, deux tours enregistrés puis essai Live distinct | Validé |
| ≥ 50 questions, Recall@k et MRR | `benchmark/metrics.py`, `benchmark/retrieval.py` | [Résultats](EVALUATION.md), 119 formulations distinctes. Dix classements archivés recalculés | Validé |
| Évaluation de la génération et limites | `eval/phase3_metrics.py`, [revue](review/AI_REVIEW_SUMMARY.md) | 41/50 en novembre, 9/15 en décembre. Concordance intégrale avec `metrics.json` | Réalisé, couverture partielle et aucune revue humaine indépendante |
| Interface Web | FastAPI, React, `serve.py` | Vitest, build, sondes HTTP et rendu des composants React avec les données réelles | Fonctionnel. Contrôle visuel final dans Chrome indisponible |
| Code documenté et historique GitHub | [README](../README.md), [branche](https://github.com/nourbenhassine1904/GrantPilot-AI/tree/final-validation) | Commits conservés, publication sans fusion dans main | Publié |
| Rapport technique | [Word](../deliverables/GrantPilot_AI_Rapport_Final.docx) et [PDF](../deliverables/GrantPilot_AI_Rapport_Final.pdf) | 12 pages PDF rendues, identité, objectifs, architecture, protocole, limites et références | Livré |
| Démonstration et présentation | [PowerPoint](../deliverables/GrantPilot_AI_Soutenance.pptx), [guide](DEMO_GUIDE.md) | 14 diapositives et 14 pages PDF, cinq guides, quatre prises de parole de trois minutes | Supports prêts, répétition collective à faire |
| Fine-tuning | Facultatif selon le courriel | Aucun entraînement | Hors périmètre |

## Contrôles de la version livrée

Les modules Python indiqués ci-dessus se trouvent sous `src/grantpilot/`. Le rapport et les figures conservent les 239 succès et le test ignoré de leur validation initiale. Les quatre nouveaux tests de `tests/test_api.py` couvrent la confusion des types, le verrou hors ligne, la séparation du client Live et du serveur MCP, puis la confidentialité d’une erreur de configuration.

- **Poste** — Python 3.12.3 dans `.venv`, Node 22.12.0, npm 10.9.0, Docker Compose et Qdrant 1.20.0. Collection `grantpilot_minilm_final_v1` verte, 1 450 points, 384 dimensions, Cosine. MiniLM local. Vérification des 406 pages, des textes, des UUID et des positions par `eval/verify_corpus.py`. Maximum final de 222 tokens sur 256. Les fichiers Cluster 5, annexes et introduction fournissent respectivement 1 200, 189 et 61 passages.
- **Tests** — `python -m pytest -q tests eval/test_phase3_limits.py --tb=short -rs` avec `GRANTPILOT_MODEL_TEST=1`, `GRANTPILOT_SERVER_TEST=0` et réseau modèle désactivé. 243 réussites, un test Docker facultatif ignoré pour éviter sa suppression de collection, un avertissement de dépréciation OpenTelemetry, 93,47 s. Vitest 9/9 sur deux fichiers. Lint, TypeScript et Vite réussis, 2 504 modules.
- **Catalogue** — React envoie le libellé choisi. SQLite recherchait une sous-chaîne et incluait Research and Innovation Actions dans Innovation Actions. La comparaison porte maintenant sur le début du libellé, sans distinction de casse, pour conserver aussi le préfixe `research`. Les résultats ci-dessous concordent dans SQLite, FastAPI et le composant Explorer. Mot libre, domaine, programme, dates et résultat vide contrôlés séparément.

| Filtre | Avant | Après |
|---|---:|---:|
| Aucun | 4 | 4 |
| Innovation Actions | 4 | 3 |
| Research and Innovation Actions | 1 | 1 |
| HORIZON-CL5-2026-09 | 2 | 2 |
| Même appel et Innovation Actions | 2 | 1 (D4-03) |

- **Fiches et conformité** — Comparaison D4-01 et D4-03, 11 pièces ou entrées documentaires pour D4-01. Un profil vide ou `Frnace` laisse le résultat INDETERMINATE. Pour elp-01, la restriction de participation donne NOT_SATISFIED et le financement reste INDETERMINATE. Pour elp-04, le plan d’égalité manque. Pour elp-06, les critères vérifiés sont SATISFIED et le satellite est non applicable. Aucun de ces résultats ne constitue une décision juridique. Les erreurs 404, 422 et 503 hors ligne sont attendues.
- **Interface** — Démarrages indépendants de l’API et du site compilé, `catalog=true` et `mcp=ready` dans les deux modes. Les ports 8000 et 8010 étaient occupés. Les nouveaux serveurs ont été arrêtés après contrôle. Le tableau de bord affiche les statistiques du catalogue. Les expériences sont présentées dans les rapports, les graphiques et le diaporama. Le contrôle d’intégration temporaire sous Vitest a rendu le tableau de bord, Explorer et Assistant avec les vraies réponses HTTP, en simulant le cycle des hooks React. L’accès au navigateur Windows a expiré. Vérifier l’affichage sur le projecteur.
- **Intégrité** — Les 117 SHA-256 de la référence locale et les 70 entrées du manifeste de base concordent. Les contrôles de publication ont porté sur les fichiers suivis, les archives d’évaluation, les documents Office décompressés et les PDF. Aucune valeur secrète détectée. [Restauration hors Git](RESTORATION.md).

## Mesures historiques et essai ponctuel

Les fichiers de recherche contiennent 65 questions principales et 37 réservées, dont 58 et 32 avec preuves. Les 26 questions supplémentaires de l’agent en reprennent quatre du premier fichier et cinq du second. L’union contient 119 formulations distinctes. La sélection agent associe 24 questions annotées du jeu principal et les 26 supplémentaires, soit 50 textes distincts. Le jeu réservé a déjà été consulté. Il ne constitue plus une évaluation à l’aveugle.

Le recalcul depuis les identifiants des passages et les annotations reproduit Recall@1/3/5 et MRR pour les huit classements de phase 2 et les deux reprises hybrides. L’hybride obtient le meilleur rappel à cinq sur les deux jeux. BM25 obtient le meilleur MRR principal (0,6974 contre 0,6440). Les [tableaux complets](EVALUATION.md) détaillent les autres mesures.

`phase3_metrics.run(False)` conserve les archives. Sur 15 cas fixés avant génération, dont 11 de développement et aucun cas réservé, 13 ont démarré. Neuf réponses, quatre échecs techniques et deux questions non lancées donnent six absences. Les 30 appels chat HTTP 200 coûtent 0,01350705 USD selon les usages connus. Un GET de métadonnées est compté séparément. Réussites automatiques 7/9, strictes 4/9, outils 9/9, pages exactes 3/8. Les neuf questions avec réponse avaient déjà reçu une réponse en novembre. Les deux campagnes totalisent 50 réponses sur 41 formulations distinctes. Les deux passes et l’arbitrage des neuf textes proviennent de la même IA.

Le **rejeu** dat-06 emploie deux tours enregistrés et exécute le véritable outil local. L’**essai Live autorisé** a soumis une seule fois « What is the total indicative budget for HORIZON-CL5-2026-09-D4-01? » via le gestionnaire du formulaire React et Axios dans Vitest. La réponse affichée donne EUR 15.75 million pour le sujet, avec `cluster5.pdf` p. 191, à distinguer de 5,25 M€ par projet. LangGraph a sélectionné `get_funding_call` via MCP, puis contrôlé la citation. Aucune alerte de preuve.

Un client temporairement instrumenté a limité cet essai à six tentatives, 0,01 USD, 5 000 tokens estimés en entrée et 1 000 en sortie par requête, sans relance automatique. Le contrôle a pris en compte les [quotas retournés par Groq](https://console.groq.com/docs/rate-limits). Deux appels HTTP 200, 4 445 tokens d’entrée, 165 de sortie, soit **0,00081505 USD** au [tarif du modèle](https://console.groq.com/docs/model/openai/gpt-oss-20b). Ce cas isolé reste exclu des campagnes et ne mesure aucun gain général.

---

<details>
<summary>Procès-verbal antérieur à la livraison, conservé pour traçabilité</summary>

# Procès-verbal final · GrantPilot AI

> **Archive de la validation avant livraison.** Les statuts de publication et les actions K à N décrivent la situation avant la phase 5. Ne pas réexécuter les commandes Git ci-dessous. Consulter le [bilan actualisé](#validation-finale-de-grantpilot-ai), la [revue documentaire](review/AI_REVIEW_SUMMARY.md) et le [guide hors ligne](DEMO_GUIDE.md). Le scénario distant est exclu de la soutenance.

17 décembre 2026 · Version locale fondée sur `fa29df2` · **GO AVEC RÉSERVES** pour le
[parcours A](DEMO_GUIDE.md). Aucune nouvelle inférence Groq, aucune dépense, aucune
publication. La génération en direct et la revue humaine ne sont pas validées sur cette version.

## A. État initial vérifié

`C:\GrantPilot-AI`, branche `final-validation`, quatre commits dans les références locales.
HEAD, la référence locale distante et [GitHub](https://github.com/nourbenhassine1904/GrantPilot-AI/commit/fa29df2dd82967620da543b6a7dad09a813f19bf)
concordent sur `fa29df2dd82967620da543b6a7dad09a813f19bf`. Aucun écart suivi au départ.
Seuls `metrics.json`, `review.csv` et `review.md` de phase 3 étaient non suivis.
Git a nécessité une exception `safe.directory` limitée aux processus de vérification
du bac à sable. Aucune configuration Git globale modifiée.

Python 3.12.3 du `.venv`, Node 22.12.0. Docker Compose sert Qdrant 1.20.0 sur
127.0.0.1:6333. Le défaut Python et la variable locale de collection concordent.
`grantpilot_minilm_final_v1` est verte avec 1 450 points de dimension 384 en cosinus.
`grantpilot_minilm_v1` reste verte à 61 points. Service déjà actif, aucune mutation.
Les [constats de phase 2](../eval/final_validation/PHASE2.md) et
[l’audit P1](../eval/p1_validation/PHASE5_AUDIT.md) ont guidé les contrôles ciblés.

## B. Conformité au cahier des charges communiqué

| Exigence | Statut | Preuve | Limitation | Action restante |
|---|---|---|---|---|
| Gestion documentaire | validé | [Manifeste](../eval/final_validation/corpus.json), PDF et SQLite vérifiés | 3 PDF locaux, 4 fiches | Apporter le poste préparé |
| Ingestion et métadonnées | validé | [Vérificateur](../eval/verify_corpus.py), 406 pages, 1 450 UUID | Sans OCR, ingestion non transactionnelle | Éviter toute réingestion en séance |
| RAG avec citations | validé | Recherche réelle p. 32 et 191, tests RAG et agent | Pages exactes historiques 3/8 | Montrer le PDF |
| Tool Calling et MCP, au moins 2 outils et client | validé | [Client de démo](../eval/demo_offline.py), six outils stdio | Choix du modèle rejoué | Annoncer le rejeu |
| LangChain ou LangGraph | validé | [Graphe](../src/grantpilot/agent.py), dat-06 exécuté | Deux tours enregistrés | Expliquer le routage |
| Au moins 50 questions, Recall@k et MRR | validé | [Résultats](EVALUATION.md), 102 questions de recherche et 50 agent | Jeux partiellement communs | Citer les effectifs séparément |
| Benchmark de génération | partiel | 41/50 réponses en novembre, 9/15 en décembre | 6 absences en décembre, fidélité humaine inconnue | Double revue |
| Interface Web | validé | Chrome, formulaire, API, 9 tests de rendu | Parcours navigateur ciblé | Répéter le comparatif |
| GitHub documenté et historique | partiel | Branche publiée vérifiée, README local | Dernières corrections locales | Publication après autorisation |
| Rapport technique et limites | validé | [Rapport](FINAL_REPORT.md), architecture, évaluation | Périmètre universitaire | Relire en équipe |
| Démonstration et présentation | partiel | [Guide](DEMO_GUIDE.md), [trame](PRESENTATION_PLAN.md), parcours local | Oral à quatre non répété ici | Chronométrer la répétition |
| Fine-tuning | facultatif | Aucune étape ajoutée | Hors périmètre | Aucune |

La grille traduit les exigences fournies dans la demande. Le PDF des sujets et le mail
ne sont pas joints au dépôt comme pièces justificatives de cette vérification.

## C–D. Risques et corrections

**P0.** Une erreur de configuration de modèle pouvait renvoyer son message brut via
`/ask`. Le 503 est maintenant générique. Un chemin de catalogue local a aussi été retiré
du message. Le serveur MCP hérite du blocage de dotenv pour la démonstration.
Le dépôt ignore les fichiers temporaires courants et protège les fins de ligne des
trois résultats à publier. Aucun secret réel détecté par les contrôles décrits en J.

**P1.** Le deuxième retour MCP a provoqué trois refus avant envoi. Le rejeu reconstruit
les messages de `raw.jsonl`, réutilise les six schémas et le tokenizer local du protocole,
puis mesure le maximum des deux sérialisations avec 512 tokens de marge.

| ID | Sorties responsables, dans l’ordre | Avant | Après, hors ligne |
|---|---|---:|---:|
| oot-04 | Deux `search_documents` sur le contact tunisien, 5 puis 8 passages après plafond | 5 713 | 4 623 |
| una-04 | `get_funding_call` D4-01 puis `search_documents` sur les évaluateurs, 5 passages | 5 575 | 4 496 |
| amb-03 | `get_funding_call` D3-24 puis `search_documents` sur la limite de la partie B, 5 passages | 5 940 | 4 636 |

Le JSON compact, la déduplication des UUID et la sélection par rang gardent les passages
entiers avec page et source. La seconde recherche transmet respectivement 3, 1 et 1 passages.
Le seuil de 4 900 et les plafonds financiers sont inchangés. Une preuve moins bien classée
peut disparaître. Les résultats ne prédisent pas la réponse du modèle. Le quatrième échec
oot-01 correspond au plafond de 30 appels, qui reste en vigueur.

Les plages de pages étaient contrôlées aux seules extrémités. Une page sans référence pouvait
aussi suffire au contrôle de présence. Vérification inclusive et détection des intervalles
invalides ajoutées. Les critères de profil n’acceptent plus les simples fragments de noms
de pays. Un pays non reconnu ou un consortium vide garde ses conditions indéterminées.
Le filtre des booléens demande une déclaration anglaise explicite et concordante.
Ces règles conservatrices peuvent ignorer une paraphrase valide. Le formulaire structuré
reste préférable. Aucun changement React nécessaire après la vérification dans Chrome.

**P2.** Schéma MCP à quatre outils et texte de protocole dépassé corrigés ou explicitement
archivés. La correspondance automatique des statuts est sensible aux séparateurs. Le
contrôle des pages ne garantit pas que chaque fait est attribué au bon champ. Les diagnostics
TypeScript et oxlint ont été exécutés, sans campagne de correction stylistique. Aucun relevé
direct du panneau Problèmes de VS Code. Un avertissement OpenTelemetry subsiste.

## E. Inventaire de livraison

Les chemins exacts sont regroupés par commit en N. **12 fichiers suivis modifiés,
11 nouveaux et 3 préexistants non suivis conservés**, soit 26 chemins à examiner.
Hors livraison, `.cache/defense-original.json` contient le relevé initial et
`.cache/defense-corpus.json` le contrôle local. Les caches de tests et le build
`frontend/dist` sont ignorés. Aucun changement de dépendance ou de version.

## F–G. Commandes exécutées et résultats

Depuis la racine avec le [bloc PowerShell hors ligne](DEMO_GUIDE.md), où `$py` est le Python
du venv. Les commandes ci-dessous restituent les contrôles sans les redirections de diagnostic.

```powershell
git status --short --branch
git log -1 --oneline --decorate
git diff --stat
git diff --check
git status --ignored --short
docker compose ps qdrant
docker compose --dry-run up -d --no-recreate --pull never qdrant
docker compose --dry-run stop qdrant
& $py eval/verify_corpus.py
& $py -m grantpilot.benchmark validate
& $py -m grantpilot search "total indicative budget HORIZON-CL5-2026-09-D4-01" -k 3
& $py -m grantpilot.mcp_client
& $py eval/demo_offline.py
& $py eval/replay_context.py
& $py eval/phase3_metrics.py
$env:GRANTPILOT_MODEL_TEST = '1'
$env:GRANTPILOT_SERVER_TEST = '0'
& $py -m pytest -q tests eval/test_phase3_limits.py --tb=short -rs
Push-Location frontend
npm.cmd test
.\node_modules\.bin\tsc.cmd -b --pretty false
npm.cmd run lint
npm.cmd run build -- --emptyOutDir=false
Pop-Location
```

| Périmètre | Observation locale |
|---|---|
| Pytest, dernier passage | **239 réussis**, 1 ignoré, 0 échec, 109,07 s, un avertissement de dépréciation OpenTelemetry via FastAPI. Inclut les sept contrôles du limiteur et MiniLM réel |
| Intégration Docker facultative | `tests/test_server.py` désactivé car sa clause finale supprime une collection. Serveur existant vérifié en lecture seule |
| Frontend | Vitest 9/9 dans deux fichiers, TypeScript et oxlint code 0, build Vite terminé avec 2 504 modules |
| Corpus | 1 450 points, vecteurs normalisés, UUID, texte, offsets et métadonnées contrôlés. Avertissement du tokenizer sur un segment intermédiaire de 1 293 tokens. Maximum final de 222 sur 256 |
| Recherche | 65 questions principales validées par la CLI, dont 24 agent. Recherche de budget réelle et abstention sur identifiant inexistant |
| MCP réel | Six outils appelés via SDK et sous-processus stdio. Quatre fiches, 11 entrées de pièces pour D4-01. Comparaison RIA/IA vérifiée |
| Profils MCP | elp-01 et elp-04 négatifs avec consortium inconnu. elp-06 satisfait sur les critères évalués, satellite non applicable |
| LangGraph | dat-06, deux tours archivés et appel local `get_funding_call`, 15,75 M€, citation `cluster5.pdf` p. 191 valide |
| Site et Chrome | `python -m grantpilot.serve --host 127.0.0.1 --port 8000`, préchauffage MCP 28,7 s. Explorer, fiche, pièces, profil vide, changement de pays et recalcul négatif observés. Comparaison vérifiée via HTTP et MCP |
| Arrêt | Ctrl+C non relayé par le pseudo-terminal. PID Uvicorn confirmé via `netstat.exe -ano -p TCP`, arrêt ciblé avec `Stop-Process`, port 8000 fermé. Démarrage et arrêt Docker simulés par `--dry-run` uniquement |

**Douze sondes HTTP locales** sur le site, avec `httpx`. HTTP 200 sur santé, liste, fiche,
documents, pays, comparaison et trois profils (vide, Russia, Frnace). HTTP 404 sur topic
inconnu, 422 sur pays de 101 caractères et 503 sur `/api/ask` sans clé. Les échecs amont
et les réservations en cas de timeout ou de quota sont testés par simulation. Aucun incident
réseau réel n’a été provoqué. Les tests avec doubles de modèle n’évaluent pas le LLM.

## H. Historique et portée de l’évaluation

Les [tableaux complets](EVALUATION.md) donnent les valeurs et les dénominateurs.
Les moyennes Recall@1, @3, @5 et MRR@5 ont été recomptées sur les lignes répondables
des huit fichiers de phase 2 et des deux reprises hybrides de phase 3.
L’hybride donne 0,8103 / 0,6440 en R@5 / MRR principal et 0,9062 / 0,7276 sur le réservé.

Pour la génération, `phase3_metrics.run(False)` reproduit exactement l’objet de
`metrics.json` à partir des scores et journaux archivés. Le contrôle conserve les références
du protocole. Sur 15 questions, 13 démarrées, 9 réponses, 4 échecs et 2 non lancées.
Trente appels chat HTTP 200, 0,01350705 USD calculé. Standard 7/9, strict 4/9 avant
et après sur les mêmes neuf questions. Valeurs 4/6, outils 9/9, citations présentes
et concordantes 8/8, pages exactes 3/8, références 33/33, extraits 3/5, refus 1/1.
MCP 20/21, l’erreur correspondant à la fiche inconnue de una-01.
Aucune nouvelle mesure de génération. Les résultats locaux des sections D et G
ne sont pas ajoutés aux données historiques.

## I. Intégrité

Les 70 entrées de `baseline_sha256.json` concordent. Les 117 fichiers de données et résultats
présents initialement sous `data` et `eval` (hors scripts Python et caches de bytecode)
ont été comparés par SHA-256 avant et après. Les trois fichiers non suivis sont inchangés.
`.gitattributes` désactive leur conversion automatique CRLF lors de l’ajout.

| Fichier de phase 3 | SHA-256 initial et final |
|---|---|
| `metrics.json` | `2bc9bb010968e2a5ec55e8fbd2c07d36298db4f51582cd2417c0b41853d3ad7b` |
| `review.csv` | `7862b8414850d36821b6b52c93b128f219adf206d8fc3f66212d4ac99d8e19c9` |
| `review.md` | `2bf7fc915b349083de52869881a6d2e0f1318e42198aeb1e9167fbfc70fd251f` |
| `raw.jsonl` | `15765f98a49279f25abe9f2ac8347da1f5e3bbf0600ce300d50d4a95acde622f` |

```powershell
Get-FileHash -Algorithm SHA256 -Path eval/final_validation/phase3/metrics.json,eval/final_validation/phase3/review.csv,eval/final_validation/phase3/review.md,eval/final_validation/phase3/raw.jsonl
```

Tous les champs communs du contrôle local et de `corpus.json` sont identiques. Le manifeste
historique ajoute deux durées d’ingestion et la version serveur, vérifiée séparément par
HTTP. Aucune réingestion pour reproduire des temps historiques.

## J. Sécurité

Analyse locale de l’historique et des objets accessibles ou détachés via `git rev-list`,
`git cat-file --batch-all-objects` et `git cat-file --batch`. Au premier contrôle étendu,
566 objets dont 467 contenus de fichiers, commits ou tags. Recherche de formats de jetons
usuels, de clés privées, d’identifiants dans les URL et d’affectations sensibles, plus
comparaison en mémoire avec les valeurs locales de clé. Contrôle des fichiers suivis
et candidats, JSON, JSONL, CSV, Markdown et journaux expérimentaux, y compris les copies
locales de résultats. Les correspondances examinées concernent noms de variables,
configuration, exemples vides et tests. Aucun secret confirmé. Cette analyse par motifs
ne garantit pas l’absence d’un format inconnu.

`git check-ignore` confirme l’exclusion du fichier privé, des deux venv, des caches,
de `frontend/node_modules` et d’un fichier temporaire témoin. Les PDF, SQLite, build,
artefacts d’éditeur et répertoire local `.github/` ignoré restent hors des lots proposés.
Aucune valeur secrète exposée par les sondes ni modification d’historique.

## K–M. Soutenance et actions restantes

Suivre les [commandes exactes](DEMO_GUIDE.md) du parcours A. Lire le
[rapport](FINAL_REPORT.md), les [diagrammes](ARCHITECTURE.md) et la
[trame à quatre voix](PRESENTATION_PLAN.md). Avant l’oral, les quatre étudiantes
doivent effectuer les [18 lectures indépendantes](EVALUATION.md), arbitrer les écarts
et conserver les avis initiaux. Ne communiquer aucun résultat humain avant ce travail.
Répéter en 12 minutes, contrôler manuellement la comparaison et le profil complet
D3-24, ouvrir les documents locaux et garder la sortie du rejeu disponible.
Le scénario B exige une autorisation ultérieure distincte.

## N. Lots Git proposés, non exécutés

À exécuter seulement après autorisation de publication. Utiliser les grilles vierges
pour le dépôt et des copies privées pour la notation. Vérifier la branche et les
chemins avant chaque commit. Si les références ont changé depuis le contrôle,
examiner l’écart avant de publier.

```powershell
Set-Location C:\GrantPilot-AI
git status --short --branch --untracked-files=all
git log -1 --oneline
if ((git branch --show-current) -ne 'final-validation') { throw 'Branche inattendue' }
if ((git rev-parse HEAD) -ne 'fa29df2dd82967620da543b6a7dad09a813f19bf') { throw 'Base modifiée' }

git add -- .gitignore src/grantpilot/agent.py src/grantpilot/api.py src/grantpilot/compliance.py src/grantpilot/mcp_client.py tests/test_agent.py tests/test_api.py tests/test_compliance.py tests/test_session.py
git diff --cached --check
git diff --cached --stat
git commit -m "fix: bound MCP evidence and harden profile, citation and API checks"

git add -- .gitattributes eval/final_validation/phase3/metrics.json eval/final_validation/phase3/review.csv eval/final_validation/phase3/review.md
git diff --cached --stat
foreach ($name in 'metrics.json','review.csv','review.md') {
    $path = "eval/final_validation/phase3/$name"
    if ((git rev-parse ":$path") -ne (git hash-object --no-filters -- $path)) { throw "Octets modifiés pour $path" }
}
git commit -m "eval: preserve original phase 3 metrics and review files byte for byte"

git add -- eval/demo_offline.py eval/replay_context.py docs/review/A.csv docs/review/B.csv docs/review/C.csv docs/review/D.csv
git diff --cached --check
git diff --cached --stat
git commit -m "test: add offline MCP demo, token replay and independent review sheets"

git add -- README.md docs/ARCHITECTURE.md docs/EVALUATION.md docs/FINAL_REPORT.md docs/DEMO_GUIDE.md docs/PRESENTATION_PLAN.md docs/FINAL_VALIDATION.md
git diff --cached --check
git diff --cached --stat
git commit -m "docs: prepare technical report, validation and defence guide"
git status --short --branch
git push origin final-validation
Start-Process 'https://github.com/nourbenhassine1904/GrantPilot-AI/compare/main...final-validation?expand=1'
```

Dans GitHub, vérifier `base: main` et `compare: final-validation`. Créer la Pull Request
« GrantPilot AI — validation et démonstration universitaire ». Indiquer les tests,
les six absences historiques et la revue humaine en attente. La fusion reste distincte.
Les espaces de fin de ligne du Markdown archivé doivent être préservés. Le lot d’archives
est donc vérifié octet par octet. Aucun ajout à l’index, commit, push, création de PR
ou fusion pendant cette intervention.

## O. Verdict

**GO AVEC RÉSERVES.** Le catalogue, le corpus, les outils, le graphe et le parcours Web
essentiel sont démontrables localement. Le feu vert porte sur le parcours A avec rejeu annoncé.
La revue humaine, la répétition à quatre et la publication restent ouvertes. Les limites
d’abstention et de citation, la couverture réelle de 9/15 et l’absence de nouvelle mesure
du modèle excluent toute annonce de gain de qualité après correction.

</details>

## Mise à jour `final-polish` (18/12/2026)

Les constats ci-dessus restent ceux de `final-validation` (`e6a9668`) et ne sont pas réécrits. Après finalisation :

- **Tests** — même commande : 274 réussites, 1 test Docker facultatif ignoré. Vitest 12/12 (trois fichiers), TypeScript, oxlint et build Vite réussis.
- **Citations** — alias de documents acceptés seulement s'ils désignent un seul PDF et une page présente dans les preuves ; cas D3-24 analysé et couvert par des tests ; avertissements nombreux regroupés par plages sans être masqués.
- **Dates** — « Which topics close before 2027? » : filtre `deadline_to` au lieu d'un mot-clé ; vérifié avec Ollama (D4-01, D4-03).
- **Modes** — Replay dans le navigateur (9 scénarios, étiquetés), Ollama Local validé en inférence réelle (5 outils sur 6), Groq Live codé et testé hors réseau, non rappelé.
- **Ollama** — `qwen3:4b-instruct`, GTX 1650 4 Go : get_funding_call, search_funding_calls, compare_funding_calls, check_eligibility, list_required_documents réussis avec citations valides (30 s à 4 min) ; search_documents fonctionnel via le client MCP mais non choisi par le modèle. Ces mesures ne sont pas agrégées avec les résultats Groq.
- **Navigateur** — pages servies (HTTP 200) et rejeux vérifiés par l'API ; parcours visuel automatisé impossible (extension Chrome en erreur), captures non régénérées.
- **Livrables** — addendum ajouté au rapport (DOCX et PDF, section 12) et à la soutenance (PPTX et PDF, diapositives 14–15).

Détails : [FINAL_POLISH.md](FINAL_POLISH.md).
