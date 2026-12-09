# Préparation de la soutenance (11 décembre 2026)

Plan des diapositives, déroulé de la démo, questions probables du jury et check-list du jour J. Les chiffres viennent de [compare-runs.py](../scripts/compare-runs.py) et du [journal GPU](journal-gpu-2026-12-08.md). Les règles du protocole sont dans le [guide de soutenance](trading-lab-defence.md).

## 1. Message central

> Un Qwen3-8B affiné par LoRA sur un professeur à règles apprend à produire des décisions d'allocation exploitables et justifiées, là où le modèle de base n'en produit aucune. Le profil `high` égale le professeur sur une fenêtre de test jamais vue. Le facteur limitant n'est pas la décision mais la fiabilité du format de sortie.

## 2. Plan des diapositives (environ 12)

| # | Diapositive | Contenu | Support |
|---|---|---|---|
| 1 | Titre | MarketGPT : un LLM spécialisé pour l'allocation sur SPY | — |
| 2 | Problème | Transformer prix et actualités en décision BUY / SELL / HOLD justifiée, sans regarder le futur | Schéma |
| 3 | Données | Archive horodatée (*point-in-time*) des prix et des actualités, avec SHA-256 ; 1 916 articles filtrés et notés en sentiment | Capture `market-intelligence.png` |
| 4 | Professeur | Politique déterministe : signaux → cible d'exposition, preuves et risques ; elle fournit les étiquettes | Exemple de JSON |
| 5 | Entraînement | LoRA sur Qwen3-8B, deux profils `low` (NF4, rang 8, 1024 tokens) et `high` (fp16, rang 16, 2048 tokens) sur une Tesla M40 | Capture onglet Entraînement, courbes superposées |
| 6 | Protocole | Découpage chronologique train / validation / test ; réglages uniquement sur la validation ; frais 5 pb, glissement 2 pb, exécution à l'ouverture suivante, dividendes | Frise |
| 7 | Contrôle | Le modèle de base répond 0 % de sorties valides : l'affinage est nécessaire | Tableau « Model outputs » |
| 8 | Résultat principal | Tableau low / high / professeur / passif sur 60 séances (2025-06-09 → 2025-09-03) | Capture `overview` |
| 9 | Analyse | Fallback 30 % → 15 %, boucles 14 → 2, 31 jours sur 60 à moins de 0,1 de la cible du professeur ; la perte de validation ne prédit pas la qualité de trading | Tableau section 6 du journal |
| 10 | Robustesse | Run `high` sur un bloc de test plat (2025-11-28 → 2026-02-25) : 97 % de sorties valides, mais le professeur et le modèle perdent légèrement (voir section 5) | Capture `lab-import-fc44134c-overview.png` |
| 11 | Limites | Une graine, 60 séances, marché haussier, quatre paramètres changés à la fois, données Yahoo reconstruites | — |
| 12 | Suite (v3.1) | BUY/SELL sous 2 % traité comme HOLD, pénalité de répétition, réglage sur validation puis un seul run de test | — |

Les captures sont dans `data/training/screenshots/` (régénérer avec `scripts\capture-lab.ps1`).

## 3. Déroulé de la démo (5 minutes)

1. **Market Intelligence** (`#intelligence`) : prix, volatilité glissante, actualités datées et sentiment.
2. **Trading Lab** (`#lab`), run `high` :
   - Vue d'ensemble : courbes de portefeuille et barres de métriques ;
   - Entraînement : « Ajouter une expérience » pour superposer `low` (pointillés) ;
   - Qualité des réponses : couverture, fallback, matrices de confusion ;
   - Replay : un jour où le modèle suit le professeur, puis un jour de fallback (par exemple 2025-07-23, BUY 0,8 alors que l'exposition est déjà à 0,801).
3. Conclure sur le tableau de `compare-runs.py`.

Pas de démo en direct sur le serveur : l'inférence Qwen et le lancement d'expériences n'existent que sur le GPU. Le portable montre uniquement les résultats importés. En cas de panne de l'application ou du réseau, utiliser les captures.

## 4. Questions probables du jury

**Pourquoi le modèle ne bat-il pas l'achat-conservation SPY (+8,36 %) ?**
La fenêtre est fortement haussière (+8,2 % en 60 séances) : toute stratégie qui garde du cash est pénalisée mécaniquement. Le spécialisé a un Sharpe de 2,20 avec 64 % d'exposition moyenne, et un repli maximal plus faible (−1,68 % contre −2,41 %). L'objectif mesuré est l'imitation fiable d'une politique, pas la surperformance du marché.

**Le modèle ne fait-il que copier le professeur ?**
Oui, c'est l'objectif de l'entraînement (distillation). On le mesure explicitement : écart moyen de cible 0,14, et 31 jours sur 60 à moins de 0,1. L'intérêt d'un LLM est de produire une justification en langage naturel et de pouvoir, à terme, intégrer des informations textuelles que les règles ne voient pas. Un accord avec le professeur ne démontre pas une compétence d'investissement.

**Pourquoi `high` a-t-il une perte de validation plus élevée (0,293 contre 0,231) alors qu'il trade mieux ?**
La perte mesure la vraisemblance token par token du texte du professeur, y compris la rédaction des justifications. La qualité de trading dépend de quelques tokens décisifs (action, cible) et de la capacité à terminer un JSON valide. `high` boucle beaucoup moins : il produit plus de décisions exploitables. C'est pourquoi on évalue sur le portefeuille.

**Qu'est-ce qu'un fallback ?**
Une réponse inexploitable : JSON invalide ou tronqué, schéma non respecté, preuve inconnue, ou un BUY/SELL qui ne déplace pas l'exposition dans le bon sens. La position est conservée (HOLD forcé) et le jour est signalé. Le taux est publié par modèle.

**Pourquoi le modèle de base est-il à 0 % ?**
Il ne respecte pas le schéma demandé : il écrit par exemple `target_fraction` au lieu de `target`. C'est un contrôle : il montre ce que l'affinage apporte. Une piste v3.1 est d'ajouter un exemple de schéma dans le prompt pour une comparaison plus équitable.

**Comment évitez-vous de regarder le futur (*lookahead*) ?**
L'archive est horodatée : chaque article et chaque prix porte la date à laquelle il était connu (date de première observation, avec reçus SHA-256). La décision est prise avant la clôture + 15 min et exécutée à l'ouverture suivante. Le découpage est chronologique, et aucun réglage n'a été fait sur la période de test. Limite reconnue : Qwen3 a pu voir ces périodes pendant son pré-entraînement.

**Que mesure la volatilité ?**
L'écart-type des rendements quotidiens du portefeuille, annualisé par √252. Elle suit surtout l'exposition au marché : 9,77 % pour le passif (100 % investi), 6,65 % pour le spécialisé, 5,71 % pour le professeur. Le Sharpe vaut le rendement annualisé divisé par cette volatilité, avec un taux sans risque nul.

**60 séances, est-ce suffisant ?**
Non pour une conclusion statistique : c'est une étude descriptive. On l'a complétée par un deuxième bloc de test de régime différent (section 5) : la fiabilité du modèle s'y confirme (97 % de sorties valides), mais ni le professeur ni le modèle ne battent le passif. Les 371 séances de test disponibles permettraient un run plus long avec plus de temps GPU.

**Le modèle perd de l'argent sur le bloc plat, pourquoi ?**
Le professeur perd aussi (−0,40 %) : ses règles de tendance ne fonctionnent pas dans un marché sans direction. Le modèle reproduit cette politique avec plus de transactions (56 contre 25), donc plus de coûts. Ce qu'on a démontré, c'est la transmission fiable d'une politique ; améliorer la politique elle-même est un travail séparé.

**Pourquoi deux profils, et lequel retenir ?**
Pour mesurer l'effet de la capacité sous contrainte matérielle : `low` tient en 10 Gio grâce à la quantification NF4, `high` demande 17 Gio. `high` est meilleur sur toutes les métriques du modèle et plus rapide en inférence (16 s contre 27 s). Mais il change quatre paramètres à la fois, on ne peut donc pas attribuer le gain à un seul.

**Quel est le coût en calcul ?**
Environ 1 h d'entraînement par profil sur une Tesla M40 24 Go (fp16, sans bf16), et environ 1 h de lab pour 60 séances (jusqu'à quatre appels Qwen par jour).

## 5. Run de robustesse (bloc plat)

Le protocole prévoit une analyse secondaire par régime : on découpe le test en blocs consécutifs de 60 séances et on prend le premier bloc qualifié. Les blocs de test disponibles :

| Bloc | Variation SPY | Volatilité | Repli max. | Statut |
|---|---|---|---|---|
| 2025-06-09 → 2025-09-03 | +8,2 % | 9,9 % | −2,4 % | Run principal (low et high) |
| 2025-09-04 → 2025-11-26 | +5,3 % | 12,4 % | −5,1 % | Non utilisé |
| 2025-11-28 → 2026-02-25 | +0,9 % | 10,6 % | −2,6 % | **Run `high` sideways (`ca586209`)** |
| 2026-02-26 → 2026-05-21 | +8,2 % | 14,8 % | −8,3 % | Non utilisé |
| 2026-05-22 → 2026-08-18 | +3,1 % | 13,8 % | −4,5 % | Non utilisé |
| 2026-08-19 → 2026-11-11 | −1,6 % | 14,9 % | −5,9 % | Non utilisé |

Commande lancée le 9 décembre dans la session tmux `sideways` :

```bash
bash scripts/run-profile.sh high --scenario sideways --sessions 60 --allow-reconstructed
```

Résultats (`ca586209`, importé localement sous `import-fc44134c…`) :

| Stratégie | Rendement | Repli max. | Sharpe | Trades | Exposition moy. |
|---|---|---|---|---|---|
| Qwen spécialisé (`high`) | −0,94 % | −2,42 % | −0,57 | 56 | 59 % |
| Professeur à règles | −0,40 % | −2,24 % | −0,31 | 25 | 53 % |
| SPY passif | +1,77 % | −2,58 % | 0,74 | 1 | 100 % |
| Qwen original | 0 % | 0 % | — | 0 | 0 % |

| Sorties du modèle | Bloc haussier (`85ee2eda`) | Bloc plat (`ca586209`) |
|---|---|---|
| Sorties valides | 88 % | **97 %** |
| Fallback | 15 % (9 jours) | **7 % (4 jours, tous des JSON tronqués)** |
| Erreurs BUY/SELL sans changement de position | 4 | **0** |
| Écart moyen de cible avec le professeur* | 0,13 | 0,17 |
| Jours à moins de 0,1 du professeur* | 32 sur 56 | 24 sur 56 |
| Direction juste / couverture | 40 % / 95 % | 35 % / 100 % |

\* Calculé sur les jours au JSON lisible ; chaque portefeuille ayant sa propre exposition, l'écart est approximatif.

**Lecture :**

- **La fiabilité tient hors de la fenêtre principale**, et s'améliore même : 97 % de sorties valides, aucune erreur BUY ≈ HOLD sur ce bloc.
- **Le professeur lui-même perd** dans un marché plat et un peu agité : ses signaux de tendance ont peu de pouvoir prédictif ici. Le modèle, qui l'imite, perd un peu plus (−0,94 % contre −0,40 %) parce qu'il trade deux fois plus (56 trades contre 25, 73 $ de coûts contre 51 $).
- **Le passif gagne encore** (+1,77 %) : sur ces deux blocs, le *timing* fondé sur ces règles n'apporte pas de valeur. C'est une limite de la politique enseignée, pas de l'apprentissage.
- **Message pour le jury :** l'affinage transfère fidèlement et de façon fiable une politique, y compris sur des données jamais vues ; la valeur économique dépend de la qualité de cette politique.

## 6. Check-list

**Mercredi 9**
- [x] Journal GPU commité et poussé.
- [x] Run sideways terminé, synchronisé, captures refaites, section 5 complétée.
- [x] Sauvegarde de `data/training/sync/bundles/` et `data/training/screenshots/` (OneDrive, `marketgpt-backup`).
- [ ] Gel : plus de `update-server.sh`, de réentraînement ni de modification de `high.json`.

**Jeudi 10**
- [ ] Diapositives selon la section 2.
- [ ] Répétition chronométrée complète, avec la démo.
- [ ] Relecture des réponses de la section 4 à voix haute.

**Vendredi 11, 30 minutes avant**
- [ ] Lancer l'API (port 8000) et Vite (port 5173), ouvrir `#intelligence` et `#lab`.
- [ ] Vérifier que les runs importés s'affichent, dont la superposition low/high.
- [ ] Captures ouvertes en secours.
