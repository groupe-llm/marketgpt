# Visualisation MarketGPT

Le composant partagé `ResearchChart.vue` utilise ECharts (rendu Canvas) et les contrats de `apps/web/src/visualization/data.ts`. Les graphiques ne déclenchent pas d'inférence. Les données manquantes sont représentées par des lacunes, non des zéros.

## Parcours

- Market Assistant : chargement volontaire d'une observation séparée, avec source et cutoff.
- Market Intelligence : clôtures observées, prévisions ponctuelles distinctes, moyennes mobiles, RSI et volatilité glissante, sentiment des articles disponibles. Les chandeliers et le volume ne sont affichés que si les valeurs existent réellement.
- Trading Lab / Vue d'ensemble : capital, rendement, drawdown et exposition synchronisés ; marqueurs de transactions, coûts, PnL, écart avec SPY passif, volatilité glissante, cibles d'exposition et rendements mensuels sur les séances disponibles.
- Qualité des réponses : contrôles comparés et dénominateurs, matrices directionnelles (y compris les directions manquantes), latence et débit hors cache, logs d'entraînement disponibles dans le manifeste.
- Replay : données historiques avant révélation ; seuls les points d'ouverture, de clôture et d'exécution enregistrés sont ajoutés après révélation. Pas de chandeliers reconstruits à partir de deux prix.
- Expériences : télémétrie persistée, comparaison des rendements avec contrôle existant de compatibilité des expériences.
- Anciennes vues : utilisent également le composant partagé.

## Contrôles

Zoom, plages de séances, échelle logarithmique pour valeurs strictement positives lorsque pertinente, légende, sélection de séance au clavier, agrandissement du graphique, PNG et CSV, tableau accessible. La vue d'ensemble propose un mode présentation. Les séries restent identifiables par leurs libellés, et les couleurs de stratégie restent stables. Les périodes affichées ne changent pas la base de calcul des rendements.

Les exports CSV contiennent les observations complètes, indépendamment du zoom. Les rendements mensuels aux bornes d'une étude peuvent être partiels. Les indicateurs dérivés utilisent uniquement l'historique fourni ; la volatilité glissante utilise l'écart-type échantillonnal sur 20 rendements et une annualisation de 252 séances.

## Vérification

Depuis la racine :

```bash
npm ci
npm run format -w apps/web
npm run lint -w apps/web
npm run test -w apps/web
npm run build -w apps/web
uv run pytest
```

Le test navigateur existant `scripts/tests/trading_lab_browser.py` doit être exécuté avec un environnement Playwright/Chromium. En complément, vérifier : cohérence des quatre séries, synchronisation du zoom, sélection au clavier, masquage des résultats avant révélation, affichage des valeurs manquantes, PNG et CSV, ouverture hors ligne d'un bundle, redimensionnement à 390 px, projection sur écran externe, absence d'appel LLM lors de la navigation.

La mesure des temps de rendu et de la mémoire nécessite un navigateur réel. Ne pas annoncer de performance sans exécuter ces mesures. Le parcours GPU et les erreurs d'inférence restent distincts de cette intervention frontend.

## Limites des sources actuelles

L'API Price et l'archive Bar ne garantissent pas OHLC complet ou volume. Les adaptateurs de graphique acceptent ces champs lorsqu'ils sont disponibles mais n'inventent pas les valeurs manquantes. La collecte historique et son schéma scientifique n'ont pas été changés, pour préserver les empreintes des archives et les expériences existantes. Les résultats d'entraînement et d'évaluation doivent provenir des artefacts enregistrés. Une fixture ne constitue pas un résultat scientifique.
