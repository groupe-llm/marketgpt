# MarketGPT

Assistant d'aide à la décision : on pose une question (« SPY au 2025-03-14, j'achète ou je vends ? »),
le système récupère l'état de l'indice et les actualités **disponibles à cette date**, puis un LLM
répond `buy` / `sell` / `hold` avec une justification et un niveau de confiance.

> ⚠ Projet étudiant expérimental. Ce n'est pas un conseil financier.

## Architecture

```
Vue (apps/web) ──HTTP──▶ FastAPI (apps/api) ──▶ marketgpt_llm.answer(question)
                                                   │
                          parse_query ─────────────┤  (Query)
                          get_market_data ─────────┤  (MarketData)   ◀ packages/market_data
                          get_news ────────────────┤  (NewsDigest)   ◀ packages/news
                          build_messages + LLM ────┤                 ◀ packages/decision
                          parse_decision ──────────┘  (Decision)
                                                   ▲
                  packages/evaluation ── backtest ─┘  (appelle decide() sur des dates passées)
```

Tous les objets échangés sont définis **une seule fois** dans `packages/contracts`.

## Qui fait quoi

| # | Dossier | Responsable | Point d'entrée à livrer |
|---|---------|-------------|-------------------------|
| 1 | `packages/market_data` | Thomas | `get_market_data(ticker, as_of) -> MarketData` |
| 2 | `packages/news` | Macéo | `get_news(ticker, as_of) -> NewsDigest` |
| 3 | `packages/llm` | Xayma | `answer(question) -> Decision`, choix du modèle, `get_client()` |
| 4 | `packages/decision` | Sunraku | `build_messages(...)`, `parse_decision(...)` |
| 5 | `packages/evaluation` | Saad | `run_backtest(...)`, métriques, rapport |
| 6 | `apps/web` (Vue), `apps/api`, repo, démo | Adam | appli qui tourne |
| – | `packages/contracts` | **tout le monde** | modèles partagés — toute modif = PR relue |

Tout fonctionne déjà de bout en bout avec des **données factices** : chacun remplace son mock
par la vraie implémentation (les `TODO @Prénom` indiquent où) sans bloquer les autres.

## Installation

Prérequis : Python ≥ 3.11, [uv](https://docs.astral.sh/uv/) (`pip install uv`), Node ≥ 20.

```powershell
uv sync --all-packages        # crée .venv et installe tous les packages Python en mode éditable
npm install                   # à la racine : installe le front Vue (workspace npm)
```

Copier `.env.example` en `.env` si besoin (clés d'API, `MARKETGPT_MOCK=0` pour les vraies données).

## Commandes utiles

```powershell
uv run pytest                                          # tous les tests
uv run ruff check . --fix                              # lint + tri des imports
uv run python -m marketgpt_llm "SPY au 2025-03-14 ?"   # pipeline en ligne de commande
uv run python -m marketgpt_eval                        # backtest
npm run dev:app -w apps/web                            # API + front ensemble → http://localhost:5173
npm run dev -w apps/web                                # front seul
npm run dev:api -w apps/web                            # API seule → http://localhost:8000/docs
```

## Règles d'équipe

1. **Fuite du futur** : pour une date `as_of`, aucune donnée postérieure. Les modèles `MarketData`
   et `NewsDigest` refusent de se construire sinon. Seule l'évaluation a le droit d'utiliser
   `get_forward_return`.
2. **Mémoire du LLM** : évaluer de préférence sur des dates postérieures à la date de coupure du modèle.
3. **Contrats** : on ne change pas un modèle de `contracts` (ni le type miroir `apps/web/src/api.ts`)
   sans prévenir le groupe.
4. Jamais de clé d'API dans le code ou dans git → `.env`.

## Décisions encore ouvertes

- [ ] Horizon : 1 jour ou 1 semaine ? (par défaut 5 jours de bourse : `DEFAULT_HORIZON_DAYS`)
- [ ] API de données de marché (tâche 1)
- [ ] Source(s) d'actualités, RAG ou résumé (tâche 2)
- [ ] Modèle LLM et sa date de coupure (tâche 3)
- [ ] Période et métriques du backtest (tâche 5)

## Market Intelligence et Trading Lab

Le laboratoire conserve chaque décision, son contexte horodaté, son exécution à l'ouverture suivante et la valeur du portefeuille SPY. Le mode pédagogique est disponible sans clé. Le guide décrit la démonstration, l'archive réelle, les hypothèses scientifiques et le scheduler prospectif.

[Guide de soutenance et d'exploitation](docs/trading-lab.md)

## Spécialisation de Qwen3-8B

Le cycle supervisé, les profils GPU, le protocole temporel et le parcours de soutenance figurent dans le [guide du fine-tuning](docs/financial-sft.md). Le chat Ollama et les anciennes expériences fonctionnent indépendamment de la pile GPU.
