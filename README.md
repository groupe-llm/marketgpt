# MarketGPT

**À informations égales, spécialiser Qwen3-8B en finance améliore-t-il ses décisions ?** MarketGPT étudie cette question sur SPY, un fonds coté qui suit l’indice américain S&P 500. Le modèle propose la part d’un portefeuille virtuel à investir. Un simulateur exécute ensuite la décision et calcule le résultat.

| Je veux… | Par où commencer |
|---|---|
| Essayer les trois écrans sur mon ordinateur | [Lancer la démo](#lancer-la-démo), puis [suivre une décision](#essayer-les-trois-écrans) |
| Comprendre ce que le modèle apprend | [Voir comment un exemple devient une décision](#du-jeu-de-données-au-portefeuille) |
| Entraîner Qwen sur le GPU du laboratoire | [Installer les dépendances et choisir un profil GPU](docs/financial-sft.md#installation-sur-le-gpu-académique) |
| Développer ou vérifier une modification | [Retrouver le module et les commandes de test](#contribuer) |

**Séance GPU du 7 décembre.** Le pilote SPY est prêt à décompresser sur la machine du laboratoire. Le guide indique comment contrôler son empreinte, lancer deux pas de QLoRA, reprendre un entraînement et ouvrir les résultats dans Trading Lab. [Mode opératoire GPU](docs/gpu-handover.md)

## Lancer la démo

Il faut Git, Python 3.11 ou supérieur, [uv](https://docs.astral.sh/uv/) et Node.js 22 avec npm. L’application n’a pas de données de démonstration : elle lit les cours et actualités collectés et interroge Qwen via Ollama. Commencez par [brancher les sources](#brancher-les-sources) ; sinon, chaque écran affiche l’erreur de la source manquante.

```sh
git clone https://github.com/groupe-llm/marketgpt.git
cd marketgpt
uv sync --all-packages --locked
npm ci
npm run dev:app -w apps/web
```

Ouvrez **[MarketGPT sur localhost:5173](http://localhost:5173)**. La dernière commande démarre l’interface Vue et l’API FastAPI. Gardez ce terminal ouvert pendant la visite. Si l’interface ne reçoit aucune réponse, [vérifiez que l’API répond](http://localhost:8000/api/health).

## Essayer les trois écrans

1. **Market Assistant — obtenir une décision.** Posez la question « SPY au 2025-06-03, j’achète ou je vends ? ». La carte affiche l’action proposée, son horizon, sa justification et la source utilisée.
2. **Market Intelligence — examiner les indices.** Sur la carte, cliquez sur **Inspecter les observations**. Vous retrouvez la date de la question. Survolez la courbe pour lire une clôture, puis examinez les articles, leur provenance et les éventuels signaux de modèles.
3. **Trading Lab — voir ce que la décision aurait donné.** Avec `MARKETGPT_ARCHIVE` défini, ouvrez **Configurer une expérience**, choisissez une période couverte par l’archive et cliquez sur **Démarrer**. Qwen décide à chaque séance via Ollama. Sélectionnez ensuite une décision dans le journal, lisez ce que le système savait, puis cliquez sur **Révéler le résultat observé**. L’ordre est simulé à l’ouverture de la séance suivante. La courbe **SPY passif** montre ce qu’aurait donné l’achat initial de SPY suivi de sa conservation.

![Trading Lab, avec la valeur du portefeuille et la courbe de comparaison de SPY](docs/screens/lab.png)

## Du jeu de données au portefeuille

1. **Construire un exemple.** Pour une séance donnée, on rassemble les cours déjà connus, la position du portefeuille et les actualités dont la disponibilité est attestée. Une règle documentée produit une réponse de référence avec une action, une exposition cible et une justification.
2. **Spécialiser Qwen.** Le modèle apprend à produire cette réponse sur la période d’entraînement. LoRA ajuste un petit ensemble de paramètres supplémentaires. La validation sert à suivre l’apprentissage. La période de test reste réservée à l’évaluation finale.
3. **Tester les décisions.** Qwen original et Qwen spécialisé lisent les mêmes observations. Le simulateur enregistre chaque décision avant de révéler le prochain cours d’ouverture. Il applique les frais et suit la valeur de chaque portefeuille au fil des séances.

**Exemple de lecture du journal.** Une exposition de 80 % signifie que 8 dollars sur 10 sont investis dans SPY. Si le modèle vise 50 %, il demande de vendre une partie de la position à l’ouverture suivante. La cible décrit son intention. Le journal permet ensuite de vérifier le prix obtenu, les frais et la valeur du portefeuille.

## Brancher les sources

L’application utilise uniquement les vrais cours de SPY, des actualités datées et Qwen3-8B. Chaque source manquante produit une erreur explicite (HTTP 503 avec la commande à lancer) :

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
   $env:MARKETGPT_LLM_TIMEOUT = "600"
   $env:MARKETGPT_ARCHIVE = "$PWD\data\archive\spy-point-in-time.json"
   npm run dev:app -w apps/web
   ```
   Sous Linux ou macOS, placez les mêmes variables devant la commande (`MARKETGPT_LLM_TIMEOUT=600 … npm run dev:app -w apps/web`). `OLLAMA_HOST` désigne un serveur distant si Ollama ne tourne pas en local.

## Passer de la démo à l’expérience scientifique

| Votre objectif | Ce qu’il vous faut | Guide |
|---|---|---|
| Présenter une décision puis son résultat, y compris hors ligne | Une expérience déjà enregistrée dans le journal du laboratoire | [Parcours de soutenance et journal de replay](docs/trading-lab.md) |
| Récupérer les cours SPY et les actualités historiques | uv et une clé gratuite du Guardian | [Collecter les cours SPY et les actualités](docs/donnees.md) |
| Utiliser Qwen dans le chat | Un serveur Ollama accessible, en local, sur Colab ou sur le serveur GPU, et le modèle configuré, par défaut `qwen3:8b` | [Configurer le client LLM](packages/llm/README.md) |
| Entraîner Qwen3-8B sur des exemples financiers | Une archive SPY horodatée, un GPU CUDA et le profil LoRA ou QLoRA adapté | [Construire le dataset, vérifier le GPU et lancer l’entraînement](docs/financial-sft.md) |
| Comparer Qwen original et Qwen spécialisé | Le checkpoint de base épinglé, l’adaptateur entraîné et des données de test réservées | [Évaluation comparative et lecture des résultats](docs/financial-sft.md) |

**Ce que l’on mesure.** Le test à entrées fixes donne exactement le même dossier aux deux modèles. On peut ainsi comparer leur respect du format, les éléments qu’ils citent et la cohérence de leurs décisions. En replay, chacun gère ses propres 10 000 USD virtuels. Après un premier achat différent, leurs liquidités et leurs positions peuvent diverger. Les deux portefeuilles conservent les mêmes règles de frais, de glissement et d’exécution à l’ouverture suivante.

**État des résultats.** Le dépôt fournit la chaîne d’entraînement et d’évaluation, ainsi que la collecte des données réelles. Le pilote du 6 décembre contient 248 exemples d’entraînement, 75 de validation et 371 de test sur cours réels reconstruits. Les actualités historiques ont été exclues faute de preuve de disponibilité. Un test CPU sur un Qwen miniature a exercé la reprise et le rechargement de l’adaptateur. La performance du Qwen3-8B reste à mesurer sur le GPU. Les valeurs de la capture ci-dessus proviennent d’une ancienne fixture de démonstration, supprimée depuis.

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
uv run ruff format --check .
uv run pytest
npm run lint -w apps/web
npm run test -w apps/web
npm run build -w apps/web
```

Si vous modifiez une route ou un schéma de l’API, régénérez les types du client (`uv run python -m marketgpt_api.openapi apps/web/openapi.json` puis `npm run gen:api -w apps/web`) et committez les deux fichiers : la CI vérifie leur concordance. Le parcours navigateur complet du Trading Lab tourne chaque nuit (workflow `nightly.yml`).

Pour modifier une source de données, conservez la date à laquelle chaque observation était réellement disponible. Pour modifier un contrat partagé, faites relire le changement par les responsables des modules concernés. Voir les [règles de contribution](CONTRIBUTING.md) et la [documentation interactive de l’API locale](http://localhost:8000/docs).
