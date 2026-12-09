# MarketGPT

**Le fine-tuning de Qwen3-8B améliore-t-il réellement ses décisions financières ?**

MarketGPT est un laboratoire expérimental consacré à cette question. Il combine analyse du marché, apprentissage supervisé d'un LLM et simulation historique de portefeuilles sur **SPY**, un ETF qui suit le S&P 500.

L'objectif n'est pas de promettre une rentabilité, mais de mesurer ce que la spécialisation du modèle apporte, ou non, à informations et règles d'exécution comparables.

> Projet académique · Soutenance du 11 décembre 2026 · Simulation uniquement, sans ordre réel.

## Démarrage rapide

Choisissez le parcours correspondant à votre objectif. Un simple clone du dépôt ne fournit ni les données privées, ni les poids Qwen, ni l'adaptateur entraîné.

| Je veux… | Prérequis | Parcours |
|---|---|---|
| Ouvrir et vérifier l'application | Python, uv, Node.js | [Installation locale](#1-installation-locale) |
| Utiliser le chat et les observations | Données collectées, serveur Ollama | [Connecter les sources](#2-connecter-les-sources-et-le-chat) |
| Entraîner Qwen et simuler quatre portefeuilles | Pilote privé, GPU compatible, poids et adaptateur | [Expérience sur GPU](#3-entraîner-et-exécuter-une-expérience-sur-gpu) |
| Présenter des résultats sans GPU | Bundle JSON d'une expérience terminée | [Présentation hors ligne](#4-présenter-les-résultats-hors-ligne) |
| Résoudre une erreur | Message d'erreur et environnement utilisé | [Dépannage](#dépannage) |

## Les trois espaces de MarketGPT

| Vue | Fonction |
|---|---|
| **Market Assistant** | Interroger Qwen sur SPY, obtenir une décision argumentée et examiner ses sources. |
| **Market Intelligence** | Explorer les cours, les indicateurs, les actualités et le sentiment disponibles à une date donnée. |
| **Trading Lab** | Évaluer et comparer les modèles à partir d'expériences historiques enregistrées. L'entraînement est lancé en CLI. |

### Trading Lab

![Vue Overview du Trading Lab](docs/screens/trading-lab/overview.png)

*Capture de validation logicielle : données synthétiques et réponses scriptées, pas de performance mesurée de Qwen.*

Le laboratoire réunit quatre onglets :

| Onglet | Ce que l'on peut examiner |
|---|---|
| **Overview** | Courbes de capital, rendement, PnL, drawdown, exposition et comparaison des stratégies. |
| **Model Intelligence** | Réponses aux mêmes entrées, validité, couverture, preuves citées et évaluations humaines disponibles. |
| **Decision Replay** | Une séance à la fois : contexte connu, décisions, puis révélation du résultat réel de la séance suivante. |
| **Experiments** | Configurer une étude, suivre son exécution, retrouver les résultats et les exporter/importer. |

Quatre portefeuilles indépendants commencent par défaut avec **10 000 USD virtuels chacun** :

- **Qwen original** : modèle Qwen3-8B épinglé, sans adaptateur.
- **Qwen spécialisé** : même modèle de base avec l'adaptateur LoRA entraîné par l'équipe.
- **Teacher** : règle déterministe exacte utilisée pour produire les labels d'entraînement.
- **SPY passif** : achat initial et conservation de la position.

Le replay accéléré avance immédiatement d'une séance à la suivante. Il n'est pas nécessaire d'attendre l'ouverture réelle des marchés ni de laisser un ordinateur tourner pendant plusieurs semaines. Le papier prospectif reste un parcours distinct.

## 1. Installation locale

Prérequis : Git, Python 3.11+, [uv](https://docs.astral.sh/uv/), Node.js 22 et npm.

Depuis un nouveau clone :

```bash
git clone https://github.com/groupe-llm/marketgpt.git
cd marketgpt
uv sync --all-packages --locked
npm ci
npm run dev:app -w apps/web
```

Ouvrez [http://localhost:5173](http://localhost:5173). Cette commande lance le frontend Vue et l'API FastAPI. Gardez le terminal ouvert.

Pour un clone existant, récupérez les dernières modifications de main après avoir sauvegardé votre travail local, puis relancez les installations.

**Important :** cette étape démarre les services web, pas les modèles, ni les collecteurs, ni un entraînement. Sans les fichiers et services requis, les vues affichent des erreurs de prérequis. Consultez [le dépannage](#dépannage).

- API : [http://localhost:8000/docs](http://localhost:8000/docs)
- Santé de l'API : [http://localhost:8000/api/health](http://localhost:8000/api/health)

## 2. Connecter les sources et le chat

### Données de marché et actualités

À la racine du dépôt, collectez les cours :

```bash
uv run python -m marketgpt_market_data.collect
```

Pour les actualités, obtenez une clé [Guardian Open Platform](https://open-platform.theguardian.com/access/) et placez-la dans le fichier local `.env` sous la forme `GUARDIAN_API_KEY=...`. Ne commitez jamais cette clé.

```bash
uv run python -m marketgpt_news.collect fetch
uv run --with transformers --with torch python -m marketgpt_news.collect build
uv run python -m marketgpt_news.collect merge
```

| Fichier attendu | Utilisation |
|---|---|
| `data/raw/spy_daily.csv` | Cours et indicateurs |
| `data/news/spy-news.json` | Actualités et sentiment |
| `data/archive/spy-point-in-time.json` | Archive du laboratoire |
| `data/archive/first-seen.json` | Justificatifs de disponibilité des articles |

La collecte peut être nécessaire pour le chat et les observations, mais **ne remplacez pas l'archive figée d'une expérience scientifique par une nouvelle collecte**. Le pilote privé possède ses propres empreintes.

Voir [le guide des données](docs/donnees.md) pour les formats et contrôles. Les articles rétrospectifs ne sont pas automatiquement admissibles dans un replay scientifique : la disponibilité de leur version exacte et de leur score doit être justifiée.

### Ollama : chat et replay individuel

Installez [Ollama](https://ollama.com/download), puis téléchargez le modèle :

```bash
ollama pull qwen3:8b
ollama serve
```

La deuxième commande n'est nécessaire que si le serveur n'est pas déjà actif. Vérifiez le modèle avec `ollama list`.

Sous Linux/macOS, démarrez l'application avec :

```bash
export OLLAMA_HOST=http://localhost:11434
export MARKETGPT_LLM_MODEL=qwen3:8b
export MARKETGPT_ARCHIVE="$PWD/data/archive/spy-point-in-time.json"
export MARKETGPT_LLM_TIMEOUT=600
npm run dev:app -w apps/web
```

Sous Windows PowerShell :

```powershell
$env:OLLAMA_HOST = "http://localhost:11434"
$env:MARKETGPT_LLM_MODEL = "qwen3:8b"
$env:MARKETGPT_ARCHIVE = "$PWD\data\archive\spy-point-in-time.json"
$env:MARKETGPT_LLM_TIMEOUT = "600"
npm run dev:app -w apps/web
```

Si le modèle est hébergé sur un autre ordinateur, remplacez `OLLAMA_HOST` par l'adresse autorisée. Voir [le guide du client LLM](packages/llm/README.md).

Essayez ensuite dans Market Assistant : « SPY au 12 juin 2025, j'achète ou je vends ? ». Consultez la carte de décision puis ses observations.

**Attention : Ollama ne suffit pas pour l'étude comparative à quatre stratégies.** Cette dernière utilise Transformers et PEFT, avec le modèle Hugging Face épinglé et l'adaptateur réellement entraîné.

## 3. Entraîner et exécuter une expérience sur GPU

Le parcours scientifique de référence utilise le [guide Trading Lab pour la soutenance](docs/trading-lab-defence.md). Il fonctionne sur l'environnement GPU Linux de l'école et ne nécessite pas Ollama pour la comparaison.

### A. Préparer l'environnement et le pilote

Utilisez le même commit pour l'entraînement, l'enregistrement de l'adaptateur et les reprises. Vérifiez le pilote NVIDIA et choisissez des roues PyTorch compatibles. Exemple pour CUDA 12.8 :

```bash
uv sync --all-packages --locked
uv pip install --python .venv/bin/python torch==2.8.0 --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv/bin/python -r configs/training/requirements.txt
npm ci
unzip -n ~/MarketGPT-SPY-pilot.zip
sha256sum -c data/SHA256SUMS
export MARKETGPT_ARCHIVE="$PWD/data/archive/spy-point-in-time.json"
export MARKETGPT_TRAIN_CONFIG="$PWD/configs/training/standard.json"
export MARKETGPT_LAB_DB="$PWD/data/training/defence.sqlite3"
bash scripts/gpu.sh preflight
bash scripts/gpu.sh validate
```

Le ZIP est livré séparément à l'équipe ; demandez-le à son détenteur si vous ne l'avez pas. Vérifiez également son empreinte externe dans le [guide GPU](docs/gpu-handover.md). Le pilote inclut les exemples, l'archive et le rapport de qualité. Préparez le cache des poids et l'espace de stockage avant de perdre l'accès à Internet.

| Partition | Nombre d'exemples | Utilisation |
|---|---:|---|
| Train | 248 | Apprentissage supervisé |
| Validation | 75 | Réglages, vérification et estimation du débit |
| Test réservé | 371 | Évaluation finale |

Ces chiffres correspondent au pilote livré, pas à une nouvelle collecte. Relisez `data/training/pilot/review-sample.json` et le rapport `quality.json` avant de figer les paramètres. Aucun article historique ni signal MLP/Transformer n'est admissible dans ce pilote.

### B. Entraîner Qwen

```bash
bash scripts/gpu.sh smoke
bash scripts/gpu.sh train
bash scripts/gpu.sh export
bash scripts/gpu.sh lab smoke-inference
```

- `smoke` : deux étapes pour vérifier la mémoire, les dépendances et la capacité d'entraînement.
- `train` : fine-tuning supervisé, avec checkpoints et courbes de loss.
- `export` : enregistre et contrôle l'adaptateur PEFT.
- `lab smoke-inference` : vérifie les deux variantes sur une entrée de validation.

En cas d'interruption, utilisez `bash scripts/gpu.sh resume` avec le même commit et les mêmes artefacts. Si le profil standard ne tient pas en mémoire, testez `configs/training/low.json` **avant** de figer le protocole. Les GPU plus puissants peuvent utiliser le profil high, sous réserve de validation.

Ne confondez pas la réussite du smoke avec celle de l'entraînement complet.

### C. Lancer l'expérience comparative

Figez la fenêtre de test, les frais, le budget de génération et les paramètres avant de consulter les résultats finaux. Utilisez la validation pour les réglages. Le pilote contient des prix reconstruits : l'option `--allow-reconstructed` reconnaît explicitement cette limite.

Exemple de protocole avec 60 séances :

```bash
bash scripts/gpu.sh lab plan --sessions 60 --allow-reconstructed
bash scripts/gpu.sh lab run --sessions 60 --allow-reconstructed
```

Choisissez le nombre de séances à partir du débit **mesuré** et du temps GPU disponible. Chaque journée de décision peut nécessiter jusqu'à quatre générations Qwen (deux évaluations à entrées fixes et deux décisions séquentielles). Teacher et SPY n'en nécessitent aucune. Des requêtes identiques peuvent réutiliser le cache.

Un run imprime son identifiant au lancement. Après l'avoir noté, utilisez :

```bash
RUN_ID="identifiant-affiche-par-le-run"
bash scripts/gpu.sh lab inspect "$RUN_ID"
# Uniquement si le run a été interrompu et que sa reprise est nécessaire :
bash scripts/gpu.sh lab resume "$RUN_ID"
# Après achèvement :
bash scripts/gpu.sh lab export "$RUN_ID" --output defence.json
```

Les commandes `lab batch` et `lab review` / `lab score` permettent respectivement les études par régime et la revue humaine à l'aveugle. Voir le [protocole complet](docs/trading-lab-defence.md).

### D. Interface interactive sur GPU

Une fois les dépendances GPU installées, démarrez l'API avec le Python de l'environnement existant, afin d'éviter une resynchronisation involontaire des dépendances.

Terminal 1 (mêmes variables que ci-dessus) :

```bash
.venv/bin/python -m uvicorn marketgpt_api.main:app --host 127.0.0.1 --port 8000
```

Terminal 2 :

```bash
npm run dev -w apps/web
```

Ouvrez [Trading Lab](http://localhost:5173/#lab) puis Experiments. Le formulaire de lancement vérifie les prérequis et les artefacts enregistrés. Pour exécuter une comparaison réelle, le modèle et l'adaptateur doivent être disponibles.

## 4. Présenter les résultats hors ligne

Le calcul et la présentation sont séparés. Exécutez les études sur les GPU de l'école, exportez le bundle, puis transférez `defence.json` sur l'ordinateur de soutenance. Conservez également le CSV des métriques.

Sur cet ordinateur, installez les dépendances et compilez l'interface **avant** de vous déconnecter :

```bash
uv sync --all-packages --locked
npm ci
npm run build
.venv/bin/python -m uvicorn marketgpt_api.offline:app --host 127.0.0.1 --port 8000
```

Sous Windows, remplacez la dernière commande par :

```powershell
.venv\Scripts\python.exe -m uvicorn marketgpt_api.offline:app --host 127.0.0.1 --port 8000
```

Ouvrez [http://127.0.0.1:8000/#lab](http://127.0.0.1:8000/#lab), sélectionnez **Import bundle** et importez `defence.json`.

Aucun poids Qwen, GPU, Ollama, fichier d'entraînement ou API externe n'est nécessaire pour lire les résultats enregistrés. Le serveur local doit toutefois rester ouvert pendant la présentation. Le mode hors ligne ne lance pas de nouvelles expériences.

**Parcours jury (3 minutes) :**

1. Overview : comparer les quatre portefeuilles et le risque.
2. Model Intelligence : comparer les deux réponses à une même entrée.
3. Decision Replay : lire une décision avant de révéler le marché suivant.
4. Experiments : montrer la provenance, le protocole et les limites.

## Comment fonctionne l'expérience ?

```mermaid
flowchart TD
    A["Cours SPY et informations admissibles"] --> B["Dataset chronologique"]
    B --> C["Train : QLoRA"]
    B --> D["Validation : réglages"]
    B --> E["Test réservé"]
    C --> F["Adaptateur Qwen"]
    E --> G["Évaluation à entrées fixes"]
    E --> H["Replay séquentiel"]
    F --> G
    F --> H
    G --> I["Métriques et revue humaine"]
    H --> I
    I --> J["Bundle exportable et présentation hors ligne"]
```

**Apprentissage.** Une règle de référence génère une réponse supervisée à partir des informations financières disponibles. QLoRA entraîne des paramètres additionnels, sans réentraîner tous les poids du modèle. La règle fournit une cible d'imitation et non une vérité financière.

**Évaluation à entrées fixes.** Les deux Qwen reçoivent exactement le même contexte et état de portefeuille. On mesure notamment la validité, la cohérence, les preuves citées, la couverture et l'exactitude directionnelle. La qualité des justifications et du risque nécessite une revue humaine.

**Replay séquentiel.** Chaque stratégie possède son propre portefeuille. À la clôture J + 15 minutes, les décisions sont enregistrées avec les informations admissibles. L'exécution virtuelle intervient à l'ouverture de J+1, avec frais et glissement ; la clôture permet ensuite la valorisation. Le moteur de calcul est indépendant du LLM. Les portefeuilles peuvent diverger naturellement.

**Interprétation.** On compare rendement, PnL, drawdown, volatilité, exposition, turnover et coûts ; le Sharpe n'est affiché que si ses conditions de calcul sont remplies. Les rendements sont des rendements de prix en USD, hors dividendes. Une surperformance sur une fenêtre ne démontre ni rentabilité future ni significativité statistique.

## Dépannage

| Symptôme | Vérification / action |
|---|---|
| Interface ouverte mais API inaccessible | Vérifiez le terminal API et `/api/health`. Relancez depuis la racine. |
| Cours ou actualités absents | Contrôlez les fichiers de collecte et la clé Guardian ; les erreurs 503 indiquent généralement la source manquante. |
| Ollama inaccessible / modèle absent | Vérifiez le serveur, `OLLAMA_HOST` et `ollama list`. |
| Chat lent / timeout | Sur CPU, augmentez `MARKETGPT_LLM_TIMEOUT` ou utilisez un serveur GPU autorisé. |
| Trading Lab : archive absente ou refusée | Vérifiez `MARKETGPT_ARCHIVE`, le chemin absolu, le calendrier, le manifeste et les empreintes. |
| Lancement comparatif refusé | Vérifiez le pilote, les dépendances GPU, les poids épinglés, l'adaptateur exporté et `lab smoke-inference`. Un simple Ollama actif ne suffit pas. |
| CUDA indisponible / mémoire insuffisante | Exécutez `preflight`, vérifiez le pilote et testez un profil plus léger sur la validation. |
| Le replay s'arrête sur une réponse invalide | Consultez le journal et la génération brute avec `lab inspect`. Corrigez la cause sur la validation avant de figer un nouveau protocole. Reprendre sans correction peut reproduire la même erreur. |
| Expérience introuvable | Vérifiez que l'API et le worker utilisent le même `MARKETGPT_LAB_DB`. |
| Mode hors ligne sans résultats | Importez un bundle valide d'une expérience terminée. Ce mode ne génère pas de résultats. |

Pour signaler un problème, joignez le commit (`git rev-parse HEAD`), la commande utilisée, le message exact, le journal backend et l'état des prérequis. Ne joignez ni clés API ni fichiers privés à un ticket public.

## État de validation et limites

État documenté par la [livraison Trading Lab #11](https://github.com/groupe-llm/marketgpt/pull/11) :

| Élément | Evidence |
|---|---|
| Moteur comparatif et interface | 101 tests Python annoncés réussis, build TypeScript/Vite réussi |
| Replay et import hors ligne | Parcours navigateur vérifié sur une fixture synthétique |
| Pilote SPY | 1 232 séances réelles reconstruites ; partitions et tokenizer contrôlés |
| Teacher et SPY passif | Comptabilité exercée sur 75 séances réelles de validation |
| Isolation de l'adaptateur | Vérifiée sur un Qwen miniature CPU avec PEFT |
| Qwen3-8B et adaptateur de l'équipe | Entraînement et expérience réelle restent à valider sur le matériel cible |

Les prix historiques du pilote sont reconstruits à partir de Yahoo Finance et leur disponibilité passée est supposée. La provenance exacte des versions historiques et la mémorisation du modèle préentraîné ne sont pas entièrement établies. Aucun historique de news admissible ni prévision approuvée ne figure dans ce pilote. Les captures synthétiques ne sont pas des résultats expérimentaux.

## Architecture et contributions

Monorepo Python (uv), FastAPI et Vue 3/TypeScript, visualisations ECharts, persistance SQLite. Le laboratoire réutilise les modules de données, contrats, inférence et comptabilité existants.

| Module | Référent |
|---|---|
| [Cours et indicateurs](packages/market_data) | Thomas |
| [Actualités et sentiment](packages/news) | Macéo |
| [Client LLM](packages/llm) | Xayma |
| [Prompts et décisions](packages/decision) | Sunraku |
| [Evaluation, replay et fine-tuning](packages/evaluation) | Saad |
| [Frontend](apps/web) et [API](apps/api) | Adam |
| [Contrats partagés](packages/contracts) | Équipe |

Avant d'ouvrir une PR, depuis un environnement de développement standard :

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
npm run lint -w apps/web
npm run test -w apps/web
npm run build -w apps/web
```

Si vous modifiez une route ou un schéma de l’API, régénérez les types du client (`uv run python -m marketgpt_api.openapi apps/web/openapi.json` puis `npm run gen:api -w apps/web`) et committez les deux fichiers : la CI vérifie leur concordance. Le parcours navigateur complet du Trading Lab tourne chaque nuit (workflow `nightly.yml`).

Sur un environnement GPU avec des dépendances supplémentaires, utilisez directement `.venv/bin/ruff` et `.venv/bin/pytest`.

## Documentation

- [Trading Lab : protocole, GPU, reprise, export et soutenance](docs/trading-lab-defence.md)
- [Préparation du GPU et pilote privé](docs/gpu-handover.md)
- [Journal d'exploitation GPU et analyse des runs low et high](docs/journal-gpu-2026-12-08.md)
- [Préparation de la soutenance : diapositives, démo, questions du jury](docs/soutenance-preparation.md)
- [Fine-tuning financier : méthode et évaluation](docs/financial-sft.md)
- [Collecte et provenance des données](docs/donnees.md)
- [Replay individuel et papier prospectif](docs/trading-lab.md)
- [Règles de contribution](CONTRIBUTING.md)
