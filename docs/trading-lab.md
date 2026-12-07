# MarketGPT pour la soutenance

Pour la soutenance du 11 décembre, suivre le [protocole comparatif à quatre stratégies et la démonstration hors ligne](trading-lab-defence.md).


## Démarrer

Depuis la racine du dépôt, avec Python ≥ 3.11, uv et Node 22 :

```sh
uv sync --all-packages --locked
npm ci
npm run dev:app -w apps/web
```

Ouvrir http://localhost:5173. L'API et son schéma OpenAPI sont sur http://localhost:8000/docs. Le chat conserve ses routes et son historique. Les sources (cours, actualités, archive, Ollama) doivent être branchées au préalable, voir le [guide des données](donnees.md). La carte d'une décision ouvre les observations à sa date. L'onglet Intelligence interroge séparément les modules marché et actualités pour que la panne d'une source reste visible. Les observations du mode équipe sont datées au jour selon son contrat existant. L'archive du laboratoire utilise des instants précis.

## Parcours en trois minutes

1. Dans Market Assistant, demander « SPY au 2025-06-03, j'achète ou je vends ? ». La carte indique la date, l'horizon et la confiance déclarée.
2. Ouvrir les observations depuis la carte. Montrer la source, une clôture sur le graphique et l'heure d'un article. Les observations lisent les fichiers collectés ; la synthèse facultative demande un serveur Ollama.
3. Dans Trading Lab, sélectionner une expérience déjà exécutée. Pour préparer la salle hors ligne, exécuter à l'avance une expérience courte sur l'archive (`MARKETGPT_ARCHIVE`) avec Ollama, laisser ses décisions se terminer, puis recharger la page.
4. Comparer les deux courbes. Les points d'exécution signalent les mouvements de parts. Sélectionner la première séance dans le journal, examiner le contexte exact, la direction prévue et la cible d'allocation.
5. Révéler le résultat. Expliquer le décalage entre la clôture du 2 juin et l'ouverture du 3 juin, puis l'effet des frais. La lecture accélérée parcourt les enregistrements existants sans rappeler le modèle.
6. Exporter le JSON. Seule une expérience identifiée par les poids et des données réelles peut renseigner sur Qwen.

## Architecture et frontières

La navigation Vue charge les deux écrans de recherche à la demande. ECharts fournit zoom, déplacement, curseur et plage temporelle. Le client typé appelle les routes FastAPI sous `/api/research`. Les adaptateurs d'observation utilisent `get_market_data`, `get_news` et le format local `Tape`. Le moteur importe le client Ollama de l'équipe, avec un schéma d'allocation propre à l'évaluation. Les membres de l'équipe conservent leurs modules, prompts du chat et contrats historiques.

Le service d'évaluation contient trois unités. `tape.py` contrôle les dates, les séances et la disponibilité. `portfolio.py` calcule positions, valorisations et métriques. `lab.py` gère les transitions et conserve les données dans SQLite (WAL). Une transaction durable précède chaque phase suivante. La clé primaire expérience/séance/phase empêche un doublon en cas de relance. Les schémas SQLite sont versionnés (`PRAGMA user_version`) et migrés au démarrage, avec une copie `*.v<N>.bak` de la base existante. L'inférence s'exécute hors transaction : une pause est enregistrée immédiatement et la décision en cours est alors abandonnée. Un seul worker tient chaque run (verrou de fichier) ; si l'API redémarre pendant un replay, l'interface signale le run orphelin et « Reprendre » le relance. Un arrêt brutal après une inférence et avant son commit peut entraîner un nouvel appel. Le journal persiste par défaut dans `~/.marketgpt/lab.sqlite3`. Utiliser un chemin absolu dans `MARKETGPT_LAB_DB` pour changer cette destination. Déploiement prévu sur un hôte local de confiance.

## Données réelles

Renseigner les variables dans l'environnement des processus API et scheduler. Un fichier .env seul peut ne pas être chargé. Utiliser un chemin absolu pour `MARKETGPT_ARCHIVE`. Le format JSON exact peut être imprimé avec :

```sh
uv run python -c "import json; from marketgpt_eval.tape import Tape; print(json.dumps(Tape.model_json_schema(), indent=2))"
```

- Fournir `symbol=SPY`, `kind=archive`, une source identifiée, une version et `methodology=price-return-cash-dividends` (ou `raw-price-return-no-splits` pour une archive sans dividendes). Les barres contiennent session, open, close, available_at avec fuseau et, le jour de détachement, `dividend` en USD par part. L'archive exige des séances XNYS consécutives, y compris les séances écourtées. Vérifier la concordance du calendrier avec les ouvertures de SPY.
- Fournir les premières versions observées des cours bruts. Vérifier l'absence de split dans la fenêtre. Avec `price-return-cash-dividends`, chaque portefeuille reçoit en espèces le dividende des parts détenues avant l'ouverture du jour de détachement ; il n'est pas réinvesti. Une archive `raw-price-return-no-splits` qui contient des dividendes est refusée. Des cours ajustés aujourd'hui, ou de simples dates sans preuve d'archivage, ne permettent pas cette expérience. Une déclaration de source dans le JSON reste une attestation du fournisseur.
- Pour chaque article, fournir les timestamps de publication et de première disponibilité de **cette version** du titre, du résumé et du sentiment. La collecte et la fusion des articles restent dans `marketgpt_news` (voir le [guide des données](donnees.md)). Le laboratoire retient jusqu'à dix articles disponibles sur sept jours. Le fil simulé du chat reste exclu des expériences réelles.
- Les prévisions sont désactivées par défaut. Après audit de l'artefact, du découpage, des features et du prétraitement, ajouter son SHA-256 à `MARKETGPT_APPROVED_MODELS` (séparateur espace). Documenter le fichier audité. Les champs du type Forecast couvrent la version, la fin de tout ajustement/sélection, le dernier timestamp des features et la disponibilité du résultat. La frontière d'ajustement doit précéder la première séance évaluée. La seule cible prise en charge est le prix de clôture SPY en USD à la prochaine séance. Les points de prévision sont affichés séparément. Aucune trajectoire ni bande d'incertitude extrapolée.
- Une archive historique est figée dans la base à la création. Les publications reçues plus tard sont exclues par timestamp. Une signature de contenu identifie les snapshots. L'administrateur du fichier SQLite peut le modifier.

## Poids, gel et expérience

Le client du dépôt demande par défaut `qwen3:8b`. Définir `OLLAMA_HOST` et `MARKETGPT_LLM_MODEL`. Le chat et le laboratoire appellent tous deux Ollama. Le contexte est envoyé au format JSON sans outils externes. Le nom, le digest des tags, la température, le contexte et le paramètre de réflexion sont enregistrés. Le digest est revérifié autour de chaque inférence. La température par défaut est zéro et aucune graine explicite n'est imposée par le client de l'équipe. Archiver également la version du serveur et la fiche des poids avant l'étude finale.

L'annonce originale de Qwen3 date du 29 avril 2025 ([Qwen Team](https://qwenlm.github.io/blog/qwen3/)). Le tag local peut pointer vers une quantification ou un dérivé ultérieur. Conserver une preuve datée reliant **le digest exact** au modèle disponible avant l'expérience et vérifier les adaptations éventuelles. Le manifeste qualifie cette provenance comme non vérifiée. Aucune date exacte de fin d'entraînement n'est établie ici.

En mode historique, configurer période, capital et coûts dans l'interface et démarrer. La période du 1 juin 2025 au 30 novembre 2026 contient 377 séances du calendrier utilisé. La première fournit le contexte et la dernière clôture termine l'évaluation, soit 376 décisions exécutables. Le dernier jour ne génère pas une transaction hors fenêtre.

Avant un run final, figer le commit propre, le protocole, l'archive, les artefacts approuvés et les hypothèses. Tester l'inférence sur quelques séances **hors période finale**. Les durées par décision figurent sous `journal.*.decision.latency_s`. Estimer le temps de calcul par 376 fois la moyenne observée, avec une marge pour le premier chargement et les interruptions. Si nécessaire, fixer avant inspection des résultats la première fenêtre contiguë couverte, par exemple les vingt premières décisions. Conserver également les essais interrompus. Ne pas réviser le prompt sur les résultats du test final.

## Exécution et mesures

L'instant de décision est la clôture XNYS + 15 min. Les 60 dernières observations disponibles au maximum, le portefeuille, les prévisions autorisées et les actualités éligibles entrent dans le prompt. L'ouverture suivante reste hors du contexte. Une décision BUY doit augmenter l'exposition, SELL la réduire ; HOLD conserve la quantité de parts et sa cible est ignorée. Aucun ordre n'est passé quand l'écart à la cible est inférieur au rééquilibrage minimal (`min_trade`, 2 % du portefeuille par défaut). Une réponse du modèle invalide (JSON, schéma ou sens incohérent) n'est pas appliquée : la position est conservée, la séance est marquée comme repli (`fallback`) et la sortie brute est conservée. Une variation nocturne qui renverserait le sens de l'ordre conduit à conserver la position. La fraction cible est dans [0,1] et les parts sont fractionnaires.

Le moteur calcule la quantité au prix d'ouverture avant de comptabiliser glissement et frais sur le notionnel exécuté. Les paramètres initiaux sont 5 points de base de commission et 2 points de base de glissement défavorable par transaction. Le coût moyen inclut les frais d'achat, les frais de vente réduisent le gain réalisé. La valorisation se fait à la clôture. Le portefeuille passif entre à la première ouverture avec les mêmes frais et le même capital, puis conserve ses parts. Les positions finales sont valorisées sans liquidation forcée.

Les rendements sont simples, le repli est la baisse relative au plus haut précédent (capital initial inclus). Volatilité et Sharpe utilisent l'écart-type échantillonnal et 252 séances/an, avec taux sans risque nul. Le seuil d'affichage est de 20 rendements et la variance doit être positive pour le Sharpe. Le turnover cumulé est le notionnel absolu négocié divisé par la moyenne des valeurs du portefeuille. L'exactitude directionnelle compare la direction prévue au mouvement ouverture → clôture suivant. Une hausse prévue correctement peut coïncider avec une perte nette après frais. Ces mesures descriptives ne démontrent pas une surperformance statistiquement significative.

## Prospective, reprise et diagnostic

Créer dans Trading Lab une expérience prospective dont la première fenêtre de décision est encore ouverte. Connecter un collecteur indépendant qui écrit le fichier d'archive par remplacement atomique. Publier l'ouverture courante dans `opening` dès sa disponibilité et append les barres clôturées et les nouvelles horodatées. Conserver les anciennes versions. L'ingestion réelle dépend des fournisseurs de l'équipe. Planifier, par exemple chaque minute depuis cron, la commande suivante avec les mêmes variables et la même base que l'API :

```sh
cd /chemin/marketgpt && /chemin/uv run python -m marketgpt_eval.lab
```

Le job contrôle lui-même l'heure, les jours fériés et les clôtures anticipées. Il enregistre la décision avant l'ouverture suivante, puis le fill et ensuite la clôture. Avec uniquement des barres de fin de journée, le fill au prix d'ouverture est enregistré avec retard. Une fenêtre de décision expirée produit un échec explicite. Le processus traite aussi les expériences historiques encore en cours après un redémarrage. Plusieurs déclenchements partagent les mêmes clés d'idempotence. Pour une erreur transitoire, corriger la source ou restaurer le serveur et reprendre dans l'interface. L'annulation conserve les décisions déjà prises.

| Symptôme | Vérification |
|---|---|
| Archive refusée | Chemin absolu, dates consécutives, timestamps avec fuseau, couverture jusqu'à la dernière exécution |
| Modèle absent ou digest modifié | Vérifier le serveur et son endpoint /api/tags, restaurer le modèle enregistré pour une reprise |
| Prix disponibles mais aucun article ou modèle | Consulter publication, première disponibilité, période d'ajustement et liste de SHA approuvés |
| Aucune expérience visible dans le scheduler | Fournir explicitement le même chemin absolu MARKETGPT_LAB_DB |
| Aucune mesure Sharpe | Vérifier la taille de l'échantillon et la variance |
| Chat réel indisponible | Les adaptateurs réels du marché et de news sur main sont encore des points d'intégration |

## Provenance du travail antérieur

Audit de groupe-llm/marketgpt à 078cfe2 et de Saad-Rafik-Etu-IMT/marketgpt-blind-replay à 3a823da (branche research/scientific-hardening). Les idées du replay N+1, de la séparation décision/résultat et des tests de repli/Sharpe reprennent les conventions étudiées dans backend/src/eval/execution.py et backend/src/core/risk_metrics.py. Le moteur, les types, les écrans et leurs tests sont écrits pour ce dépôt. Aucun fichier source ni jeu de données du dépôt de référence n'a été copié. Ses services ORM, l'interface React et la plateforme de stratégies seraient des dépendances superflues ici. Les pipelines MLP et Transformer du dépôt de référence ne livrent pas un artefact SPY dont la cible et la provenance temporelle ont été validées pour cette expérience.

## Vérification avant fusion

```sh
uv sync --all-packages --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest
npm ci
npm run lint -w apps/web
npm run test -w apps/web
npm run build -w apps/web
```

Après une modification des routes ou des schémas de l'API, régénérer les types du client et committer les deux fichiers (la CI vérifie leur concordance) :

```sh
uv run python -m marketgpt_api.openapi apps/web/openapi.json
npm run gen:api -w apps/web
```

Rejouer les six étapes de démonstration. Vérifier le fonctionnement du chat, les sources affichées, les timestamps et la concordance entre export et journal. Avant toute conclusion sur Qwen, comparer l'archive et le digest à des preuves externes et effectuer le smoke réel. La livraison inclut les interfaces et le scheduler local ; l'activation d'un collecteur, d'un serveur Ollama et d'une tâche permanente reste à effectuer sur l'hôte de l'équipe.

### Captures du parcours testé

[Assistant](screens/assistant.png) · [Observations datées](screens/intelligence.png) · [Portefeuille pédagogique](screens/lab.png)
