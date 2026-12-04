# Contribuer

## Workflow Git

- `main` est protégée : on n'y pousse jamais directement.
- Une branche par sujet : `<package>/<description>`, ex. `market-data/yfinance`, `news/dedup`, `web/chat-ui`.
- PR petite et fréquente → au moins **1 relecture** avant merge. La CI (tests + lint) doit être verte.
- Une PR qui touche `packages/contracts` doit être relue par les personnes des packages impactés.

## Avant de pousser

```powershell
uv run ruff check . --fix
uv run pytest
```

## Ajouter une dépendance

```powershell
uv add --package marketgpt-market-data yfinance   # dans le package concerné, pas à la racine
npm install <lib> -w apps/web                      # côté front (depuis la racine)
```

Committer `uv.lock` et `package-lock.json` (à la racine).

## Tests

Chaque package a son dossier `tests/`. Les tests doivent passer **avec les mocks**
(`MARKETGPT_MOCK=1`, valeur par défaut) : pas d'appel réseau ni de clé d'API en CI.
