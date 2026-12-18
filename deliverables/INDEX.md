# GrantPilot AI · Soutenance du 18 décembre 2026

## Ce soir

1. **Toutes · 10 min** — [Comprendre le projet](01_COMPRENDRE_GRANTPILOT_AI.md). Expliquer dat-06 à une autre personne sans lire le texte.
2. **En groupe · 5 min** — Ouvrir le [PowerPoint](GrantPilot_AI_Soutenance.pptx) ou sa [copie PDF](GrantPilot_AI_Soutenance.pdf). Répartir les quatre voix avec le [discours](02_DISCOURS_SOUTENANCE.md).
3. **Sur le poste préparé** — Lancer le [parcours local](04_DEMONSTRATION_PAS_A_PAS.md) avec [le lanceur](Start-GrantPilot.ps1) placé dans le dépôt. Répéter les gestes de la diapositive 13.
4. **Ensemble · 12 min** — Faire un passage chronométré, avec transitions à 3, 6 et 9 minutes. Lire ensuite les [40 questions du jury](03_QUESTIONS_REPONSES_PROFESSEUR.md), surtout 19 à 21 et 30 à 40.
5. **Avant de partir** — Revoir les pages 8 à 11 du [rapport PDF](GrantPilot_AI_Rapport_Final.pdf) puis la [checklist](05_CHECKLIST_JOUR_J.md). La [version Word](GrantPilot_AI_Rapport_Final.docx) sert aux modifications éventuelles.

## À projeter ou remettre

Le rapport PDF et les diapositives sont les supports universitaires. Les guides servent à l’équipe. Les mesures du 17 décembre portent sur des générations historiques. Le modèle est rejoué pendant la démonstration. Le site, la recherche, les outils et le moteur de règles s’exécutent localement.

Les captures [catalogue](figures/catalogue.png), [fiche](figures/fiche.png) et [comparaison](figures/comparaison.png) servent en cas de panne. Les graphiques sont disponibles séparément pour le [rappel](figures/recall.png), le [MRR](figures/mrr.png), la [campagne](figures/campagne.png), les [citations](figures/citations.png), le [contexte](figures/contexte.png) et les [tests](figures/tests.png).

Les liens vers docs et eval dans les guides supposent le dépôt complet. L’archive de lecture ne contient ni les PDF sources ni les données locales de l’application. Ne pas y lancer le script hors de son emplacement dans le dépôt.

## Mise à jour de clôture

Le rapport et la figure des tests décrivent la vérification initiale. Version finale (`final-polish`, 18/12/2026) : **274 réussites Python et un test ignoré**, 12 tests frontend. Le rapport et les diapositives comportent un addendum (section 12, diapositives 14–15) sur les modes Replay, Ollama et Groq et les essais Ollama réels. Utiliser le [guide actualisé](04_DEMONSTRATION_PAS_A_PAS.md) sur le port 18210. Le mode par défaut reste Replay, sans génération live.

L’essai Live unique sur D4-01 a confirmé 15,75 M€ et la page 191 via le formulaire React testé sous Vitest. Il est distinct des neuf réponses historiques de décembre. Aucun autre appel n’est nécessaire pour la soutenance. Vérifier le rendu dans Chrome et sur le projecteur avant l’oral.
