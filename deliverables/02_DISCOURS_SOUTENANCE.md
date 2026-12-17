# Douze minutes à quatre voix

Les lettres servent à répartir la parole. Elles ne désignent aucune contribution passée. Choisir les voix avant de répéter. Les temps sont des objectifs, pauses et gestes compris. Lancer le site et le rejeu avant de parler. Garder la [présentation](GrantPilot_AI_Soutenance.pptx) et les onglets locaux ouverts. Les phrases des blocs « À dire » sont le texte à prononcer. Les gestes entre crochets restent silencieux.

## A · 0:00–3:00 · Diapositives 1 à 4

### 1 · 0:00–0:25 · À dire

Bonjour à toutes et à tous. Nous allons vous présenter GrantPilot AI. Notre point de départ est une question qu’une équipe de recherche se pose avant de préparer une candidature européenne. Combien peut-elle réellement prévoir pour son projet ? Nous allons suivre cette question depuis la fiche officielle jusqu’à la page qui justifie la réponse.

### 2 · 0:25–1:15 · À dire

Prenons un exemple du programme Horizon Europe, le sujet Smart Buildings. Dans le même document, on trouve quinze millions sept cent cinquante mille euros et cinq millions deux cent cinquante mille euros. [Montrer les chiffres.] Les deux montants sont exacts. Pourtant, si je lis le premier comme la contribution attendue pour mon projet, je triple le montant de référence. Le premier chiffre couvre tout le sujet. Le second donne un ordre de grandeur par projet. Pour retrouver la date limite, il faut encore remonter au tableau de l’appel. Cet appel est déjà clos. Nous l’utilisons parce que nous pouvons vérifier les deux montants et la date.

### 3 · 1:15–2:00 · À dire

Notre application rassemble ces informations dans une fiche. À côté de chaque valeur, on retrouve sa page. Ici, le budget renvoie à la page 191 et la date à la page 31. Une responsable de montage peut ensuite comparer deux sujets, examiner les pièces à préparer et vérifier certaines conditions selon son profil. Nous avons choisi quatre sujets pour ce catalogue. La recherche de texte couvre un périmètre plus large, avec trois volumes du programme. Cette distinction explique pourquoi un passage peut exister sans qu’il y ait une fiche complète.

### 4 · 2:00–3:00 · À dire

[Suivre la ligne supérieure.] Notre interface React envoie ses demandes à FastAPI. Quand on ouvre une fiche, le serveur lit les champs dans SQLite. Quand on renseigne un profil, le moteur de règles examine les faits déclarés et retrouve les preuves nécessaires. Ces opérations fonctionnent localement.

[Suivre la ligne inférieure.] Pour une question libre, nous avons aussi un agent. Il peut demander une fiche ou chercher du texte dans les PDF grâce à des outils. Cette organisation nous permet de garder la comparaison et la vérification des critères disponibles même si le fournisseur de génération est inaccessible. Pour comprendre comment nous retrouvons une phrase parmi quatre cent six pages, je passe la parole à ma collègue.

**À retenir** · 15,75 contre 5,25 · quatre fiches · deux parcours. **Questions à maîtriser** · Pourquoi SQLite et Qdrant ? Que fait FastAPI sans modèle ? Quelle différence entre appel et sujet ?

## B · 3:00–6:00 · Diapositives 5 à 7

### 5 · 3:00–4:00 · À dire

Nous partons de trois PDF, l’introduction, le volume Climat, énergie et mobilité, et les annexes générales. PyMuPDF extrait chaque page séparément. Le découpage de LangChain produit des passages d’au plus deux cent vingt tokens. Un token est une unité lue par le modèle. Le recouvrement visé de trente-deux tokens réduit les coupures en milieu de phrase.

MiniLM transforme ensuite chaque passage en une liste de trois cent quatre-vingt-quatre nombres. Cette représentation permet de comparer deux formulations proches. Dans Qdrant, chaque vecteur reste associé au texte, au fichier, à la page et à sa position. Les mille quatre cent cinquante passages couvrent toutes les pages. Cela ne suffit toutefois pas à garantir la bonne lecture de chaque tableau.

### 6 · 4:00–5:00 · À dire

Reprenons notre budget. Une phrase peut donner le montant sans répéter le numéro du sujet. Nous associons donc à son texte l’identifiant de la section pour la recherche lexicale. BM25 valorise les termes rares et MiniLM retrouve des phrases de sens voisin. Quand la question contient un identifiant reconnu, nous limitons les candidats à la section concernée.

Nous combinons ensuite les positions dans les deux classements. C’est la fusion RRF. Les passages retenus peuvent être fournis au modèle pour rédiger une réponse. C’est le principe du RAG. Le risque apparaît quand la question sort du corpus. Notre seuil de similarité n’écarte qu’un cas sur douze sans preuve. Une phrase très proche peut donc être trompeuse.

### 7 · 5:00–6:00 · À dire

[Montrer le graphique de gauche.] Nous avons cent deux questions de recherche. Le classement porte sur les cinquante-huit questions principales et les trente-deux réservées qui possèdent une preuve. Le rappel à cinq mesure la proportion moyenne des preuves retrouvées dans les cinq premiers résultats. L’hybride atteint environ quatre-vingt-un pour cent sur le premier jeu et un peu plus de quatre-vingt-dix pour cent sur le second.

[Montrer le graphique de droite.] Le MRR récompense surtout la première bonne réponse. Sur le premier jeu, BM25 fait mieux que l’hybride sur cette mesure. Les deux jeux ont déjà été consultés. Nous devons donc rester prudentes avant de généraliser. Voyons maintenant comment l’agent choisit entre chercher un passage et demander une fiche.

**À retenir** · page → passage → vecteur · BM25 pour le numéro · rappel et rang. **Questions à maîtriser** · Pourquoi 384 ? Comment fonctionne RRF ? Que vaut un résultat au rang 2 ? Pourquoi le jeu réservé reste-t-il imparfait ?

## C · 6:00–9:00 · Diapositives 8 à 10

### 8 · 6:00–7:00 · À dire

Pour une question libre, le modèle de référence est GPT-OSS-20B, servi par Groq. Il reçoit la description des outils disponibles. S’il demande la fiche Smart Buildings, il produit un nom de fonction et un identifiant. C’est ce qu’on appelle le Tool Calling.

LangGraph conserve l’historique et dirige la suite. Quand un appel est demandé, le programme exécute l’outil et renvoie le résultat au modèle. Celui-ci peut demander un autre outil ou rédiger sa réponse. La boucle a une limite. Une fois le texte obtenu, le code vérifie notamment si la page citée figure dans les preuves. Un niveau de confiance élevé signifie que des contrôles ont réussi. Cela ne donne pas la probabilité que chaque phrase soit vraie.

### 9 · 7:00–7:55 · À dire

Le protocole MCP permet au client de découvrir les outils et de les appeler. Le serveur tourne localement. [Montrer les trois premières lignes.] Les trois premiers outils servent à filtrer les sujets du catalogue, à lire une fiche et à comparer plusieurs fiches. Pour notre question de budget, une seule fiche suffit.

[Montrer les trois dernières lignes.] Les autres outils contrôlent un profil, retrouvent les pièces demandées et cherchent des extraits dans les documents. Tous fonctionnent en lecture seule. Si un identifiant est inconnu, l’outil peut signaler une erreur. Dans ce cas, la réponse la plus utile consiste parfois à expliquer que nous ne disposons pas de preuve.

### 10 · 7:55–9:00 · À dire

Le moteur de conformité distingue une condition satisfaite, une incompatibilité, une information inconnue et une règle sans objet. Si le profil est vide, il manque des faits pour conclure. Si une entité est établie en Russie, la restriction de participation entraîne un résultat défavorable. Cela ne tranche pas pour autant la condition de financement, qui reste inconnue dans notre exemple.

Cette nuance a une conséquence concrète. Une réponse historique de l’agent a présenté les deux conditions comme refusées. C’est l’erreur critique retenue dans notre revue documentaire. Même dans le cas favorable, la présence de trois pays ne démontre pas l’indépendance juridique des partenaires. Il faut lire le détail et conserver les réserves. Ma collègue va montrer comment ces limites apparaissent dans nos résultats et dans la démonstration.

**À retenir** · le modèle propose · le programme exécute · le profil reste indicatif. **Questions à maîtriser** · LangChain ou LangGraph ? Pourquoi MCP ? Que faire d’une inconnue ? Pourquoi le cas Russie est-il critique ?

## D · 9:00–12:00 · Diapositives 11 à 14

### 11 · 9:00–9:55 · À dire

Sur les quinze questions prévues en décembre, treize ont démarré. Nous avons obtenu neuf réponses, avec quatre échecs techniques et deux questions non lancées. Parmi les neuf, sept passent le contrôle standard et quatre le contrôle strict. Les outils sont bien choisis dans les neuf cas. En revanche, seules trois réponses sur les huit concernées passent le contrôle des pages exactes. Une page supplémentaire peut suffire à échouer.

Nous avons complété ce bilan par deux lectures documentaires effectuées par la même IA. Elles éclairent les erreurs, notamment sur le financement. Elles ne constituent pas une évaluation humaine indépendante.

### 12 · 9:55–10:35 · À dire

Trois demandes dépassaient le seuil de quatre mille neuf cents tokens. En évitant les répétitions et en limitant les extraits transmis, nous repassons sous ce seuil pour les trois traces. Nous n’avons pas généré de nouvelles réponses après cette correction. La qualité reste à mesurer. Côté technique, deux cent trente-neuf tests Python réussissent, un test reste ignoré et les neuf tests d’interface passent. Nous avons aussi vérifié douze réponses HTTP et les six outils MCP.

### 13 · 10:35–11:35 · À dire et à montrer

[Ouvrir le comparatif préparé.] Ici, les deux sujets ont la même date limite mais le type d’action change. [Passer à la fiche D4-01, profil vide déjà testé.] Sans pays, le résultat est indéterminé. Je saisis Russia. L’ancien résultat disparaît. [Cliquer sur Run pre-check.] La restriction et sa preuve apparaissent.

[Montrer le terminal préparé.] Pour le budget, les deux interventions du modèle sont enregistrées. Le graphe et l’outil MCP ont réellement tourné sur ce poste. Voici la fiche demandée et la réponse de quinze millions sept cent cinquante mille euros, page 191. [Montrer le PDF à cette page.]

### 14 · 11:35–12:00 · À dire

Nous pouvons maintenant distinguer le budget total de la part indicative par projet et montrer la page qui les justifie. Les prochaines priorités sont de contrôler chaque affirmation, de mieux rejeter les questions hors corpus et de faire évaluer de nouvelles réponses indépendamment. Merci de votre attention. Nous sommes prêtes à répondre à vos questions.

**À retenir** · 15 → 13 → 9 · pages 3/8 · deux tours enregistrés. **Questions à maîtriser** · Pourquoi six absences ? Quelle dépense passée ? Que mesure le rejeu ? Quel test a été ignoré ?

**Si la fenêtre ne répond pas** · Rester sur la diapositive 13 et dire « Voici la capture réalisée pendant la validation locale. Je vous présente le parcours vérifié et la trace archivée. Nous ne lançons aucune génération distante. » Revenir à la conclusion à 11:35.
