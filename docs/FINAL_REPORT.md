# GrantPilot AI

TEK-UP · ING-5-J-SDIAF-B · Groupe 5

AI Engineering · Rapport de projet

Recherche documentaire et préanalyse des candidatures Horizon Europe

Nour Ben Hassine · Hadir Felli · Nouhe Ben Khelil · Nouha Briki

Enseignant du module · Nadjib Bendaoud

Soutenance du 18 décembre 2026 · Mesures arrêtées au 17 décembre 2026

## 1. Distinguer le budget du sujet et celui du projet

### Résumé

Une équipe qui étudie le sujet Smart Buildings lit deux montants dans la même fiche. Le programme prévoit 15,75 M€ au total et environ 5,25 M€ de contribution européenne par projet. Confondre les deux change le projet que l’équipe envisage. GrantPilot AI associe chaque montant à son champ et à sa page physique. Il permet ensuite de comparer des sujets et de contrôler certaines conditions déclarées par le candidat.

Le prototype combine un catalogue de quatre sujets, une recherche sur 406 pages et un agent capable d’appeler six outils. Sur les questions principales disposant de preuves, la recherche hybride retrouve en moyenne 81,03 % des preuves attendues parmi cinq passages. Lors de la dernière campagne, neuf questions sur quinze ont reçu une réponse. Seules trois des huit réponses soumises au contrôle de pages satisfont son critère strict. La vérification documentaire reste donc centrale.

### Problématique et objectifs

Comment relier une question libre à une condition vérifiable quand le calendrier figure dans un tableau commun, le budget dans la fiche et les exceptions dans des annexes ? Le programme Horizon Europe 2026–2027 sert de terrain d’étude. Un appel regroupe plusieurs sujets, appelés topics dans le programme. Chaque sujet a son propre identifiant. Une date peut dépendre de l’appel tout entier.

### Besoins et périmètre

Une chercheuse veut repérer les échéances. Une responsable de montage doit comparer les types d’action et les pièces à préparer. Un responsable administratif doit distinguer une incompatibilité documentée d’une donnée manquante. Ces besoins conduisent à trois exigences vérifiables. Chaque valeur du catalogue doit avoir une preuve, chaque décision doit montrer ses limites et les fonctions structurées doivent rester utilisables lorsque le modèle distant est indisponible.

Le système ne soumet aucune candidature. Il traite des documents anglais conservés localement. Le cas Smart Buildings est clos au jour de la soutenance. Il permet de tester la traçabilité sur une date passée.

> Commission européenne, Cluster 5, p. 31–32 et 191. Sujet HORIZON-CL5-2026-09-D4-01.

## 2. Architecture et circulation des données

### Deux représentations du même dossier

Les fiches de quatre sujets choisis dans le Cluster 5 répondent aux demandes précises. La recherche textuelle couvre aussi les passages qui n’ont pas de champ structuré, par exemple une exception dans les annexes. Cette séparation évite de demander au modèle de recalculer un budget déjà extrait.

| Chemin | Traitement | Résultat consultable |
|---|---|---|
| PDF du Cluster 5 | Tables et motifs, vérification des citations | SQLite, quatre fiches et preuves par champ |
| Trois PDF | Pages, passages, embeddings MiniLM | Qdrant, vecteurs et texte paginé |
| Profil et sujet | Règles, citations revérifiées sur disque | Critères, inconnues et statut indicatif |
| Question libre | LangGraph, modèle et outils MCP | Réponse, sources, actions et contrôles |

### Du navigateur aux sources

React envoie les demandes à FastAPI. Pour une fiche, l’API interroge SQLite directement. Pour une comparaison, elle rapproche les mêmes champs par identifiant. Pour un profil, elle appelle le moteur de règles. Ces trois parcours n’exigent aucune génération. La voie conversationnelle transmet la question à l’agent. Celui-ci peut consulter le même catalogue, les règles ou les passages au moyen du protocole MCP.

L’API ouvre une session MCP dans un sous-processus. Une tâche conserve cette session et effectue une première recherche pour charger MiniLM et construire l’index lexical. Les routes du catalogue restent accessibles pendant le préchauffage. Si le sous-processus s’interrompt, une demande ultérieure peut rouvrir la session.

### Exemple de décision d’architecture

Pour comparer D4-01 et D4-03 de l’appel 2026-09, la date seule ne discrimine pas les deux sujets. Le tableau conserve la date commune et distingue une action de recherche et d’innovation d’une action d’innovation. La page du champ reste accessible pour expliquer cette différence. Une nouvelle version du programme exige de contrôler séparément la fiche et l’index qui en dépendent.

> Modules serve.py, api.py, catalog/, compliance.py et mcp_client.py dans src/grantpilot. Diagrammes dans docs/ARCHITECTURE.md.

## 3. Du PDF au passage indexé

### Corpus et couverture

Le manifeste enregistre les empreintes SHA-256 et les versions logicielles. La page est comptée depuis le début du fichier PDF, à partir de 1. Une référence doit donc identifier aussi le document. La page 17 des annexes et celle du Cluster 5 n’ont pas le même objet.

| Volume du programme 2026–2027 | Pages représentées | Passages |
|---|---:|---:|
| Introduction générale | 14/14 | 61 |
| Climat, énergie et mobilité | 348/348 | 1 200 |
| Annexes générales | 44/44 | 189 |
| Ensemble | 406/406 | 1 450 |

La présence d’un passage sur chaque page ne prouve pas que chaque cellule de tableau a été correctement lue. C’est pourquoi le catalogue garde des extraits vérifiables, distincts des fragments destinés à la recherche.

### Découpage et représentation

PyMuPDF extrait le texte trié page par page. Le séparateur récursif de LangChain vise au plus 220 tokens de MiniLM et un recouvrement de 32. Le chevauchement réduit le risque de couper une condition en deux. Le maintien des limites de page facilite la citation mais peut isoler la suite d’un tableau. Le maximum observé avec les marqueurs spéciaux est de 222 tokens pour une capacité de 256.

Le modèle all-MiniLM-L6-v2 calcule sur CPU un vecteur normalisé de 384 composantes par passage. La question est encodée dans le même espace. La proximité cosinus permet de retrouver des formulations voisines. Elle est moins adaptée à deux références techniques qui diffèrent d’un caractère.

### Stockage et mise à jour

Qdrant conserve le texte, la source, la page, l’identifiant déterministe et la position de départ avec le vecteur. Une réindexation peut réécrire les points de même identifiant. Après envoi des nouveaux points, le code retire les anciens identifiants de la même source qui sont devenus obsolètes. Une mise à jour doit donc contrôler les passages périmés, les correspondances annotées et le catalogue avant de changer de collection. La collection finale reste séparée de l’ancienne série de 61 points.

> Manifeste eval/final_validation/corpus.json. Extraction et stockage dans documents.py, embeddings.py et index.py.

## 4. Recherche hybride et génération augmentée

### Trois façons de trouver un budget

Une recherche dense rapproche « contribution » et « funding » même quand les mots diffèrent. BM25 pondère les termes selon leur rareté et leur fréquence, en tenant compte de la longueur du passage. Les paramètres utilisés sont k₁ = 1,5 et b = 0,75. Le texte lexical est enrichi des identifiants de section. Ainsi, une phrase de budget située sous un titre peut être retrouvée par le numéro du sujet même si elle ne le répète pas.

Le système détecte un identifiant d’appel ou de sujet dans la demande et restreint les candidats à la section correspondante. La recherche vectorielle collecte jusqu’à 50 candidats, ou 200 lorsque le filtre intervient. La fusion RRF additionne, pour chaque liste où le passage apparaît, 1 / (60 + rang). Un passage classé deuxième et quatrième reçoit 1/62 + 1/64. Les rangs évitent de comparer directement un cosinus et un score lexical.

### Filtrage et abstention

Un identifiant absent peut conduire à une liste vide. Après fusion, un seuil de 0,25 s’applique au meilleur cosinus disponible dans les candidats retenus. Sur les douze questions sans réponse, une seule est correctement écartée. Le système rejette aussi une question documentée sur 90, hld-13. Un score suffisant laisse donc passer de nombreux voisins trompeurs.

### RAG et limites de la preuve

La génération augmentée par recherche, ou RAG, fournit des passages à un modèle au moment de la question. La chaîne en ligne de commande vérifie les identifiants de passages. La voie agentique peut choisir un outil structuré ou appeler la recherche hybride. Une réponse du catalogue ne démontre donc pas que la recherche vectorielle a été utilisée.

Le dispositif exploite le modèle de génération existant. Aucun ajustement de ses poids par fine-tuning n’a été réalisé. Ce choix permet de rattacher l’actualisation des documents à l’indexation. Le fine-tuning était facultatif selon les instructions du module. Aucune comparaison avec un modèle ajusté n’est revendiquée.

> Implémentation dans hybrid.py, index.py et rag.py. Cas sans réponse dans eval/final_validation/phase3/abstention.json.

## 5. Agent, appels d’outils et contrôle des résultats

### Ce que décide le modèle

La configuration de référence utilise openai/gpt-oss-20b servi par Groq. LangChain fournit notamment les messages, le découpage documentaire et l’interface de modèle. LangGraph conserve l’état des messages et dirige la boucle. Quand le modèle demande un outil, il produit un nom et des arguments structurés. Le client MCP transmet l’appel au serveur local par entrée et sortie standard. Le résultat revient au modèle dans un message d’outil. En l’absence de nouvelle demande d’outil, le graphe termine sa boucle.

| Outil MCP en lecture seule | Demande et preuve retournée |
|---|---|
| search_funding_calls | Filtrer le catalogue par mot, date ou action et lister les sujets. |
| get_funding_call | Obtenir une fiche par identifiant de sujet, avec ses citations. |
| compare_funding_calls | Aligner les champs et pages de plusieurs sujets. |
| check_eligibility | Évaluer un profil déclaré et expliquer les critères. |
| list_required_documents | Lister les pièces, les étapes et leurs justifications. |
| search_documents | Chercher des extraits paginés, au plus huit par appel. |

### Ce que vérifie le programme

Le graphe est borné à douze étapes de récursion. Le serveur expose les schémas et valide les arguments. Une erreur d’outil reste observable dans la trace. Les sources sont construites depuis les retours effectivement communiqués. Après la boucle, le code examine les identifiants cités, les pages, les intervalles et certains extraits ou chiffres. Une page réelle peut néanmoins appuyer un autre champ.

Pour dat-06, le premier tour enregistré demande la fiche. L’outil lit réellement SQLite. Le second tour enregistré donne 15,75 M€ et cite la page 191. La vérification de la page réussit. Le niveau de confiance élevé décrit des contrôles franchis. Il ne donne aucune probabilité de vérité et ce rejeu ne teste pas une nouvelle décision du modèle.

> Modules agent.py, mcp_client.py et mcp_server.py. Rejeu reproductible par eval/demo_offline.py.

## 6. Interface, conformité et gestion des erreurs

### Le parcours Smart Buildings

Le site sert le build React et TypeScript avec l’API sous /api. Funding Explorer présente le calendrier, les budgets et les pages sources. Compare Opportunities aligne deux fiches ou plus. L’onglet Assistant exige un accès à la génération. Il reste hors du parcours local de soutenance.

![Fiche réelle de D4-01 avec les deux montants et leurs pages](../deliverables/figures/fiche.png)

### Une décision limitée aux faits disponibles

Le formulaire vide laisse un résultat indéterminé. Avec Russia, la restriction de participation conduit à un résultat défavorable. Une faute comme Frnace n’autorise aucune déduction sur le pays. Un échec explicite prime sur une inconnue. Les conditions sans objet sont écartées. Une condition sans preuve vérifiée reste indéterminée. Une modification du formulaire efface le résultat précédent pour éviter d’afficher un verdict périmé.

### Protection des échanges

FastAPI valide les entrées. Une fiche inconnue donne 404, un profil invalide 422 et l’absence de clé sur /api/ask 503. Les erreurs exposées sont limitées. Le client MCP local écarte la clé du fournisseur. Le catalogue utilise des requêtes paramétrées. Une génération distante peut transmettre des données du profil. La démonstration emploie des exemples fictifs et désactive le chargement des secrets.

> Capture locale de Funding Explorer. Voir frontend/src/pages, api.py, compliance.py et les annexes générales, p. 10–17.

## 7. Protocole expérimental et classement

Le jeu principal comporte 65 questions, dont 58 avec preuve. Le jeu réservé en comporte 37, dont 32 avec preuve. Les 12 autres servent à étudier l’abstention. Les dix fichiers de classement ont été recomptés par question. Les deux reprises hybrides confirment les valeurs. Les scores ci-dessous précèdent le seuil de rejet.

![Figure 1. Part moyenne des preuves retrouvées dans les cinq premiers passages](../deliverables/figures/recall.png)

Le rappel est la fraction des preuves attendues retrouvées, moyennée par question. Si une preuve parmi plusieurs suffit selon l’annotation, le résultat est binaire. L’hybride filtré trouve au moins une preuve pour 50/58 et 29/32. Ce taux diffère du rappel moyen. Sans filtre, la fusion donne 46,55 % et 64,06 %.

![Figure 2. Rang réciproque moyen du premier résultat pertinent](../deliverables/figures/mrr.png)

Le MRR@5 attribue 1/rang à la première preuve, ou zéro au-delà de cinq. BM25 devance l’hybride sur le principal, 0,6974 contre 0,6440. Sur le réservé, l’hybride atteint 0,7276. Le choix dépend de la priorité accordée à la couverture ou au premier résultat. Les deux jeux ont déjà été consultés durant le développement.

> Sources des figures 1 et 2 dans eval/final_validation/main et heldout. Mesures et règles de calcul dans docs/EVALUATION.md.

## 8. Campagne de génération historique

Les 50 questions agent regroupent 24 cas du premier jeu et 26 cas complémentaires. Les chevauchements ramènent l’ensemble des trois fichiers à 119 formulations distinctes. En novembre, 41 réponses sur 50 avaient été produites. La campagne du 17 décembre porte sur un sous-ensemble de régression et précède les dernières corrections.

![Figure 3. Bilan des quinze questions prévues](../deliverables/figures/campagne.png)

Sur treize démarrages, neuf réponses ont abouti, soit 69,23 % des démarrages et 60 % du plan. Trois requêtes ont dépassé le contexte, une a atteint le plafond de 30 appels. Deux questions sont restées en attente. Le score standard est de 7/9 et le score strict de 4/9, inchangés sur les neuf paires historiques. Les outils sont bien choisis sur 9/9. MCP réussit 20 appels sur 21, dont 12/13 pour les réponses livrées.

![Figure 4. Quatre contrôles distincts des citations](../deliverables/figures/citations.png)

Les 33 références existent. Le contrôle de pages accepte une alternative autorisée mais pénalise une page en trop. Il réussit sur 3/8. Les valeurs attendues sont retrouvées dans 4/6 cas et le seul refus évaluable est correct. Le temps médian atteint 124,154 s, attente comprise. Les 67 749 tokens entrants et 5 527 sortants donnent 0,01350705 USD aux tarifs du protocole, pour 30 appels de chat.

> Figures 3 et 4 établies à partir de eval/final_validation/phase3/metrics.json, raw.jsonl et protocol.json.

## 9. Lecture critique des neuf réponses

Évaluation documentaire assistée par IA, réalisée en deux passes sur les réponses historiques. Elle ne constitue pas une évaluation humaine indépendante.

### Méthode

La première passe a comparé faits et pages aux PDF. La seconde a examiné les omissions, les qualifications et les conclusions. Le même agent, qui connaissait les résultats automatiques, a arbitré les écarts en revenant aux preuves. Chaque critère reçoit 0 pour incorrect, 1 pour partiel ou 2 pour satisfaisant. Les six absences sont exclues. Aucune citation n’est requise pour le refus sans passage de una-01.

| Critère | Points applicables | Réponses satisfaisantes |
|---|---:|---:|
| Exactitude factuelle | 14/18 | 5/9 |
| Pertinence et complétude | 16/18 | 7/9 |
| Fidélité aux preuves | 15/18 | 6/9 |
| Citations | 11/16 | 4/8 |
| Prudence ou abstention | 14/18 | 5/9 |

### Trois désaccords instructifs

Cinq réponses changent sur un critère au moins. Un sixième cas change sur le signalement critique seul. Pour mul-02, les niveaux de maturité sont justes, mais la plage 109 à 172 renvoie à 64 pages et les descriptions dépassent les sources. Pour eli-09, la règle sur l’établissement est secondaire. Elle a sa propre preuve. Ce détour réduit la pertinence sans invalider la citation.

Pour elp-01, la restriction de participation ne permet pas de conclure que la condition de financement échoue. Elle est indéterminée dans la trace. Les exceptions des pages 10 et 12 des annexes portent sur des objets différents. L’arbitrage maintient une alerte critique en raison des conséquences sur la décision de déposer.

Les 4/8 avis satisfaisants sur les citations expriment un jugement documentaire. Les 3/8 du script dépendent du jeu de pages attendu. Aucun accord entre évaluateurs humains ne peut être déduit de ces deux lectures.

> Grille originale dans eval/final_validation/phase3/review.md. Décisions détaillées dans docs/review/AI_REVIEW_ARBITRATION.csv.

## 10. Corrections et validation locale

Trois requêtes dépassaient le seuil de 4 900 tokens. Le nœud d’outils compacte le JSON, écarte les identifiants de passages déjà transmis et privilégie les premiers passages entiers. Une enveloppe indicative de 5 600 caractères conserve au moins le premier passage inédit par recherche. Les fiches structurées restent entières.

![Figure 5. Reconstruction hors ligne des trois requêtes bloquées](../deliverables/figures/contexte.png)

Les trois estimations passent sous le seuil sans modifier le plafond. Un passage utile moins bien classé peut disparaître. Une autre requête peut dépasser la limite. Le plafond de campagne ne s’applique pas automatiquement à l’API. La fidélité et le coût après correction restent inconnus.

![Figure 6. Résultats des vérifications, par famille](../deliverables/figures/tests.png)

Sur 240 tests Python, 239 réussissent. Le test d’intégration facultatif avec suppression de collection n’a pas été activé. La collection existante a été lue sans mutation. Les neuf tests frontend, TypeScript, le lint et le build réussissent. Les douze sondes HTTP incluent les erreurs attendues. Le client exerce les six outils et le rejeu dat-06. Les empreintes des 117 fichiers historiques sont conservées.

> Figures 5 et 6 fondées sur eval/replay_context.py, eval/demo_offline.py et les contrôles consignés dans docs/FINAL_VALIDATION.md.

## 11. Limites, perspectives et conclusion

### Validité expérimentale

Les quatre fiches ne représentent pas tout Horizon Europe. Des appels à plusieurs étapes demanderaient une gestion plus fine des échéances. Le modèle d’embeddings privilégie l’anglais. Les identifiants présents dans les questions favorisent les techniques lexicales. Le jeu réservé partage l’annotateur et le corpus du jeu principal. Les écarts observés ne permettent pas de conclure à une supériorité générale.

La sélection des neuf réponses réussies au sens technique écarte précisément des situations difficiles. Un échantillon aussi faible et les six absences limitent toute extrapolation. Les filtres de langage libre reconnaissent seulement certaines formulations. Même un profil structuré comportant trois pays ne démontre pas l’indépendance juridique des partenaires.

### Prochaines expériences

Une première expérience devrait réserver des questions inédites à des annotateurs indépendants, avec des paraphrases, des identifiants voisins et des cas sans preuve. Une deuxième comparerait les citations champ par champ à la page et à l’extrait exacts. Une campagne autorisée pourrait ensuite comparer les réponses avant et après sélection des passages à protocole constant, en conservant tous les échecs dans le bilan.

### Conclusion

Le prototype permet de vérifier les deux montants de Smart Buildings, de comparer des sujets et d’expliquer une préanalyse de profil. La soutenance peut s’appuyer sur ces traitements locaux et un rejeu annoncé. Pour toute décision réelle, la personne chargée du dossier doit relire la fiche officielle et les exceptions applicables.

### Références et données de reproduction

Commission européenne. Horizon Europe, Work Programme 2026–2027. General Introduction, Climate, Energy and Mobility et General Annexes. Fichiers locaux general_intro.pdf, cluster5.pdf et general_annexes.pdf. Empreintes et versions dans eval/final_validation/corpus.json.

GrantPilot AI. Dépôt nourbenhassine1904/GrantPilot-AI, branche final-validation. Voir docs/ARCHITECTURE.md, docs/EVALUATION.md, eval/final_validation/phase3 et docs/review/AI_REVIEW_SUMMARY.md. Les rapports de novembre restent consultables dans eval/results.

> Consignes pédagogiques du module AI Engineering, message du 16 octobre 2026 et fiche AI Engineering Project Topics, p. 2. Documents pédagogiques non redistribués.
