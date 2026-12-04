# Tâche 3 : LLM

Le modèle retenu est **Qwen3-8B**, servi par [Ollama](https://ollama.com). Le code Python ne charge aucun poids : il appelle Ollama par HTTP. Sans configuration, le pipeline utilise `FakeLLM`, si bien que les tests et la CI n'ont besoin d'aucun modèle.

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

1. **Comprendre la question** (`query_parser.py`). Le modèle renvoie l'intention, le ticker, la date et l'horizon selon un schéma JSON imposé. Une date écrite en clair (`2025-06-12`, `12/06/2025`) l'emporte toujours sur sa lecture. Si sa réponse est inutilisable, les règles simples prennent le relais. Une date future est ramenée à aujourd'hui.
2. **Interpréter les données** (`pipeline.py`), seulement si l'intention est `decision`. Le prompt de la tâche 4 contient les indicateurs calculés par la tâche 1 et les actualités de la tâche 2. Le modèle ne calcule rien : il interprète et répond en JSON, que la tâche 4 convertit en `Decision`.

Trois intentions possibles :

| Intention | Exemple | Réponse |
| --- | --- | --- |
| `decision` | « SPY au 12 juin 2025, j'achète ? » | carte de décision |
| `hors_perimetre` | « Et Tesla ? » | message : seul le S&P 500 est couvert |
| `hors_sujet` | « Hello » | message de présentation avec un exemple |

Un message a deux parties. La première est une phrase écrite par le modèle, dans le même appel que l'intention, qui réagit au message (« Je ne couvre pas encore Tesla. », « Avec plaisir ! »). La seconde est un texte fixe du code qui rappelle le périmètre et donne un exemple de question. La phrase du modèle est ramenée sur une ligne et limitée à 150 caractères. Si elle manque ou dépasse, elle est remplacée par « Bonjour ! » (hors sujet) ou rien (hors périmètre).

`reply()` renvoie un `ChatReply` (contrat partagé) : soit `{"kind": "decision", "decision": {...}}`, soit `{"kind": "message", "text": "..."}`. L'API l'expose sur `POST /api/chat`, utilisé par le chat web. `answer()` et `POST /api/ask` décident toujours, pour l'évaluation et les scripts.

Avec `FakeLLM`, tout est traité comme une demande de décision : la détection d'intention demande le vrai modèle.

Réglages fixes du client (`clients.py`) : température 0, raisonnement de Qwen3 désactivé, contexte explicite (Ollama tronque sans prévenir au-delà de 4 096 tokens sinon), sortie JSON imposée.

## Lancer avec le vrai modèle

Une seule fois :

```bash
# installer Ollama : https://ollama.com/download
ollama pull qwen3:8b        # ~5 Go ; qwen3:4b si la machine est juste
```

Dans `.env` :

```
MARKETGPT_LLM=ollama
```

Puis, à la racine du repo :

```bash
ollama serve                    # si Ollama ne tourne pas déjà en service
uv run python -m marketgpt_llm "Le S&P 500 hier, j'achète ?"
npm run dev:app -w apps/web     # interface → http://localhost:5173
```

## Utiliser le serveur GPU au lieu de sa machine

Ollama tourne sur `srv-fisati`, lancé sur la M40 avec `CUDA_VISIBLE_DEVICES=2 ollama serve`. Chacun ouvre un tunnel, garde `MARKETGPT_LLM=ollama` et n'installe rien :

```bash
ssh -N -L 11434:localhost:11434 <utilisateur>@172.27.129.20
```

## Variables

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `MARKETGPT_LLM` | `fake` | `fake` ou `ollama` |
| `OLLAMA_HOST` | `http://localhost:11434` | Adresse du serveur Ollama |
| `MARKETGPT_LLM_MODEL` | `qwen3:8b` | Modèle à utiliser |
| `MARKETGPT_NUM_CTX` | `16384` | Taille du contexte, en tokens |
| `MARKETGPT_LLM_TIMEOUT` | `120` | Délai maximal d'une réponse, en secondes |

## Erreurs fréquentes

| Message | Cause | Solution |
| --- | --- | --- |
| `Ollama injoignable à …` | Ollama ne tourne pas, ou le tunnel est fermé | `ollama serve`, ou rouvrir le tunnel |
| `Modèle 'qwen3:8b' absent …` | Modèle pas téléchargé sur ce serveur | `ollama pull qwen3:8b` |
| Délai dépassé | Machine trop lente (CPU) | `MARKETGPT_LLM_MODEL=qwen3:4b`, ou passer par le serveur |

## Tests

`uv run pytest packages/llm` : aucun appel réseau. Les tests simulent Ollama, y compris un faux serveur HTTP local.
