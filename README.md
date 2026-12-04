# MarketGPT

**Qwen prend-il de meilleures décisions sur SPY après un entraînement spécialisé en finance ?** MarketGPT permet de poser une question au modèle, d’inspecter les informations disponibles à la date de sa réponse, puis de mesurer les conséquences de ses décisions sur un portefeuille virtuel. SPY est un fonds coté qui suit l’indice américain S&P 500.

## Lancer la démo

Il faut Git, Python 3.11 ou supérieur, [uv](https://docs.astral.sh/uv/) et Node.js 22 avec npm. La démo fonctionne avec les réglages par défaut, sans clé API ni GPU.

```sh
git clone https://github.com/groupe-llm/marketgpt.git
cd marketgpt
uv sync --all-packages --locked
npm ci
npm run dev:app -w apps/web
```

Ouvrez **[MarketGPT sur localhost:5173](http://localhost:5173)**. La dernière commande démarre l’interface Vue et l’API FastAPI. Gardez ce terminal ouvert pendant la visite. Si l’interface ne reçoit aucune réponse, [vérifiez que l’API répond](http://localhost:8000/api/health).

## Essayer les trois écrans

1. **Market Assistant — obtenir une décision.** Posez la question « SPY au 2025-06-03, j’achète ou je vends ? ». La carte affiche l’action proposée, son horizon, sa justification et la source utilisée. Avec la configuration initiale, les prix sont synthétiques et la réponse suit des règles de démonstration.
2. **Market Intelligence — examiner les indices.** Sur la carte, cliquez sur **Inspecter les observations**. Vous retrouvez la date de la question. Survolez la courbe pour lire une clôture, puis examinez les articles, leur provenance et les éventuels signaux de modèles.
3. **Trading Lab — voir ce que la décision aurait donné.** Ouvrez **Configurer une expérience**, gardez **Fixture pédagogique** et cliquez sur **Démarrer**. La fixture est un scénario synthétique reproductible. Une fois les neuf séances évaluées, sélectionnez la décision du 2 juin dans le journal, lisez ce que le système savait, puis cliquez sur **Révéler le résultat observé**. L’ordre est simulé à l’ouverture du 3 juin. La courbe **SPY passif** montre ce qu’aurait donné l’achat initial de SPY suivi de sa conservation.

![Trading Lab après la démo pédagogique, avec la valeur du portefeuille et la courbe de comparaison de SPY](docs/screens/lab.png)

## Passer aux vraies données et à Qwen

La démo utilise des prix et des actualités synthétiques et des règles simples. Pour la faire tourner sur les vrais cours de SPY, des actualités datées et Qwen3-8B :

1. **Collecter les données.** Il faut une clé gratuite du [Guardian](https://open-platform.theguardian.com/access/), à placer dans `.env` sous la forme `GUARDIAN_API_KEY=...`. Puis, à la racine du dépôt :
   ```sh
   uv run python -m marketgpt_market_data.collect
   uv run python -m marketgpt_news.collect fetch
   uv run --with transformers --with torch python -m marketgpt_news.collect build
   uv run python -m marketgpt_news.collect merge
   ```
   Vous obtenez l’historique SPY depuis 1993 et environ 1 900 articles de marché notés par FinBERT. L’archive horodatée sert à l’entraînement. Le [guide des données](docs/donnees.md) détaille les sources, les horodatages et les contrôles.
2. **Installer Qwen.** Installez [Ollama](https://ollama.com/download), puis lancez `ollama pull qwen3:8b` (environ 5 Go). Sans GPU NVIDIA, une réponse prend environ 2 minutes. Le [notebook Colab](notebooks/qwen-colab.ipynb) fait tourner le modèle sur un GPU gratuit et le relie à votre machine.
3. **Lancer l’application** dans PowerShell :
   ```powershell
   $env:MARKETGPT_MARKET_DATA = "yahoo"; $env:MARKETGPT_NEWS = "guardian"
   $env:MARKETGPT_LLM = "ollama"; $env:MARKETGPT_LLM_TIMEOUT = "600"
   npm run dev:app -w apps/web
   ```
   Sous Linux ou macOS, placez les mêmes variables devant la commande (`MARKETGPT_MARKET_DATA=yahoo … npm run dev:app -w apps/web`). La carte de décision indique alors « Données fournisseur · inférence LLM ».

## Passer de la démo à l’expérience scientifique

| Votre objectif | Ce qu’il vous faut | Guide |
|---|---|---|
| Présenter une décision puis son résultat, y compris hors ligne | Une exécution pédagogique déjà enregistrée | [Parcours de soutenance et journal de replay](docs/trading-lab.md) |
| Récupérer les cours SPY et les actualités historiques | uv et une clé gratuite du Guardian | [Collecter les cours SPY et les actualités](docs/donnees.md) |
| Utiliser Qwen dans le chat | Un serveur Ollama accessible, en local, sur Colab ou sur le serveur GPU, et le modèle configuré, par défaut `qwen3:8b` | [Configurer le client LLM](packages/llm/README.md) |
| Entraîner Qwen3-8B sur des exemples financiers | Une archive SPY horodatée, un GPU CUDA et le profil LoRA ou QLoRA adapté | [Construire le dataset, vérifier le GPU et lancer l’entraînement](docs/financial-sft.md) |
| Comparer Qwen original et Qwen spécialisé | Le checkpoint de base épinglé, l’adaptateur entraîné et des données de test réservées | [Évaluation comparative et lecture des résultats](docs/financial-sft.md) |

**Ce que l’on mesure.** Le test à entrées fixes donne exactement le même dossier aux deux modèles. On peut ainsi comparer leur respect du format, les éléments qu’ils citent et la cohérence de leurs décisions. En replay, chacun gère ses propres 10 000 USD virtuels. Après un premier achat différent, leurs liquidités et leurs positions peuvent diverger. Les deux portefeuilles conservent les mêmes règles de frais, de glissement et d’exécution à l’ouverture suivante.

**État des résultats.** Le dépôt fournit la chaîne d’entraînement et d’évaluation, ainsi que la collecte des données réelles. Avec la collecte de décembre 2026, le dataset validé compte 248 exemples d’entraînement, 75 de validation et 371 de test. 683 d’entre eux contiennent des actualités. La livraison initiale a vérifié deux étapes d’entraînement LoRA sur un modèle miniature en CPU. Pour présenter une performance de Qwen3-8B, il faut produire l’adaptateur sur GPU et exécuter l’évaluation sur l’archive réelle. Les valeurs de la capture ci-dessus proviennent uniquement de la fixture.

## Contribuer

| Partie du projet | Où intervenir | Référent |
|---|---|---|
| Cours de marché et indicateurs | [packages/market_data](packages/market_data) | Thomas |
| Actualités et sentiment | [packages/news](packages/news) | Macéo |
| Client LLM et pipeline conversationnel | [packages/llm](packages/llm) | Xayma |
| Prompts et lecture des décisions | [packages/decision](packages/decision) | Sunraku |
| Replay, métriques et fine-tuning | [packages/evaluation](packages/evaluation) | Saad |
| Interface et API | [apps/web](apps/web) · [apps/api](apps/api) | Adam |
| Contrats partagés | [packages/contracts](packages/contracts) | Équipe |

Avant d’ouvrir une pull request, lancez les vérifications depuis la racine du dépôt.

```sh
uv run ruff check .
uv run pytest
npm run build -w apps/web
```

Pour modifier une source de données, conservez la date à laquelle chaque observation était réellement disponible. Pour modifier un contrat partagé, faites relire le changement par les responsables des modules concernés. Voir les [règles de contribution](CONTRIBUTING.md) et la [documentation interactive de l’API locale](http://localhost:8000/docs).
