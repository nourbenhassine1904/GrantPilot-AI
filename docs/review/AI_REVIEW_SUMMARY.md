# Relecture documentaire du 17 décembre 2026

Évaluation documentaire assistée par IA, réalisée en deux passes sur les réponses historiques. Elle ne constitue pas une évaluation humaine indépendante.

La [grille initiale](../../eval/final_validation/phase3/review.md) demande deux avis séparés, puis un tiers en cas de désaccord. Ici, un même agent a lu les [réponses livrées et traces MCP](../../eval/final_validation/phase3/raw.jsonl), consulté les pages des PDF locaux, puis réexaminé les conclusions et omissions. Il connaissait les scores historiques. Il a lui-même arbitré. Cette lecture n'est ni aveugle ni interchangeable avec le protocole humain. Les feuilles A à D restent vierges. Aucun accord inter-évaluateurs n'est estimé.

[Lecture factuelle](AI_REVIEW_PASS_1.csv) · [Lecture des conclusions et références](AI_REVIEW_PASS_2.csv) · [Arbitrage et justifications](AI_REVIEW_ARBITRATION.csv)

## Population et méthode

Neuf réponses sur quinze, soit 18 lectures et neuf décisions finales. Les CSV reproduisent la question, le texte livré dans la cellule answer_json (chaîne JSON à décoder pour les sauts de ligne) et les outils dans leur ordre d’appel. Pour retrouver le détail, utiliser la clé id dans raw.jsonl. Les références sont des pages physiques, Cluster 5 désigne cluster5.pdf et les annexes désignent general_annexes.pdf. Les identifiants abrégés renvoient au topic de chaque question. Les deux lectures distinguent exactitude des faits, pertinence et complétude, fidélité aux preuves transmises, citations, puis prudence ou abstention. Dans cet ordre, 2 signifie satisfaisant, 1 partiel et 0 incorrect. N code NA dans les résumés. Répondre directement est approprié si la preuve suffit. Une donnée indéterminée doit le rester.

Aucune note pour oot-04, una-04 et amb-03 (contexte), oot-01 (plafond), oot-02 et una-06 (non lancées). Le statut juridique réel de chaque candidat est indéterminé. Seule la conformité au dossier est examinée.

| Critère | Points sur maximum applicable | Avis finaux satisfaisants |
|---|---:|---:|
| Faits | 14/18 | 5/9 |
| Pertinence | 16/18 | 7/9 |
| Fidélité | 15/18 | 6/9 |
| Citations | 11/16 | 4/8 |
| Prudence | 14/18 | 5/9 |

## Décisions

| ID | Passe 1 | Passe 2 | Décision | Motif déterminant |
|---|---|---|---|---|
| dat-06 | 22222 | 22222 | 22222 | Le total p. 191 se distingue du montant par projet. |
| dat-01 | 22222 | 22222 | 22222 | Date de l'appel p. 31, topic p. 32. |
| una-01 | 222N2 | 222N2 | 222N2 | Aucune date inventée. Sans passage, une citation est sans objet. |
| mul-02 | 22112 | 12101 | 12101 | TRL corrects mais explication excessive et plage de 64 pages. |
| eli-09 | 22222 | 21212 | 21222 | Détour par l'établissement, preuves distinctes p. 190 et 201. |
| elp-01 | 12111 | 12111 | 12111 | Alerte critique retenue à la seconde lecture. Les exceptions des p. 10 et 12 ont des objets distincts. |
| doc-06 | 22222 | 22212 | 22212 | La p. 27 prouve la règle, la p. 202 manque pour son application. |
| elp-04 | 12122 | 12111 | 12111 | Le plan manque. Le filtre retire une liste infondée du texte brut. Le profil livré laisse le consortium inconnu. |
| elp-06 | 22222 | 11221 | 11221 | Trois pays ne prouvent pas l'indépendance. La réponse suit le moteur mais généralise trop. |

Cinq dossiers changent sur au moins une note et un sixième sur le seul signalement critique. Pour elp-01, le refus de principe ne tranche pas une condition de financement que l'outil laisse inconnue. Ce glissement peut influencer une décision de candidature. Le critère d'alerte est la gravité de l'effet possible, indépendamment de la note partielle.

Les 4/8 citations satisfaisantes au jugement documentaire et les 3/8 ensembles de pages exactement attendus répondent à deux questions différentes. Une référence supplémentaire peut être exacte et manquer l'égalité stricte des ensembles. Ces avis ne remplacent aucun score automatique et ne renseignent pas la qualité de nouvelles générations.
