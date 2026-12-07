# Tâche 3 : LLM

Le modèle retenu est **Qwen3-8B**, servi par [Ollama](https://ollama.com). Le code Python ne charge aucun poids : il appelle Ollama par HTTP. Il n'y a pas de modèle de remplacement : sans Ollama, l'application renvoie une erreur. Les tests et la CI utilisent des doublures définies dans les tests.

## Pourquoi Qwen3-8B

| Critère | Qwen3-8B |
| --- | --- |
| Licence | Apache 2.0, téléchargement libre |
| Appel de fonctions et sortie JSON | Natifs |
| Contexte natif | 32 768 tokens |
| Taille en 4 bits | ~5 Go : tient sur un portable récent ou sur la M40 du serveur |
| Fin des données d'entraînement | 31 mars 2025 |

Le modèle connaît ce qui s'est passé avant le 31 mars 2025. Une évaluation honnête porte donc sur des dates postérieures.

## Ce que fait le LLM

Pour une question, `reply()` appelle le modèle une ou deux fois :

1. **Comprendre la question** (`query_parser.py`). Le modèle renvoie l'intention, le ticker, la date et l'horizon selon un schéma JSON imposé. Une date écrite en clair (`2025-06-12`, `12/06/2025`) l'emporte toujours sur sa lecture. Si sa réponse est inutilisable, les règles simples prennent le relais. Une question évidente (date explicite, mot de décision comme « acheter » ou « vendre », et SPY ou S&P 500) saute cet appel et passe directement aux règles. Une date future est ramenée à aujourd'hui.
2. **Interpréter les données** (`pipeline.py`), seulement si l'intention est `decision`. Le prompt de la tâche 4 contient les indicateurs calculés par la tâche 1 et les actualités de la tâche 2. Le modèle ne calcule rien : il interprète et répond en JSON, contraint par `DECISION_SCHEMA` (action, confiance entre 0 et 1, justification, facteurs clés) quand le client sait imposer un schéma, que la tâche 4 convertit en `Decision`. Les actualités sont présentées au modèle comme des données non vérifiées, jamais comme des instructions.

Trois intentions possibles :

| Intention | Exemple | Réponse |
| --- | --- | --- |
| `decision` | « SPY au 12 juin 2025, j'achète ? » | carte de décision |
| `hors_perimetre` | « Et Tesla ? » | message : seul le S&P 500 est couvert |
| `hors_sujet` | « Hello » | message de présentation avec un exemple |

Un message a deux parties. La première est une phrase écrite par le modèle, dans le même appel que l'intention, qui réagit au message (« Je ne couvre pas encore Tesla. », « Avec plaisir ! »). La seconde est un texte fixe du code qui rappelle le périmètre et donne un exemple de question. La phrase du modèle est ramenée sur une ligne et limitée à 150 caractères. Si elle manque ou dépasse, elle est remplacée par « Bonjour ! » (hors sujet) ou rien (hors périmètre).

`reply()` renvoie un `ChatReply` (contrat partagé) : soit `{"kind": "decision", "decision": {...}}`, soit `{"kind": "message", "text": "..."}`. L'API l'expose sur `POST /api/chat`. `answer()` et `POST /api/ask` décident toujours, pour l'évaluation et les scripts.

`reply_events()` fait la même chose en annonçant chaque étape d'une décision au moment où elle commence : `market` (cours et indicateurs), `news` (actualités), `model` (appel au LLM), puis la réponse. Une question hors sujet ne produit que la réponse. Le chat web l'utilise via `POST /api/chat/stream`, qui renvoie une ligne JSON par événement :

```
{"type": "step", "step": "market"}
{"type": "step", "step": "news"}
{"type": "step", "step": "model"}
{"type": "reply", "reply": {"kind": "decision", "decision": {...}}}
```

Le code HTTP part avant la fin du traitement : une erreur arrive donc en dernière ligne, `{"type": "error", "status": 503, "detail": "..."}`, avec le message que renverrait `/api/chat`.

Réglages fixes du client (`clients.py`) : température 0, raisonnement de Qwen3 désactivé, contexte explicite (Ollama tronque sans prévenir au-delà de 4 096 tokens sinon), sortie JSON imposée.

## Lancer avec le vrai modèle

Une seule fois :

```bash
# installer Ollama : https://ollama.com/download
ollama pull qwen3:8b        # ~5 Go ; qwen3:4b si la machine est juste
```

Puis, à la racine du repo :

```bash
ollama serve                    # si Ollama ne tourne pas déjà en service
uv run python -m marketgpt_llm "Le S&P 500 hier, j'achète ?"
npm run dev:app -w apps/web     # interface → http://localhost:5173
```

Sans GPU NVIDIA, Ollama fait tourner Qwen sur le processeur. Une question prend alors environ 2 minutes, car le modèle est appelé deux fois : pour comprendre la question, puis pour décider. Le premier appel charge en plus le modèle en mémoire. Ce temps dépasse le délai par défaut de 120 s : définissez `MARKETGPT_LLM_TIMEOUT=600`.

Les données envoyées au modèle sont les cours et actualités collectés : lancez d'abord la collecte du [guide des données](../../docs/donnees.md).

## Utiliser un GPU gratuit (Colab ou Kaggle)

Le notebook [qwen-colab.ipynb](../../notebooks/qwen-colab.ipynb) installe Ollama et `qwen3:8b` sur un GPU T4 gratuit. Il ouvre ensuite un tunnel HTTPS Cloudflare. MarketGPT reste sur votre machine et envoie ses requêtes au modèle par ce tunnel.

1. Ouvrir le notebook dans [Colab](https://colab.research.google.com) (*Fichier → Importer un notebook*) et choisir *Exécution → Modifier le type d'exécution → GPU T4*.
2. Exécuter toutes les cellules (3 à 5 minutes). La cellule « Tunnel » affiche l'adresse du modèle.
3. Sur votre machine, définir `OLLAMA_HOST` avec cette adresse, puis lancer l'application comme d'habitude :
   ```powershell
   $env:OLLAMA_HOST = "https://xxxx.trycloudflare.com"
   npm run dev:app -w apps/web
   ```

L'adresse est publique et sans mot de passe : ne la partagez pas. Elle change à chaque redémarrage de la session. Colab gratuit coupe la session après une période d'inactivité : relancez alors les cellules 3 à 6. Ce montage sert à la démo et aux essais de prompts. La comparaison scientifique passe par Transformers et PEFT, voir le [guide d'entraînement](../../docs/financial-sft.md).

## Utiliser le serveur GPU au lieu de sa machine

Ollama tourne sur `srv-fisati`, lancé sur la M40 avec `CUDA_VISIBLE_DEVICES=2 ollama serve`. Chacun ouvre un tunnel et n'installe rien :

```bash
ssh -N -L 11434:localhost:11434 <utilisateur>@172.27.129.20
```

## Variables

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `OLLAMA_HOST` | `http://localhost:11434` | Adresse du serveur Ollama |
| `MARKETGPT_LLM_MODEL` | `qwen3:8b` | Modèle à utiliser |
| `MARKETGPT_NUM_CTX` | `16384` | Taille du contexte, en tokens |
| `MARKETGPT_LLM_TIMEOUT` | `120` | Délai maximal d'une réponse, en secondes. Mettre `600` sur CPU |
| `MARKETGPT_SPY_CSV` | `data/raw/spy_daily.csv` | Cours SPY collectés ([guide des données](../../docs/donnees.md)) |
| `MARKETGPT_NEWS_FILE` | `data/news/spy-news.json` | Actualités collectées ([guide des données](../../docs/donnees.md)) |

## Erreurs fréquentes

| Message | Cause | Solution |
| --- | --- | --- |
| `Ollama injoignable à …` | Ollama ne tourne pas, ou le tunnel est fermé | `ollama serve`, ou rouvrir le tunnel |
| `Modèle 'qwen3:8b' absent …` | Modèle pas téléchargé sur ce serveur | `ollama pull qwen3:8b` |
| Délai dépassé | Machine trop lente (CPU) | `MARKETGPT_LLM_TIMEOUT=600`, `MARKETGPT_LLM_MODEL=qwen3:4b`, ou passer par Colab ou le serveur |

## Tests

`uv run pytest packages/llm` : aucun appel réseau. Les tests simulent Ollama, y compris un faux serveur HTTP local.
