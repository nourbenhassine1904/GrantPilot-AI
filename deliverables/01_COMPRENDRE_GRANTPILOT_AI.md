# Comprendre GrantPilot AI

## La réponse en trente secondes

Une équipe de recherche prépare un dossier Horizon Europe. Elle peut consulter quatre sujets sélectionnés, comparer des fiches, vérifier des conditions et retrouver la page d’une règle. Un modèle peut aussi choisir des outils pour répondre en anglais. Les traitements locaux restent disponibles en son absence. L’autorité de financement conserve la décision.

Le fil conducteur est Smart Buildings. Le sujet D4-01 dispose de 15,75 M€ pour l’ensemble des projets. La contribution envisagée par projet est d’environ 5,25 M€. La date commune de clôture était le 15 septembre 2026. Il s’agit d’un exemple clos.

## À quoi sert chaque composant ?

Les chemins Python sont relatifs à `src/grantpilot/`. Les autres chemins partent de la racine. Les [diagrammes](../docs/ARCHITECTURE.md) détaillent les flux.

| Élément | Rôle et exemple | Fichier à montrer |
|---|---|---|
| Ingestion | PyMuPDF lit les trois PDF page par page. Un extrait garde ainsi son origine même si la pagination recommence dans un autre volume. | `documents.py`, `cli.py` |
| Chunking | Le séparateur LangChain découpe chaque page en fragments de 220 tokens au plus. Les 32 tokens de recouvrement visé limitent les ruptures de phrases. | `documents.py`, `index.py` |
| Embeddings | MiniLM local convertit chaque fragment et la demande en 384 nombres normalisés. Ces coordonnées apprises servent à comparer le sens. Aucune coordonnée ne correspond à une catégorie de financement imposée. | `embeddings.py`, `config.py` |
| Qdrant | Cherche les vecteurs proches par cosinus et retourne texte, source, page, position et identifiant. La collection finale contient 1 450 points. | `index.py`, `eval/final_validation/corpus.json` |
| BM25 | Valorise les mots rares. Les identifiants de section sont ajoutés à l’index lexical, ce qui favorise D4-01 même si la phrase de budget ne contient que le montant. | `hybrid.py` |
| Recherche hybride | Filtre les sections quand un numéro est reconnu. RRF additionne 1/(60 + rang) pour chaque liste. Les valeurs BM25 et cosinus ne sont pas directement comparables. | `hybrid.py` |
| RAG | Recherche des preuves avant la rédaction. La chaîne CLI suit les identifiants des extraits. L’agent peut aussi utiliser uniquement une fiche. | `rag.py`, `agent.py` |
| SQLite | Conserve les champs des fiches, extraits littéraux et pages. Les requêtes structurées comparent une même grandeur entre deux sujets. | `catalog/`, fichier local `data/processed/catalog.db` |
| GPT-OSS-20B et Groq | Le premier est le modèle de langage de référence, le second le fournisseur d’inférence distant. Une question peut entraîner plusieurs appels facturables. | `config.py`, `mcp_client.py` |
| LangChain | Découpe le texte, représente les messages et relie le programme à l’interface de modèle. | `documents.py`, `rag.py`, `mcp_client.py` |
| LangGraph | Maintient l’historique et dirige la boucle modèle → outils → modèle. Une limite de récursion évite une boucle indéfinie. | `agent.py` |
| Tool Calling | Le modèle émet le nom d’une fonction et ses arguments. Le code utilise la réponse structurée ou l’erreur pour poursuivre. | `agent.py` |
| MCP | Protocole entre un client et un serveur local qui publie les schémas des six outils. Messages JSON-RPC sur l’entrée et la sortie standard. | `mcp_client.py`, `mcp_server.py` |
| Conformité | Des règles examinent les faits déclarés et leurs preuves. Un pays mal orthographié reste inconnu. La voie conversationnelle peut écarter une donnée ajoutée par le modèle. | `compliance.py`, `agent.py` |
| FastAPI | Valide les requêtes et expose le catalogue, la comparaison, les documents, les profils et l’assistant. Le serveur unique fournit aussi le site compilé. | `api.py`, `serve.py` |
| React et TypeScript | Affichent les champs et preuves, déclenchent les appels HTTP et retirent un résultat périmé à la modification du profil. Les types décrivent les données attendues. | `frontend/src/pages/`, `frontend/src/services/`, `frontend/src/types/` |
| Citations et abstention | Le code contrôle les pages renvoyées et certains extraits. Recherche vide, verdict inconnu, refus de répondre et panne sont quatre situations distinctes. | `hybrid.py`, `agent.py`, `compliance.py`, `api.py` |

## Six outils à réciter avec un exemple

Tous sont implémentés dans `src/grantpilot/mcp_server.py`. Le parcours de test figure dans `eval/demo_offline.py`.

1. `search_funding_calls` filtre les fiches par mot ou date. Un numéro d’appel peut regrouper plusieurs sujets.
2. `get_funding_call` lit un sujet précis et ses preuves. D4-01 donne le montant total p. 191.
3. `compare_funding_calls` rapproche D4-01 et D4-03. Le type d’action change.
4. `check_eligibility` examine un profil. Une restriction peut échouer même si le consortium reste inconnu.
5. `list_required_documents` associe chaque pièce à son étape. Pour un forfait, consulter aussi les exceptions des annexes p. 27.
6. `search_documents` interroge les passages des trois volumes et fournit jusqu’à huit résultats paginés.

## Suivre dat-06 de bout en bout

1. La question archivée est « What is the total indicative budget of topic HORIZON-CL5-2026-09-D4-01? ».
2. En génération réelle, le modèle reçoit les schémas. Dans la démonstration, le premier tour archivé demande `get_funding_call` avec cet identifiant. LangGraph suit la branche des outils.
3. Le client MCP appelle réellement le serveur. SQLite rend la fiche, qui distingue le budget total de la part par projet. La page 191 se vérifie dans `data/raw/cluster5.pdf`.
4. Le résultat revient au graphe. Le second tour archivé fournit 15,75 M€. Le code extrait les sources de la trace, contrôle la page et indique une confiance élevée. C’est une règle, sans probabilité calibrée.
5. Le jury peut voir le même budget dans Funding Explorer. Cette consultation passe directement par l’API. Pour montrer aussi la recherche hybride, lancer séparément la commande `search` du [guide](04_DEMONSTRATION_PAS_A_PAS.md).
6. Cas limite à expliquer ensuite, `una-01` vise un sujet absent de 2028. L’outil de fiche échoue, la recherche ne fournit rien et le texte livré refuse de donner une date. Un échec MCP peut ainsi accompagner une abstention correcte.

## Lire les mesures sans les confondre

Le [protocole et les résultats](../docs/EVALUATION.md) renvoient aux scripts de `src/grantpilot/benchmark/` et `eval/phase3_metrics.py`. Les attendus fixent les preuves acceptables. Si deux preuves sont nécessaires et une seule est retrouvée au rang 2, le Recall@5 vaut 1/2 et la contribution au MRR@5 vaut aussi 1/2. Si la première preuve passe au rang 1, le rappel reste à 1/2 et la contribution au MRR passe à 1. Lorsque toute preuve parmi plusieurs suffit, le rappel est binaire.

- 102 questions de recherche, dont 90 avec preuve. Sur 58 et 32 questions, rappel hybride de 81,03 % et 90,62 %. Le rejet des cas sans preuve n’atteint que 1/12.
- 50 questions agent avec chevauchements. Novembre donne 41/50 réponses. Décembre teste 15 cas, 13 démarrent, 9 aboutissent, 7 passent en standard et 4 en strict. Les six absences restent visibles.
- Huit réponses citent une page sur huit concernées. Seules trois passent le contrôle des pages exactes. Un bon outil et une page existante ne suffisent pas à garantir l’interprétation.
- Le [second examen des textes](../docs/review/AI_REVIEW_SUMMARY.md) relève notamment la confusion entre restriction de participation et financement inconnu. Deux passes d’une même IA ne fournissent aucune validation humaine indépendante.
- Le rejeu des contextes place trois requêtes sous 4 900 tokens. Aucun gain de qualité n’a été mesuré après correction. La soutenance présente le fonctionnement local, les résultats passés et leurs limites.
