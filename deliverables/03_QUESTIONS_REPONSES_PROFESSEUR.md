# Quarante questions du jury

Répondre en une ou deux phrases, puis proposer une preuve si le jury souhaite approfondir. Les [mesures](../docs/EVALUATION.md) et la [revue documentaire](../docs/review/AI_REVIEW_SUMMARY.md) donnent les dénominateurs.

## Choix de conception

**1. Quel problème peut justifier cette application ?** Un même document indique 15,75 M€ pour le sujet et environ 5,25 M€ par projet. Une fiche avec pages permet de vérifier le sens de chaque montant avant de construire un budget.

**2. Quelle différence entre appel et topic ?** Un appel peut regrouper plusieurs sujets. La date est commune à l’appel 2026-09, tandis que le budget étudié appartient au sujet D4-01.

**3. Pourquoi avoir deux bases ?** SQLite compare des champs exacts et leurs extraits. Qdrant recherche des passages voisins dans 406 pages, y compris hors des quatre fiches.

**4. Pourquoi avoir limité le catalogue ?** Quatre sujets permettent de contrôler l’extraction et les preuves à petite échelle. Leur nombre réduit limite la généralisation, notamment aux calendriers en plusieurs étapes.

**5. Que fait le RAG ?** Il fournit à la génération des extraits retrouvés pour la question. La voie agentique peut aussi appeler une fiche seule, comme dans dat-06.

**6. Pourquoi aucun fine-tuning ?** L’équipe a privilégié des informations actualisables et des preuves paginées. Un fine-tuning modifie des poids du modèle. Il était facultatif et aucune comparaison expérimentale avec un modèle ajusté n’est disponible.

**7. Comment mettez-vous les documents à jour ?** Le pipeline remplace les points par identifiant puis écarte ceux devenus obsolètes pour la source traitée. Il faut revérifier les annotations et le catalogue. La soutenance conserve la collection validée.

**8. Pourquoi 220 tokens avec recouvrement ?** La capacité de MiniLM est de 256. Le maximum final observé est de 222 avec marqueurs. Le recouvrement visé de 32 réduit les coupures, avec un risque de répétition.

## Recherche et mesures

**9. Pourquoi MiniLM ?** Il s’exécute localement sur CPU et fournit des vecteurs compacts. Le corpus est anglais. La qualité multilingue reste à mesurer.

**10. Que signifie 384 ?** Chaque passage et chaque question se représentent par 384 coordonnées apprises. La distance cosinus compare leur direction.

**11. Pourquoi Qdrant ?** Il associe la recherche de vecteurs à des métadonnées de preuve. Le prototype ne démontre aucune supériorité de performance sur d’autres moteurs.

**12. Comment BM25 classe-t-il les textes ?** Il valorise les mots rares, limite le gain des répétitions et corrige l’effet de longueur. Les identifiants de section sont particulièrement utiles ici.

**13. Pourquoi fusionner les rangs ?** Les scores lexicaux et cosinus ont des échelles différentes. RRF additionne 1/(60 + rang) dans chaque liste où le passage figure.

**14. Le filtre explique-t-il l’amélioration ?** Sur le principal, RRF sans filtre donne 46,55 % de rappel à cinq et l’hybride filtré 81,03 %. Le nombre de candidats change aussi. Cette observation ne sépare pas tous les effets.

**15. Comment calculez-vous le Recall@5 ?** On calcule par question la fraction de preuves attendues dans les cinq premiers résultats, puis la moyenne. Quand une seule alternative suffit, le score est binaire.

**16. Pourquoi 50/58 ne donne-t-il pas 81,03 % ?** Le premier chiffre compte les questions avec au moins une preuve. Le second prend en compte les preuves manquantes lorsque plusieurs sont nécessaires.

**17. Comment fonctionne le MRR@5 ?** Le premier passage pertinent au rang 2 contribue 0,5. Son absence parmi les cinq premiers donne zéro. On moyenne ensuite ces contributions.

**18. BM25 fait-il parfois mieux ?** Oui. Son MRR principal est de 0,6974 contre 0,6440 pour l’hybride. Ce dernier obtient le meilleur rappel à cinq sur les deux jeux.

**19. Le jeu réservé est-il indépendant ?** Il comprend 37 questions distinctes, dont 32 avec preuve, sur le même corpus. Même annotateur et consultations antérieures empêchent de le considérer comme une épreuve aveugle.

**20. Combien de questions différentes avez-vous ?** Les deux jeux de recherche réunissent 102 textes et le benchmark agent en réunit 50, avec chevauchements. Les trois fichiers donnent 119 formulations distinctes après normalisation.

**21. Que se passe-t-il hors corpus ?** Au seuil de 0,25, une seule question sans preuve sur douze est rejetée. Une question documentée sur 90 est également perdue. Le refus correct de una-01 ne suffit pas à garantir l’abstention.

## Agent et conformité

**22. LangChain et LangGraph ont-ils le même rôle ?** LangChain fournit les outils de découpage, de messages et d’intégration du modèle. LangGraph maintient l’état et organise les transitions entre modèle et outils.

**23. Quelle différence entre GPT-OSS-20B et Groq ?** Le premier est le modèle de référence, le second héberge l’inférence distante. MiniLM produit les embeddings localement.

**24. Qui exécute un appel d’outil ?** Le modèle propose la fonction et ses arguments. Le programme appelle le serveur MCP qui valide les arguments et exécute l’opération.

**25. À quoi sert MCP ?** Il décrit les outils avec des schémas et normalise les échanges client–serveur. Le client local utilise JSON-RPC sur les flux standard. La session persistante évite de recharger le moteur à chaque demande.

**26. Quels outils utilisent les fiches ?** search_funding_calls filtre le catalogue, get_funding_call renvoie une fiche avec preuves et compare_funding_calls aligne les champs de plusieurs sujets.

**27. À quoi servent les trois autres outils ?** check_eligibility examine les conditions, list_required_documents précise les pièces et étapes, search_documents fournit jusqu’à huit passages paginés.

**28. Comment traitez-vous un fait manquant ?** Le moteur le laisse indéterminé. Un échec explicite prime sur l’inconnu. Un critère sans objet est exclu du verdict applicable.

**29. Un résultat favorable garantit-il une subvention ?** Non. Il reste des conditions non vérifiées. Trois pays déclarés ne démontrent ni l’indépendance des entités ni la qualité scientifique du projet.

**30. Quelle erreur vous préoccupe le plus ?** Dans elp-01, la réponse transforme une condition de financement indéterminée en échec. La restriction de participation et ses exceptions doivent être examinées séparément.

**31. Comment limitez-vous les hallucinations ?** Les sources sont extraites des outils. Le code contrôle des références et certains faits du profil. Ces vérifications peuvent laisser passer une conclusion injustifiée ou ignorer une paraphrase correcte.

**32. Pourquoi seulement 3/8 pages exactes malgré 33/33 références existantes ?** Une page réelle peut être hors champ ou superflue. Pour mul-02, les bornes 109 et 190 s’ajoutent aux pages 172 et 191. Les règles du benchmark pénalisent les ajouts.

## Exploitation et limites

**33. Que signifient 7/9 et 4/9 ?** Ce sont les réussites automatiques standard et stricte sur les neuf réponses obtenues. Rapportées aux quinze prévues, elles représentent sept et quatre succès observés. Les six autres cas ne sont pas notés.

**34. Pourquoi six absences ?** Trois dépassements du contexte, un plafond de trente appels atteint et deux cas non démarrés. Une question peut demander plusieurs tours. La limite de campagne ne prouve pas une panne de Groq.

**35. Quel a été le coût ?** Le calcul historique utilise 67 749 tokens entrants à 0,17 USD par million et 5 527 sortants à 0,36. Total calculé de 0,01350705 USD. La validation finale n’a sollicité aucune nouvelle génération.

**36. Pourquoi ne pas annoncer une amélioration de l’agent ?** Les trois contextes reconstruits passent sous 4 900 tokens. La sélection peut retirer une preuve utile. Aucun texte nouveau ne permet de mesurer l’effet sur la qualité.

**37. Qu’est-ce qui fonctionne réellement dans le rejeu ?** Le graphe, la session MCP, SQLite et les contrôles s’exécutent. Les deux messages du modèle sont enregistrés. Le choix futur d’outil, la latence distante et la génération restent inconnus.

**38. Comment protégez-vous les données et gérez-vous les erreurs ?** Outils en lecture seule, SQL paramétré, profils validés et erreurs externes limitées. Sans clé, /api/ask rend 503. Le parcours local désactive dotenv. Éviter les données personnelles en génération distante.

**39. Peut-on reproduire tout le système à partir de Git ?** Les scripts et résultats sont versionnés. Les PDF, les poids, le catalogue, l’index et les environnements doivent être préparés. La reproduction de texte distant à l’identique n’est pas garantie.

**40. Quelle preuve supplémentaire faudrait-il ?** Un jeu inédit, des lecteurs indépendants et une campagne autorisée à paramètres constants. Les deux passes du même agent IA identifient des risques. Elles ne mesurent aucun accord humain.
