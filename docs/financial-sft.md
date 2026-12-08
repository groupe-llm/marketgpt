# Spécialiser Qwen et mesurer ce qui change

**Question.** À information égale, une adaptation supervisée améliore-t-elle la lecture des signaux, la fiabilité des décisions structurées et la gestion du risque ? Le résultat financier est une mesure distincte. Un rendement supérieur sur une seule trajectoire reste descriptif.

## État de livraison

Le socle est la PR #2 fusionnée à 08fa0ee. Le replay utilise ses phases décision, exécution et clôture, son calendrier XNYS, ses contrôles d'exposition et son portefeuille passif. Les variantes spécialisées passent par Transformers et PEFT. Le client Ollama de Xayma et les contrats de Sunraku restent disponibles. La branche de Macéo expose un normaliseur Finnhub. Thomas fournit les cours et les indicateurs. Les prédictions issues du dépôt Blind Replay à 3a823da restent désactivées en l'absence d'artefacts dont le prétraitement, la période d'ajustement et la cible sont vérifiés.

La machine de livraison ne dispose d'aucun GPU CUDA. L'archive SPY se construit localement avec le [guide des données](donnees.md) : cours Yahoo et actualités du Guardian notées par FinBERT, avec leur fichier de reçus. Aucune mesure de performance du Qwen 8B ou du marché n'est livrée. Une exécution CPU de deux étapes sur un modèle Qwen3 minuscule initialisé aléatoirement avec le tokenizer épinglé a exercé masquage, entraînement LoRA, validation et écriture de checkpoint. Ce contrôle logiciel ne donne aucune estimation des performances du 8B.

Voir le [parcours GPU avec le pilote préparé](gpu-handover.md).

## Installation sur le GPU académique

Depuis la racine du dépôt sous Linux, choisir le GPU visible et un espace de stockage persistant pour les poids et checkpoints. Prévoir la place pour les cinq shards, le cache et plusieurs checkpoints. Vérifier la compatibilité du pilote avec la distribution CUDA de PyTorch du laboratoire. Exemple pour un hôte compatible CUDA 12.8 :

```bash
uv sync --all-packages --locked
uv pip install --python .venv/bin/python torch==2.8.0 --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv/bin/python -r configs/training/requirements.txt
export CUDA_VISIBLE_DEVICES=0
export MARKETGPT_ARCHIVE=/absolute/path/spy-point-in-time.json
export MARKETGPT_TRAIN_CONFIG="$PWD/configs/training/standard.json"
export MARKETGPT_COMPARISON_DIR="$PWD/data/training/final"
.venv/bin/python -m marketgpt_eval.training.train --preflight
```

Utiliser le Python de cet environnement pour toutes les commandes suivantes. Le préflight donne versions, CUDA, VRAM libre/totale, BF16 et espace disque. En cas de CUDA indisponible, corriger la visibilité du GPU et la compatibilité pilote/PyTorch. Les dépendances GPU restent hors de la CI principale. Valider bitsandbytes par un vrai pas NF4 sur la machine cible.

| Profil JSON | Choix à tester |
|---|---|
| low | NF4, rang 8, longueur 1024, micro-lot 1 |
| standard | NF4 double quantification, rang 16, alpha 32, dropout 0,05, longueur 2048, lot effectif 16 |
| high | Poids non quantifiés, LoRA rang 16, micro-lot 2, accumulation 8 |

Chaque profil utilise un répertoire de sortie distinct. Vérifier le fit avec le smoke. Réduire la taille du micro-lot ou du contexte uniquement avant de figer le protocole. Les exemples trop longs produisent une erreur explicite.

## Sources et étiquettes

Le [guide des données](donnees.md) produit l'archive (`data/archive/spy-point-in-time.json`) et ses reçus (`data/archive/first-seen.json`). Le format Tape du [guide du laboratoire](trading-lab.md) exige SPY, des barres brutes consécutives, des cours d'ouverture et de clôture et des temps de disponibilité avec fuseau. Vérifier les versions réellement disponibles et l'absence de split. Les dividendes en espèces de l'archive sont crédités aux portefeuilles du Trading Lab, sans réinvestissement ; ils n'entrent pas dans les exemples d'entraînement. Le simulateur est local et virtuel.

**Actualités.** `python -m marketgpt_news.collect merge` ajoute les articles du Guardian à l'archive et écrit le fichier de reçus. Le reçu couvre la version locale du texte et du score à la date de construction ou plus tard. Une reconstruction récente exclut donc ces articles des décisions anciennes. Pour une autre source, convertir les articles archivés au type `Article` de `marketgpt_eval.tape` (titre, résumé, score, published_at et available_at avec fuseau). Le normaliseur de feat/news initialise available_at à published_at. Il faut alors fournir un fichier JSON qui associe le digest de chaque version exacte de l'article à sa première observation attestée (ISO avec fuseau). La clé est digest(article.model_dump(mode="json")), après conversion en Article. L'horodatage doit couvrir aussi le résumé et le score effectivement disponibles. Sans ce fichier, les prompts spécialisés omettent les articles. La voie équipe du dashboard lit les mêmes fichiers collectés. Les poids préentraînés peuvent avoir mémorisé des textes antérieurs.

**Exemple supervisé.** Chaque ligne contient session, snapshot_id, context et label. Le contexte compact décrit SPY, rendement sur six clôtures au maximum, volatilité journalière, nouvelles attestées, prévisions approuvées, liquidités, valeur et exposition. La date du marché et les cours futurs sont absents du texte d'entraînement. L'exposition de départ de chaque exemple est tirée de façon déterministe à partir de la séance : 10 % des exemples partent de 0 %, 10 % de 100 %, les autres d'une exposition uniforme entre les deux. Le modèle apprend ainsi à partir d'expositions proches de celles qu'il rencontre en portefeuille. La distribution de ces états est construite. La distribution des observations dépend de la période et du sous-échantillonnage temporel.

La politique déterministe versionnée donne un exemple de comportement explicable. Elle compare la variation au seuil de ±0,5 %, plafonne la cible si les signaux divergent ou si la volatilité journalière dépasse 1,5 %, rapporte les signaux et l'incertitude. Depuis `trend-risk-imitation-v3`, elle répond HOLD quand la cible diffère de l'exposition actuelle de moins de 2 points (rééquilibrage minimal du Trading Lab) ; un HOLD conserve les parts et sa cible est ignorée. Les réponses enseignent l'imitation d'une règle et l'usage des données. Elles ne constituent pas une vérité financière. La compréhension du texte libre reste une limite, surtout quand l'enseignant se fonde sur un score de sentiment. Un enseignant génératif plus puissant pourrait diversifier les réponses mais introduirait mémorisation, assertions non étayées et besoin de revue. Aucun service enseignant n'est appelé ici.

**Séparation.** Le protocole JSON fourni est provisoire. Avant la collecte finale, fixer les bornes selon la couverture effective. Six clôtures, fenêtre de news de sept jours et horizon suivant doivent rester dans leur split. Le stride de deux en apprentissage vise un pilote de quelques centaines de lignes pour deux ans de données complètes. Ne pas imposer un nombre final en dupliquant les exemples. La liste approved_models exige une revue externe du SHA, des features, du prétraitement et du dernier ajustement antérieur à la période. Les modèles absents restent exclus.

```bash
P=.venv/bin/python
export MARKETGPT_ARCHIVE="$PWD/data/archive/spy-point-in-time.json"
$P -m marketgpt_eval.training.data --protocol configs/training/protocol.json --output data/training/pilot   --receipts "$PWD/data/archive/first-seen.json"   # sans reçus, les articles sont omis
$P -m marketgpt_eval.training.validate data/training/pilot
```

Le manifeste enregistre hashes, protocole, source et distributions (actions, régimes, couverture, tailles et groupes de signaux similaires). La validation reconstruit les lignes depuis l'archive et vérifie les sorties, allocations et doublons. Examiner review-sample.json, notamment les observations contradictoires, avant de lancer le GPU. Conserver la revue signée séparément. Les données réelles, les poids et les exports locaux restent hors du dépôt.

### Passage au protocole v3

La politique `trend-risk-imitation-v3` et le prompt d'allocation ont changé (HOLD, rééquilibrage minimal, expositions de départ). Un jeu de données ou un adaptateur construit avant ce changement ne correspond plus au prompt servi en évaluation : reconstruire l'archive (pour les dividendes), régénérer le pilote avec les commandes ci-dessus, le valider, puis relancer le smoke et l'entraînement complet. Les cohortes et replays déjà commencés avec l'ancien protocole ne peuvent pas être repris ; leurs résultats terminés restent lisibles et exportables.

### Variante avec actualités (hypothèse de disponibilité)

Avec les reçus attestés, une collecte récente exclut tous les articles des décisions passées : le pilote standard ne contient alors aucune actualité (`news_rows` nul). Les profils `news` et `news-text` les réintroduisent sous une hypothèse explicite : chaque article est supposé disponible à sa date normalisée (dernière version, fin de journée pour un direct) plus 15 minutes, et son score FinBERT, issu d'un modèle figé, aurait été le même à l'époque. Cette disponibilité n'est pas attestée. L'archive le porte dans sa version (`+assumed-news-…-pub15m`) et dans sa source, ce qui la distingue de toute archive attestée.

Les deux profils partagent le même jeu `data/training/pilot-news` et les réglages du profil standard. Ils ne diffèrent que par ce que lit le modèle :

| Profil | Le modèle lit | Adaptateur |
|---|---|---|
| `news` | titre, résumé et score FinBERT de chaque article | `data/training/adapter-news` |
| `news-text` | titre et résumé seulement | `data/training/adapter-news-text` |

L'enseignant étiquette toujours à partir du score : il plafonne la cible à 50 % quand le sentiment moyen contredit la variation. Avec `news`, le modèle peut recopier un nombre. Avec `news-text`, il doit juger lui-même le ton des articles pour reproduire ce plafond, ce qui justifie un modèle de langage. Sa réponse supervisée n'énonce pas le sentiment moyen qu'il ne voit pas. Le contexte stocké garde le score, pour l'audit et l'enseignant.

```bash
cp /chemin/vers/spy-news.json data/news/        # produit par marketgpt_news.collect build
bash scripts/gpu.sh news-data                   # prix, dividendes, news supposées, pilote, audit
grep -o '"news_rows": [0-9]*' data/training/pilot-news/manifest.json
bash scripts/train-news.sh news-text 2          # profil, index GPU de nvidia-smi ; session tmux
bash scripts/train-news.sh news 2               # après la fin du précédent
```

`train-news.sh` contrôle les longueurs, lance le smoke puis l'entraînement et enregistre l'adaptateur dans une session tmux `train-<profil>`, avec le journal `train-<profil>.log`. Relancé, il reprend un entraînement interrompu ou saute les étapes terminées. Les articles entrent dans le contexte, dix au plus par décision. Sur la période d'entraînement, les poids préentraînés peuvent avoir vu ces articles.

## Entraînement et récupération

```bash
P=.venv/bin/python
$P -m marketgpt_eval.training.evaluate --baseline --output data/training/base-validation
$P -m marketgpt_eval.training.train --config "$MARKETGPT_TRAIN_CONFIG" --smoke
$P -m marketgpt_eval.training.train --config "$MARKETGPT_TRAIN_CONFIG"
# Après interruption du run complet, avec le même commit, profil et manifeste :
$P -m marketgpt_eval.training.train --config "$MARKETGPT_TRAIN_CONFIG" --resume
$P -m marketgpt_eval.training.export data/training/registry.json
```

Le baseline utilise la validation. Le smoke écrit dans un dossier distinct et enregistre deux pas, le pic mémoire, les tokens, la durée et une estimation du temps complet. Diviser les tokens vus par la durée pour obtenir le débit, padding inclus selon Transformers. Les évaluations et écritures de checkpoint affectent cette estimation. Un smoke CPU avec un petit modèle ne peut pas dimensionner le GPU. Les logs réels et loss.png sont générés par Trainer. Une reprise exige le checkpoint et le manifeste correspondant. Choisir un intervalle inférieur au nombre de pas du pilote pour disposer de checkpoints intermédiaires.

Le préentraînement apprend des représentations générales à partir de texte. Ici le fine-tuning met à jour des matrices LoRA sur les projections d'attention. Le reste des poids demeure gelé. L'inférence génère une décision sans gradients. Le tokenizer utilise le chat template Qwen, thinking désactivé. Seuls les tokens de la réponse JSON et de fin sont supervisés. Le padding et le préfixe utilisateur sont masqués.

Le checkpoint Qwen/Qwen3-8B épinglé dans les profils est 90bb9b8a6d426ebaed1861fda9e5435d2f0984c0, daté du 28 avril 2025 dans l'historique Hugging Face. Le dépôt de cette révision contient le tokenizer et cinq shards. La famille a été annoncée le 29 avril 2025. Le modèle conversationnel original est déjà post-entraîné par son éditeur. Son cutoff exact et l'équivalence bit à bit avec le tag Ollama qwen3:8b de l'équipe ne sont pas établis. La comparaison emploie la même révision HF dans les deux bras, avec le même backend, le même décodage greedy et la même quantification. Le modèle spécialisé ajoute l'adaptateur PEFT contrôlé par SHA-256. Le registre exporté documente son emplacement. La voie de déploiement testable est PEFT natif. Aucun import GGUF/Ollama de l'adaptateur n'est certifié.

## Test final et soutenance

```bash
P=.venv/bin/python
$P -m marketgpt_eval.training.evaluate --output "$MARKETGPT_COMPARISON_DIR"
npm ci
npm run dev:app -w apps/web
```

Figer le protocole, le profil GPU, le commit et les versions avant le test final. Les deux variantes répondent d'abord aux mêmes entrées complètes. Le CSV et les JSON conservent le texte brut, les erreurs, les scores et la latence. L'exactitude directionnelle porte sur les sorties avec une direction valide. Rapporter le taux de couverture à côté de cette exactitude. Les indicateurs de grounding automatique vérifient les identifiants cités. Les assertions en prose nécessitent une revue humaine. Coter chaque réponse de review-blind.json, à l'aveugle de la clé séparée, sur trois axes (0 absent/erroné, 1 partiel, 2 correct et étayé) : interprétation du signal et des contradictions, fidélité des affirmations aux entrées, risque et incertitude. Consigner les assertions non soutenues et le désaccord des relecteurs. Aucun score humain n'est prérempli.

Le replay ouvre ensuite deux portefeuilles indépendants et enregistre la décision des deux variantes avant de passer à l'exécution à l'ouverture suivante. Les deux commencent à 10 000 USD avec les coûts du Trading Lab. Les informations financières sont communes, leurs expositions ultérieures peuvent diverger. La direction est jugée à la prochaine séance ouverture → clôture. Les rendements de portefeuille incluent aussi les positions conservées. Les erreurs restent visibles. Le replay comparatif s'arrête sur échec, sans inférence de remplacement. Relancer la commande après une interruption du processus réutilise les réponses fixes et le journal SQLite. Un échec enregistré reste à examiner. La base du replay comparatif doit rester dédiée à cette commande et ne pas être utilisée par un scheduler externe.

Dans Market Assistant, ouvrir la section Qwen et choisir une séance archivée et une variante. Dans Market Intelligence, examiner les signaux puis comparer les deux interprétations sur la même date. Le scénario interactif commun utilise 50 % d'exposition. Dans Trading Lab, ouvrir « Entraînement et comparaison Qwen ». Montrer paramètres effectivement entraînés, pertes, état des expériences, trois courbes et une décision avant de révéler le résultat. Cette lecture utilise les artefacts locaux et peut être présentée sans GPU. Avec aucun artefact disponible, l'interface indique son absence. Le forward paper trading existant reste disponible. L'orchestration prospective appariée n'a pas été activée.

Avant fusion : uv run ruff check ., uv run ruff format --check ., uv run pytest, npm ci, npm run lint -w apps/web, npm run test -w apps/web, npm run build -w apps/web. Sur GPU, garder le rapport de préflight, le smoke réel et un export de chaque variante avec ses sorties brutes avant toute conclusion scientifique.

Sources : [checkpoint épinglé](https://huggingface.co/Qwen/Qwen3-8B/tree/90bb9b8a6d426ebaed1861fda9e5435d2f0984c0) et [annonce Qwen](https://qwenlm.github.io/blog/qwen3/).
