# Contribuer

## Workflow Git

- `main` est protégée : on n'y pousse jamais directement.
- Une branche par sujet : `<package>/<description>`, ex. `market-data/yfinance`, `news/dedup`, `web/chat-ui`.
- PR petite et fréquente → au moins **1 relecture** avant merge. La CI (tests + lint) doit être verte.
- Une PR qui touche `packages/contracts` doit être relue par les personnes des packages impactés.

## Avant de pousser

```powershell
uv run ruff check . --fix
uv run ruff format .
uv run pytest
npm run format -w apps/web   # si le front a changé, puis npm run lint/test -w apps/web
```

## Ajouter une dépendance

```powershell
uv add --package marketgpt-market-data yfinance   # dans le package concerné, pas à la racine
npm install <lib> -w apps/web                      # côté front (depuis la racine)
```

Committer `uv.lock` et `package-lock.json` (à la racine).

## Tests

Chaque package a son dossier `tests/`. Les tests tournent hors ligne : pas d'appel réseau, de
clé d'API ni d'Ollama en CI. Le code applicatif ne contient aucune donnée factice ; les tests
utilisent des doublures (fichiers de cours et d'actualités du `conftest.py` racine, faux clients
LLM définis dans les tests).
