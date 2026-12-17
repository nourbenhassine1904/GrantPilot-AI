# Phase 4B — benchmark Groq réel (2026-11-24) : **incomplet, 37/50 questions**

Modèle `openai/gpt-oss-20b`. Run autorisé : 50 questions, 160 appels au maximum (retries compris), 0,20 USD au maximum.
Aucun code du système n'a été modifié **pendant** le run. Après le run, j'ai corrigé une erreur de **notation**
(détection des extraits, §6). Les scores d'origine restent dans `raw.jsonl` et `summary.json` ; les variantes
recalculées hors ligne sont dans `rescored_offline.json`.

Légende :
- **[AUTO]** : règle automatique ;
- **[AUTO-RECALCULÉ]** : même réponse Groq, notation corrigée hors ligne ;
- **[REVUE ASSISTANT]** : lecture par Claude, **pas** une revue humaine ;
- **[HUMAIN À FAIRE]** : à remplir dans `human_review.csv`.

## 1. Exécution et coût [AUTO]

| | Valeur |
|---|---|
| Arrêt | **plafond de 160 appels atteint**, ce qui est le comportement attendu du garde-fou |
| Questions terminées | **37/50** (23 historiques sur 24, 14 nouvelles sur 26) |
| Erreur d'exécution | una-04 : erreur 429 après 3 tentatives |
| Interrompue | amb-01, par le plafond |
| **Non lancées** | amb-02, amb-03, oot-01 à oot-09 (**11**) |
| Appels au modèle | 160 = **82 réussis + 78 refusés (HTTP 429)** |
| Tokens | 176 216 en entrée (dont 46 848 en cache) ; 15 696 en sortie |
| **Coût réel** | **0,01793 USD** (0,075 / 0,30 USD par M de tokens, console.groq.com/docs/models ; le cache est facturé au plein tarif d'entrée, donc borne haute) |
| Coût par question terminée | 0,00048 USD ; environ 4 500 tokens en entrée et 409 en sortie |
| Latence active (modèle + outils, attente 429 exclue) | p50 1,26 s ; p95 2,32 s ; max 2,47 s |
| Latence murale | p50 31,4 s ; p95 52,4 s, dominée par les pauses après les 429 |

**Cause de l'arrêt** : le compte Groq est limité à **8 000 tokens par minute** (message 429), et non aux 250K
indiqués dans la documentation pour les comptes payants. Mon harnais réessayait après 10 s puis 20 s, ce qui est
trop court pour une fenêtre d'une minute : **78 tentatives ont été perdues**. Elles n'ont rien coûté, mais elles ont
consommé le plafond d'appels. C'est une erreur de conception de **mon harnais**, pas du système.
Le budget, lui, n'a jamais été proche de la limite (9 % utilisés).

## 2. Résultats automatiques [AUTO] (37 questions terminées)

| Métrique | Valeur |
|---|---|
| Questions réussies (règles R1-R4) | **23/37** |
| Questions réussies (notation stricte) | **16/37** |
| Choix d'outil | 0,919 (n = 37) |
| Succès des appels MCP | 41/42 ; la seule erreur est attendue (topic inexistant `HORIZON-CL5-2028-01-D4-01`, una-01, refus correct ensuite) |
| Citation présente (ID + page) | 0,743 (n = 35) |
| Pages dans les preuves des outils (contrôle du système) | **1,000** (n = 35) |
| **Pages exactes (strict)** | **0,629** (n = 35) |
| Références existantes (document et page réels) | 0,971 (n = 34) ; un document cité inexistant : « General Annex 13 » (elp-03) |
| Valeurs exactes | 0,862 (n = 29) ; **0,966 après normalisation** de l'orthographe des statuts [AUTO-RECALCULÉ] |
| Extraits vérifiés | 0 contrôlé (bug de notation) ; **2/4 après correction** [AUTO-RECALCULÉ] |
| Refus corrects (heuristique) | 2/2 (una-01, una-06) |
| Affirmation « éligible » dans une réponse | 0 détectée |
| Confiance déclarée par l'agent | high 35, partial 1, insufficient 1 |

### Par catégorie (non exclusives)

| Catégorie | Terminées | Réussies | Strict |
|---|---|---|---|
| Appels (dates, budgets, TRL) | 18 | 13 | 12 |
| Éligibilité | 11 | 5 | 1 |
| Documents à préparer | 7 | 4 | 2 |
| Outils MCP du catalogue ou de conformité | 37 | 23 | 16 |
| Plusieurs informations | 5 | 3 | 1 |
| Ambiguës | 2 sur 5 prévues | 2 | 0 |
| **Hors documents** | **2 sur 12 prévues** | 1 | 1 |

**Hors documents et ambiguës sont essentiellement non mesurées** : 10 des 12 questions hors corpus et 3 des 5
questions ambiguës n'ont pas tourné. Le comportement de refus n'est donc **toujours pas établi**.

### Avant/après sur les questions historiques (mêmes attentes, 23 questions comparables)
- **16/23 réussies** aujourd'hui, contre 18/24 le 2026-11-16 (non comparable strictement : una-04 n'a pas tourné).
- **Corrections validées** : dat-02, dat-04 et dat-06 passent maintenant (échec → réussite). C'est la première
  mesure complète après les corrections.
- Régressions apparentes : eli-10, tec-04, mul-01 et una-06. Leurs causes sont détaillées en §4 ; la plupart
  sont des problèmes de format ou de choix d'outil, pas des valeurs fausses.

## 3. Problèmes connus : questions concernées et conséquences

### 3.1 Un critère « non applicable » affiché SATISFIED
- **Questions concernées [AUTO]** : elp-01 (plan d'égalité pour une entité russe) et elp-06 (Copernicus sans données satellite).
- **Conséquence [REVUE ASSISTANT]** : dans les deux cas, l'agent a corrigé l'affichage en écrivant « SATISFIED (not applicable) »
  ou « SATISFIED (non applicable) ». L'utilisateur n'est donc pas trompé ici. Mais le statut global d'elp-06
  (SATISFIED) **compte bien ce critère non applicable comme satisfait**.
- Le détecteur automatique n'a reconnu que la version anglaise (elp-01) ; elp-06 est écrit en français.

### 3.2 Contrôle de citation de l'agent trop permissif
- **[AUTO]** : sur 90 citations, le contrôle du système en a rejeté **0**.
  - 12 questions citent une page acceptée par le système mais qui n'est pas la page de la preuve.
  - **13 questions affichent une confiance « high » alors que la règle stricte échoue sur les pages.**
- **[REVUE ASSISTANT]** sur ces 13 questions :
  - **Erreurs réelles** (page qui n'appuie pas l'affirmation, et que le système a quand même acceptée) :
    - mul-02 : TRL de D3-24 cité p. 109 au lieu de p. 172 ;
    - elp-03 : règle du consortium citée p. 190, page de la restriction sur la Chine.
  - **Faux positifs de la règle stricte** : elp-01/04/05/06/07, doc-04 et doc-05. Ce sont des réponses multi-critères
    qui citent légitimement une page par critère. La règle « pages citées ⊆ pages attendues » est **inadaptée**
    aux réponses de type rapport complet. La métrique `pages_exact` sous-estime donc la qualité sur ces questions.
  - doc-07 : la page citée (p. 17) appuie bien la citation reproduite, mais l'exemption PME est en p. 18. Réponse correcte, page incomplète.
- **Conséquence** : le niveau de confiance « high » de l'agent **ne garantit pas** que chaque page appuie l'affirmation qui la précède.

## 4. Analyse des échecs

| Question | Cause | Nature |
|---|---|---|
| dat-10, dat-11, eli-10 | Cite `(cluster5.pdf, p. N)` au lieu de `(topic_id, p. N)`. Valeur et page correctes (ex. dat-11 : 5,25 M EUR, p. 191) | format, pas d'erreur factuelle [AUTO] |
| mul-01, tec-04, doc-01, doc-02, mul-03 | `citation_present` échoue : l'identifiant du topic n'est pas répété à côté de la page ; pages correctes | format [REVUE ASSISTANT] |
| eli-10 | `check_eligibility` utilisé au lieu de `get_funding_call` ; réponse correcte avec citation verbatim p. 191 | choix d'outil hors attentes, résultat fidèle |
| dat-10, una-06 | `search_funding_calls` au lieu de `get_funding_call` ; una-06 refuse correctement | les attentes sont peut-être trop strictes [HUMAIN À FAIRE] |
| **elp-01** | **Arguments inventés** : `consortium_countries: ['Russia']`, `organisation_type: 'other'` pour une « SME ». L'agent étiquette aussi « Country eligibility NOT SATISFIED » alors que l'outil renvoie `funding_country = INDETERMINATE` | **erreur réelle** : fidélité des arguments et des statuts |
| **elp-04** | **Consortium inventé** `['Spain']`, d'où un « Consortium NOT SATISFIED » **fabriqué** et présenté à l'utilisateur | **erreur réelle grave** |
| elp-02, elp-03, elp-04 | `values_correct` : écrit « NOT SATISFIED » ou « does not meet » au lieu de `NOT_SATISFIED` | artefact de notation (normalisé : seul elp-03 reste, sans libellé de statut) |
| elp-03 | Document cité « General Annex 13 », qui n'existe pas | **erreur réelle de format de citation** |
| elp-06 | Répond en **français** à une question en anglais (la consigne demande la langue de la question) | défaut réel, mineur |
| mul-02 | TRL de D3-24 cité p. 109 | **page erronée** acceptée par le système |
| doc-06 | Extrait « for lump-sum grant proposals… » **non verbatim** (le PDF dit « For lump sum ») ; ajoute aussi « which is not the case for this topic », **qu'aucun document n'appuie** | **erreur réelle** (citation modifiée, inférence non sourcée) |
| tec-04 | Extrait non trouvé par la vérification stricte : c'est le post-traitement de `agent.py` (tirets Unicode → « - ») qui a modifié le tiret | faux négatif, causé par le système |

Arguments de `check_eligibility` [REVUE ASSISTANT] : sur 9 appels, **2 contiennent des faits de profil inventés**
(elp-01, elp-04). Un troisième est discutable (eli-10 : `organisation_type: public_body` pour le JRC).
La consigne « only the profile facts the user gave » n'est **pas respectée de façon fiable**.

## 5. Revue humaine [HUMAIN À FAIRE]
`human_review.csv` contient 39 lignes. Pour chacune, il faut renseigner : fidélité, complétude, absence
d'affirmation d'éligibilité, refus correct le cas échéant. **Aucune** n'est remplie.
Les questions prioritaires sont elp-01, elp-04, doc-06, mul-02 et elp-03.

## 6. Correction de la notation (hors ligne, après le run)
`agent_eval.citation_checks` cherchait la chaîne littérale « p. N » après un extrait cité. Or le modèle écrit
« p. N » (espace insécable fine), donc **aucun extrait n'était contrôlé**. Correction : une regex `\s`, avec
un test de non-régression (`test_quote_check_accepts_the_narrow_no_break_space_models_write_after_p`).
Résultat sur les mêmes réponses : 0 → 4 extraits contrôlés, dont 2 vérifiés.

## 7. Ce qui reste non mesuré
- 11 questions non lancées : **10 des 12 questions hors corpus** et 3 questions ambiguës ou multi-informations (amb-01 interrompue).
- una-04 : refus non mesuré (erreur 429).
- Revue humaine : entièrement à faire.

## 8. Pour terminer le run (nouvelle autorisation nécessaire)
Les 13 questions restantes représentent environ 35 à 45 appels réussis, soit environ **0,006 à 0,008 USD**
d'après le coût observé (0,00048 USD par question). Pour ne plus perdre d'appels sur les 429, le harnais devrait :
- espacer les appels pour rester sous 8 000 tokens/min (environ 1 appel toutes les 20 s) ;
- attendre la durée indiquée par Groq avant de réessayer.

Plafond proposé : **60 appels, 0,02 USD**. Rien n'a été envoyé.

## Fichiers
- `raw.jsonl` : par question, la réponse complète, les traces MCP (arguments et résultats complets),
  l'usage par appel, le coût, la latence, les scores et les analyses
- `model_calls.json` : les 160 appels (tokens, cache, tokens de raisonnement, coût cumulé, erreurs)
- `summary.json` : métriques automatiques d'origine
- `rescored_offline.json` : variantes recalculées
- `errors.json` : erreurs d'exécution, questions non lancées, 429, erreurs MCP
- `human_review.csv`, `run.log`

Reproduire (Groq, payant) : `python eval/groq_benchmark.py --out <dossier> --max-calls 160 --budget 0.20`.
Puis, hors ligne : `python eval/groq_run_rescore.py <dossier>`.
