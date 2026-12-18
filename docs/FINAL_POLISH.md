# Finalisation `final-polish` (18/12/2026)

Branche créée depuis `origin/handoff/local-llm-ui` (`c98cffe` = `final-validation` `e6a9668` + 33 fichiers expérimentaux de Nour).
`main` et `final-validation` ne sont pas modifiées. Aucun résultat historique n'a été réécrit.

## 1. Citations — cas D3-24 observé en Groq Live

Question : *What are the requirements of HORIZON-CL5-2027-02-D3-24?* Deux citations signalées « Unknown document or topic ».
Vérification directe dans les PDF :

| Citation du modèle | Source réelle | Verdict |
|---|---|---|
| `(Cluster 5, p. 109)` | `cluster5.pdf` p. 109 : « Legal entities established in China are not eligible to participate in both RIAs and IAs… under this destination » | **Alias informel**, page et document corrects |
| `(General Annex B, p. 172)` | `general_annexes.pdf` ne compte que **44 pages**. Le texte (contrôle par la Chine, Copernicus/Galileo pour les données satellitaires, TRL 7-8) est sur **`cluster5.pdf` p. 172**, page du topic qui renvoie à l'annexe B | **Erreur d'attribution documentaire** |

Les affirmations elles-mêmes (Chine, satellites, TRL 7-8, conditions générales en annexe B) sont présentes dans les passages ;
c'est l'attribution du document qui était fausse.

Corrections (`src/grantpilot/agent.py`) :

- Prompt : citer uniquement l'identifiant du topic ou le nom exact du fichier (`cluster5.pdf`) ; une page de topic qui mentionne une annexe reste une page du topic.
- `resolve_ref` : un alias n'est accepté que s'il désigne **un seul** PDF du corpus ; « General » (annexes ou introduction) reste ambigu et non résolu.
- Un alias accepté reste soumis au contrôle de page : si la page n'est pas dans les preuves renvoyées pour ce document, le problème indique d'où vient réellement la page, **sans corriger la citation**.
- Validité de la référence ≠ support factuel : le niveau « high » et le tableau de preuves (« Cited, page in evidence ») précisent que seules les références, citations exactes et chiffres sont vérifiés.
- Tests de régression : citation canonique, alias ambigu, document inconnu, mauvaise page, réponse sans preuve, cas D3-24 (`tests/test_agent.py`).

Limite connue : une plage `pp. 109–172` écrite par le modèle (rejeu mul-02) est développée en 64 pages, dont 62 hors preuves ; l'avertissement est correct mais long.

## 2. Modes de génération

| Mode | Lancement | État vérifié |
|---|---|---|
| **Replay** | `Start-GrantPilot.ps1 -Mode Replay` | **Validé navigateur/API** : 9 scénarios enregistrés (Groq `openai/gpt-oss-20b`, 17/12/2026), outils MCP + LangGraph + contrôles exécutés à chaque rejeu ; dat-06, elp-06, eli-09 en confiance haute, mul-02 partielle. Étiquette « not a live generation » sur chaque réponse. |
| **Ollama Local** | `Start-GrantPilot.ps1 -Mode Ollama` | **Validé en inférence réelle, avec limites** (voir §3). |
| **Groq Live** | `Start-GrantPilot.ps1 -Mode Groq` | Code et tests (429 + Retry-After, 504, 503, 2 reprises bornées). **Aucun appel Groq effectué pendant cette finalisation** : en attente de confirmation de l'offre gratuite et d'autorisation. |

Aucun mode ne bascule seul vers un autre fournisseur. En mode live sans fournisseur explicite, le code reste local (Ollama).

## 3. Ollama — mesures réelles

Poste : Intel i5-10300H, 15,8 Go RAM (1,3–2,7 Go libres), GTX 1650 Max-Q 4 Go, Ollama 0.40.22.
Modèle : `qwen3:4b-instruct` (Q4_K_M, 2,5 Go, capacité `tools`), réparti 78 % GPU / 22 % CPU, contexte 8 192.
Le seul modèle préinstallé (`R4C3R/qwen2.5-7b-instruct-heretic`, 4,7 Go, variante communautaire sans garde-fous) n'a pas été retenu : il dépasse la VRAM.

| Outil MCP | Question | Résultat | Source |
|---|---|---|---|
| get_funding_call | dat-06 | réussi, 85–87 s, 1/1 citation valide, high | `eval/results/ollama/qwen3-4b-local*` |
| search_funding_calls | « Which topics close before 2027? » | réussi après correctif, 109 s, D4-01 et D4-03, citation valide, high | essai API |
| compare_funding_calls | mul-02 | réussi, 89–101 s, 2/2, high | benchmark `tools` |
| check_eligibility | elp-01 | timeout à 180 s ; réussi à 300 s (242 s, 5/5, high) | benchmark `tools` |
| list_required_documents | doc-04 | timeout pendant le démarrage parallèle de l'application ; réussi ensuite seul (228 s, citations valides, high) | essai API |
| search_documents | oot-01, tec-01, taux de financement | **non démontré avec le modèle** : il répond sans appeler d'outil, les garde-fous retiennent la réponse. L'outil lui-même répond via le client MCP direct (résultats hybrides general_annexes.pdf / cluster5.pdf). | essai API + client MCP |

Conclusion : 5 outils sur 6 démontrés avec Ollama en conditions réelles, citations vérifiées. Latence 30 s à 4 min :
utilisable en démonstration pour une question simple, pas pour une campagne de 50 questions sur ce poste.
Les fichiers `eval/results/ollama/` sont exclus du dépôt par `.gitignore` (métadonnées du poste) ; les chiffres ci-dessus en sont tirés.
Les métriques Ollama ne sont pas fusionnées avec les résultats Groq historiques.

## 4. Interface

- Assistant : bandeau de mode (Groq Live / Ollama Local / Replay), statut MCP, questions suggérées, scénarios Replay
  exécutables dans tous les modes, commandes d'activation d'un mode live au lieu de la page vide « Live generation is disabled ».
- Tableau de preuves : alias affiché avec le document résolu ; libellé « page in evidence ».
- Dashboard : budget indicatif par topic lu depuis `GET /calls`, périmètre réel (4 topics, 3 PDF), chaîne de traitement.
- React Bits : adaptations légères de Nour (FadeContent, SpotlightCard), licence MIT + Commons Clause dans `frontend/public/react-bits-license.txt`, avec reduced-motion.

## 5. Validation

- Python : `pytest tests eval/test_phase3_limits.py` → **274 réussis, 1 ignoré** (test Docker volontairement désactivé).
- Frontend : Vitest **12/12**, TypeScript et oxlint sans erreur, build Vite réussi.
- Qdrant : `grantpilot_minilm_v1`, 1 450 points, 384, Cosine, vert. SQLite : 4 topics.
- Application lancée via le lanceur en modes Replay puis Ollama ; `/`, `/explorer`, `/compare`, `/assistant` → 200 ; 4 rejeux et 5 questions live exécutés via l'API.
- Livrables : addendum section 12 du rapport (DOCX, PDF 13 pages) et diapositives 14–15 de la soutenance (PPTX 16 diapositives, PDF 16 pages), relus après génération.

## 6. Limites restantes

- Groq Live non rappelé pendant la finalisation : en attente de la confirmation de l'offre gratuite dans le compte Groq.
- `search_documents` non choisi par le modèle local 4B.
- Contrôle navigateur automatisé indisponible (extension Chrome en erreur) : pages vérifiées par HTTP et API, pas par un parcours visuel scripté ; captures d'écran non régénérées.
- Rapport et soutenance : addendum ajouté, sections historiques inchangées (outil de bureautique absent du poste pour une refonte complète).
- Évaluation de génération limitée aux questions documentées, sans revue humaine indépendante complète.
- Aucune dépense engagée pendant la finalisation (0 USD).
