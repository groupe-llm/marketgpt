# Collecter les cours SPY et les actualités historiques

Ce guide produit les vraies données de MarketGPT : cours de SPY, actualités datées et archive horodatée pour l'entraînement de Qwen. Les fichiers obtenus restent sur votre machine, dans `data/`, et ne sont jamais commités.

## En bref

Il faut [uv](https://docs.astral.sh/uv/) et une clé gratuite du Guardian ([open-platform.theguardian.com/access](https://open-platform.theguardian.com/access/)). À la racine du dépôt, ajoutez la clé dans `.env` :

```
GUARDIAN_API_KEY=...
```

Puis lancez dans l'ordre :

```sh
uv run python -m marketgpt_market_data.collect                                  # cours SPY, ~30 s
uv run python -m marketgpt_news.collect fetch                                   # articles, ~1 min
uv run --with transformers --with torch python -m marketgpt_news.collect build  # sentiment, ~5 min sur CPU (extra `sentiment` de marketgpt-news)
uv run python -m marketgpt_news.collect merge                                   # news ajoutées à l'archive
```

La dernière commande affiche le SHA-256 de l'archive. Notez-le : il identifie les données utilisées pour l'expérience.

## Fichiers produits

| Fichier | Contenu | Utilisé par |
|---|---|---|
| `data/raw/spy_daily.csv` | Toutes les séances SPY depuis le 29/01/1993 : Open, High, Low, Close, Adj Close, Volume | Les trois écrans (`get_market_data`) |
| `data/raw/guardian/<année>.json` | Réponses brutes du Guardian, avec date de collecte et empreinte de chaque page | `build` |
| `data/news/spy-news.json` | Articles retenus, pertinence, sentiment et provenance | Les trois écrans (`get_news`) |
| `data/archive/spy-point-in-time.json` | Archive au format `Tape` : séances 2022 → dernière clôture, et articles | Entraînement, évaluation, Trading Lab (`MARKETGPT_ARCHIVE`) |
| `data/archive/first-seen.json` | Date de première disponibilité de chaque article | `training.data --receipts` |

`marketgpt_market_data.collect` réécrit l'archive sans les news : relancez `marketgpt_news.collect merge` après chaque nouvelle collecte des cours.

## Cours SPY

**Source.** Yahoo Finance via [yfinance](https://github.com/ranaroussi/yfinance), avec `auto_adjust=False` et `actions=True`. Les cours d'ouverture et de clôture sont bruts, sans ajustement. Les dividendes en espèces sont relevés à leur date de détachement : l'archive (`methodology=price-return-cash-dividends`) les porte dans le champ `dividend` de la barre, et le Trading Lab les crédite aux portefeuilles sans les réinvestir. SPY n'a jamais été divisé ; un split signalé fait refuser l'archive.

**Archives antérieures.** Une archive construite avant cette version ne contient pas de dividendes : le plan d'une cohorte le signale. Reconstruire l'archive avec les quatre commandes ci-dessus avant une nouvelle expérience. Les cohortes déjà exécutées gardent leur archive figée.

**Horodatage.** Une clôture est considérée disponible 10 minutes après la fermeture de la bourse de New York, soit 16h10, ou 13h10 lors des séances écourtées. Le calendrier officiel XNYS fournit ces heures. Le délai reste inférieur aux 15 minutes après lesquelles le laboratoire prend ses décisions.

**Contrôles.** La collecte vérifie chaque séance du calendrier NYSE depuis 1993 : séance manquante ou en trop, valeur absente, prix nul, High inférieur à Open ou Close, volume nul. La barre de la séance en cours est écartée tant que sa clôture n'est pas publiée. L'archive est refusée au moindre problème.

**À vérifier à la main.** Stooq bloque les scripts, donc aucune seconde source n'est comparée automatiquement. Comparez trois ou quatre clôtures avec une source publique, par exemple l'historique de SPY sur nasdaq.com, et gardez une capture pour la soutenance.

## Actualités

**Source.** [The Guardian Open Platform](https://open-platform.theguardian.com), rubriques `business/stock-markets`, `business/useconomy` et `business/federal-reserve`, de 2022 à aujourd'hui. D'autres sources ont été écartées :
- l'API d'Alpaca ne fournit des news qu'à partir d'avril 2026, et aucune n'est associée à SPY ;
- l'inscription à l'API du NYT a été refusée ;
- GDELT limite fortement le nombre de requêtes.

**Sélection.** Les articles d'opinion, le courrier des lecteurs, les nécrologies et les quiz sont écartés. Chaque article retenu reçoit une pertinence :

| Pertinence | Règle | Exemple |
|---|---|---|
| 1,0 | Cite le marché actions américain (Wall Street, S&P, Dow, Nasdaq, US stocks) | « Dow plunges 1,000 points after Powell warns of inflation pain » |
| 0,7 | Macroéconomie américaine (Fed, inflation, taux, emploi, droits de douane) | « Fed holds rates steady » |
| 0,4 | Autre article marchés, souvent Londres ou Europe | « FTSE 100 shares hit record high » |

Collecte de décembre 2026 : 3 155 articles téléchargés, dont 1 915 retenus (188 à 1,0, 961 à 0,7, 766 à 0,4). 968 séances sur 981, entre 2023 et novembre 2026, ont au moins un article dans les 7 jours qui précèdent.

**Horodatage.** Toutes les heures sont converties en heure de New York.
- `published_at` est la première publication de l'article.
- `available_at` est sa dernière date de publication affichée : le texte téléchargé est la dernière version.
- Le titre final d'un live blog (« … – as it happened ») est écrit en fin de journée. Il n'est donc disponible qu'à 23h59:59, et sert à partir de la séance suivante.

Ces dates sont déclarées par l'éditeur et ne sont pas observées de façon indépendante. Un titre corrigé après coup sans changement de date reste possible : à mentionner comme limite.

**Sentiment.** [FinBERT](https://huggingface.co/ProsusAI/finbert) note le titre suivi du chapô. Le score vaut P(positif) − P(négatif), entre −1 et 1. C'est la même convention que la branche `feat/news`. La révision exacte du modèle, et les versions de transformers et de PyTorch, sont enregistrées dans `spy-news.json`. FinBERT juge négatifs 60 % des articles retenus, notamment toute hausse des prix : en tenir compte dans l'interprétation.

**Reçus.** Pour l’archive scientifique, `merge` retient la plus tardive des dates de construction locale du texte scoré et de disponibilité déclarée. Le fichier `first-seen.json` associe chaque version à cet instant. Sans lui, `training.data` exclut les articles des exemples.

## Construire le dataset

```sh
# PowerShell : $env:MARKETGPT_ARCHIVE = "$PWD\data\archive\spy-point-in-time.json"
export MARKETGPT_ARCHIVE="$PWD/data/archive/spy-point-in-time.json"
uv run python -m marketgpt_eval.training.data --protocol configs/training/protocol.json \
  --output data/training/pilot --receipts "$PWD/data/archive/first-seen.json"
uv run python -m marketgpt_eval.training.validate data/training/pilot
```

Ancien essai de la PR #5, utilisant des dates éditeur. Ces statistiques historiques décrivent une reconstruction qui ne satisfait plus le protocole des reçus. Les chiffres du pilote à utiliser lundi figurent dans le [guide GPU](gpu-handover.md).

| Split | Période | Exemples | Avec news | buy / sell / hold |
|---|---|---|---|---|
| train (1 séance sur 2) | 2023-01 → 2024-12 | 248 | 237 | 94 / 104 / 50 |
| validation | 2025-01 → 2025-04 | 75 | 75 | 26 / 37 / 12 |
| test | 2025-06 → 2026-11 | 371 | 371 | 132 / 159 / 80 |

Relisez ensuite les 20 exemples de `data/training/pilot/review-sample.json`. Le contexte d'un exemple reprend les 10 articles les plus récents des 7 derniers jours, quelle que soit leur pertinence. Les articles notés 0,4 peuvent donc y figurer.

## Figer les données

Avant le premier accès aux GPU :
1. relancer les quatre commandes une dernière fois ;
2. noter dans le rapport le SHA-256 affiché par `merge`, ainsi que la date de collecte ;
3. copier `data/archive/` sur la machine GPU sans plus le modifier.

Une nouvelle collecte donne une autre archive, avec un autre SHA-256 : ne pas la mélanger avec des résultats déjà obtenus.

## Utiliser les vraies données dans l'application

L'application lit uniquement les fichiers collectés. Sans eux, elle renvoie une erreur qui indique la commande de collecte à lancer :

| Variable | Valeur par défaut | Effet |
|---|---|---|
| `MARKETGPT_SPY_CSV` | `data/raw/spy_daily.csv` | Cours SPY |
| `MARKETGPT_NEWS_FILE` | `data/news/spy-news.json` | Articles (7 derniers jours) |

## Erreurs fréquentes

| Message | Solution |
|---|---|
| `GUARDIAN_API_KEY absente` | Ajouter la clé dans `.env`, à la racine du dépôt |
| `data/raw/spy_daily.csv absent` / `spy-news.json absent` | Lancer la collecte correspondante |
| `Archive refusée : … séances XNYS absentes` | Relancer la collecte des cours ; si le problème persiste, Yahoo a un trou : le signaler |
| `UnicodeEncodeError` sous Windows | Ajouter `PYTHONIOENCODING=utf-8` (ou `$env:PYTHONIOENCODING = "utf-8"`) |
| `MARKETGPT_ARCHIVE absent` | Définir la variable avec un chemin absolu vers l'archive |
