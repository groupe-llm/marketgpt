# Journal d'exploitation GPU et analyse des runs low et high (8–9 décembre 2026)

Ce document résume ce qui a été appris en entraînant les profils `low` et `high` sur le serveur GPU, en exécutant le Trading Lab et en analysant les deux résultats. Les commandes de référence restent dans le [guide de soutenance](trading-lab-defence.md) et le [guide GPU](gpu-handover.md).

## 1. Le serveur GPU

| GPU | Modèle | Mémoire | Usage |
|---|---|---|---|
| 0, 1 | Tesla M60 | 8 Go | Trop petits pour Qwen3-8B ; souvent occupés par d'autres utilisateurs |
| 2 | Tesla M40 | 24 Go | **Seul GPU utilisable** pour l'entraînement et le lab |

- Architecture Maxwell : pas de bf16, l'entraînement passe en fp16 (`precision: auto`).
- `low` (NF4, rang 8, 1024 tokens) : environ 1 h d'entraînement, 10,1 Gio de pic, puis environ 2 h 40 pour 60 séances de lab.
- `high` (`nf4: false`, rang 16, 2048 tokens, batch 2×8) : environ 16,4 Go de poids seuls, 17,0 Gio de pic. Le premier essai a manqué de mémoire à 14:49 parce qu'il a démarré pendant que le lab `low` chargeait son modèle. Relancé avec `run-profile.sh`, il a attendu que le GPU 2 se libère (vers 18:30), puis a pris 53 min d'entraînement et environ 1 h de lab. Ne pas modifier `high.json`.
- Le serveur est partagé : ne jamais tuer les processus des autres utilisateurs. `scripts\server-status.ps1` affiche à qui appartient chaque processus GPU.
- L'horloge du serveur a environ 40 minutes de retard sur les portables.

### Règles d'exploitation

- Toujours fixer la configuration avant `gpu.sh` : sans `MARKETGPT_TRAIN_CONFIG`, le script prend `standard.json`. `scripts/run-profile.sh <profil>` le fait automatiquement.
- Ne jamais lancer deux jobs GPU en même temps sur le GPU 2. `run-profile.sh` attend que la file du lab soit vide **et** que la mémoire soit libre deux fois de suite.
- Lancer les jobs longs dans `tmux`. Ils survivent à la fermeture du SSH et à l'extinction du portable.
- **Ne jamais lancer `uv sync` sur le serveur** : il remplacerait la build CUDA de torch. Utiliser `scripts/update-server.sh`.
- Le score FinBERT des news tourne sur le CPU du serveur (`device=-1`). Sans limite, torch utilisait environ 17 cœurs en concurrence et le build a dépassé 77 min. Avec `OMP_NUM_THREADS=8`, il prend quelques minutes. `sync-server.ps1` applique cette limite.
- Ne jamais exécuter `marketgpt_news.collect merge` sur le serveur : cela modifierait l'archive dont dépendent le pilote et les expériences. La fusion se fait sur le portable.

## 2. Portable et serveur : qui fait quoi

| Action | Portable | Serveur |
|---|---|---|
| Entraîner, lancer une expérience (`Lancer l'expérience`, `Vérifier les prérequis`) | ✗ | ✓ |
| Interroger Qwen en direct (« Interroger les variantes Qwen ») | ✗ | ✓ (via un tunnel SSH, hors entraînement) |
| Scorer les news avec FinBERT | ✗ (huggingface.co bloqué : 403) | ✓ |
| Consulter les résultats importés, Market Intelligence, rejouer les décisions | ✓ | — |

Sur le portable, le formulaire « Expériences » affiche l'erreur `pilot\manifest.json` introuvable, et le panneau Qwen affiche `MARKETGPT_ARCHIVE absent`. C'est attendu : il manque aussi les poids Qwen, l'adaptateur et un GPU. Pour la soutenance, montrer le replay importé, qui est reproductible et ne dépend d'aucun GPU.

Réseau d'entreprise : l'inspection TLS impose `pip-system-certs`, et le `.venv` n'a ni pip ni uv. `scripts\setup-laptop.ps1` installe tout avec le pip du Python système.

## 3. Historique v2 → v3

1. Le run `low` en protocole v2 a planté le 2025-06-09 : le modèle de base avait écrit `target_fraction` au lieu de `target`. La v2 arrête alors l'expérience, et le décodage étant déterministe, une reprise échouerait au même endroit.
2. Le serveur est passé au protocole v3 (commit `90363d8`). En v3, une réponse invalide est remplacée par HOLD et comptée dans `fallback_rate`. Les dividendes en espèces sont ajoutés et la politique professeur devient `trend-risk-imitation-v3`.
3. Archive reconstruite jusqu'au 2026-11-30 : 1 232 séances et 19 jours de dividendes. SHA-256 : `77ae3f45d76af62dfb8536afedfe9c3a6cf78f624758f5724f90503930916422`.
4. Les artefacts v2 sont conservés : `adapter-low-v2` (avec ses courbes dans `summary.json`), `pilot-v2` et `spy-point-in-time-v2.json`. Les adaptateurs v2 sont incompatibles avec v3.

## 4. Résultats du run `low` v3 (`e76c4438`)

Fenêtre de test : du 2025-06-09 au 2025-09-03, 60 séances.

**Entraînement :** perte d'entraînement finale 0,188, perte de validation 0,231 (moyenne du Trainer : 0,829), pas de surapprentissage. 248 exemples d'entraînement, 75 de validation, environ 7,7 M de paramètres entraînables (0,09 %).

| Stratégie | Rendement | vs SPY | Drawdown max | Sharpe | Trades | Exposition moyenne |
|---|---|---|---|---|---|---|
| specialized (low) | +1,92 % | −6,44 % | −1,57 % | 1,84 | 42 | 50 % |
| original (Qwen de base) | 0,00 % | −8,36 % | 0,00 % | – | 0 | 0 % |
| teacher | +3,40 % | −4,96 % | −1,24 % | 2,49 | 20 | 62 % |
| passive (achat-conservation) | +8,36 % | 0 | −2,41 % | 3,50 | 1 | 100 % |

## 5. Analyse des échecs

| # | Constat | Mesure |
|---|---|---|
| 1 | **Boucles de répétition.** Le modèle répète la même phrase dans `risks` jusqu'à la limite de 384 tokens ; le JSON est tronqué. | 14 des 18 fallbacks ; les 14 réponses tronquées contiennent une boucle. Une réponse complète fait environ 350 caractères. |
| 2 | **BUY sans hausse de la position** (par exemple `buy 0.5` à une exposition de 0,501), refusé par `validate_exposure`. | 4 des 18 fallbacks |
| 3 | **Le chiffre de 83 % de réponses valides ne mesure pas le portefeuille.** Il est calculé sur une question « fixe » à 50 % d'exposition. La décision réelle est demandée avec la vraie position. | 83 % de réponses valides, mais 30 % de fallback |
| 4 | **Le modèle de base n'est pas un vrai concurrent** : il écrit `target_fraction`, donc il reste en cash. Battre `original` ne prouve rien sur la qualité de trading. | 60 sur 60 invalides |
| 5 | **Le modèle imite mal le professeur.** | Écart moyen de cible 0,25 ; 15 jours sur 60 à moins de 0,1 d'écart |
| 6 | **La direction prédite n'est pas meilleure que le hasard**, comme pour le professeur. | 19 sur 42 justes (45 %) ; professeur 37 % ; marché en hausse 53 % des jours |
| 7 | **L'échantillon est petit et le marché haussier.** Sous-exposées, toutes les stratégies actives perdent face à SPY. | 60 séances |

En résumé : le gain est limité par la **fiabilité du format de sortie** plus que par la qualité des décisions.

## 6. Résultats du run `high` v3 (`85ee2eda`) et comparaison

Même fenêtre (du 2025-06-09 au 2025-09-03), même archive, même professeur : la comparaison est appariée jour par jour.

| | low | high |
|---|---|---|
| Configuration | NF4, rang 8, 1024 tokens | sans NF4, rang 16, 2048 tokens |
| Perte d'entraînement (moyenne) / validation | 0,829 / 0,231 | 0,885 / 0,293 |
| Durée d'entraînement / pic GPU | 62 min / 10,1 Gio | 53 min / 17,0 Gio |
| Rendement / Sharpe | +1,92 % / 1,84 | **+3,48 % / 2,20** |
| Trades / coûts | 42 / 65 $ | 51 / 62 $ |
| Exposition moyenne | 50 % | 64 % (professeur : 62 %) |
| Fallback (HOLD forcé) | 30 % (18 jours) | **15 % (9 jours)** |
| …dont JSON tronqué / boucle | 14 / 14 | 4 / 2 |
| …dont BUY ou SELL sans changement de position (`coherent`) | 4 | 4 |
| …dont preuve non reconnue (`grounded_ids`) | 0 | 1 |
| Écart moyen de cible avec le professeur | 0,25 | **0,14** |
| Jours à moins de 0,1 du professeur | 15 sur 60 | **31 sur 60** |
| Direction juste (hors fallback) | 19 sur 42 | 21 sur 51 |
| Latence moyenne | 27,3 s | 16,1 s |

Le professeur fait +3,40 % (Sharpe 2,49) et l'achat-conservation +8,36 % dans les deux runs. Le modèle de base reste invalide à 100 % dans les deux cas : c'est le contrôle attendu.

**Lecture :**

- `high` imite nettement mieux le professeur. Son rendement l'égale (+3,48 % contre +3,40 %), avec un Sharpe un peu inférieur et plus de trades.
- Le gain vient surtout de la **fiabilité** : les boucles de répétition passent de 14 à 2. Les 4 troncatures restantes de `high` sont plutôt des justifications trop longues, avec des calculs déroulés.
- L'erreur « BUY à la cible déjà atteinte » persiste à l'identique (4 jours dans chaque run). Elle ne dépend pas de la capacité du modèle : c'est une piste de correction du protocole, pas de l'entraînement.
- La perte de validation de `high` est **plus haute** (0,293 contre 0,231), alors qu'il trade mieux. La perte ne prédit donc pas la qualité des décisions ; il faut évaluer sur le portefeuille.
- Sans NF4, l'inférence est plus rapide (16 s contre 27 s), car il n'y a pas de déquantification à chaque passage.

**Limites à dire au jury :** un seul run par profil, une seule graine, 60 séances sur un marché haussier. `high` change quatre paramètres à la fois (quantification, rang, longueur, batch), donc on ne peut pas attribuer le gain à l'un d'eux en particulier.

## 7. Pistes v3.1 et règle méthodologique

Ces constats viennent de la **partition de test**. Corriger le protocole puis relancer sur les mêmes séances reviendrait à ajuster le système sur ses propres données d'évaluation. Toute correction se règle donc sur la **validation** (janvier à avril 2025), puis on gèle le protocole et on fait **un seul** nouveau run de test.

Pistes à évaluer sur la validation :

- **Boucles :** ajouter `repetition_penalty` à la génération et/ou limiter `risks` à 3 éléments dans le schéma. Augmenter `--output-tokens` seul ne sert à rien, puisque le modèle boucle.
- **BUY ≈ HOLD :** traiter un écart de cible inférieur à `MIN_TRADE` (2 %) comme un HOLD, ce que fait déjà l'exécution des ordres.
- **Base équitable :** mettre le schéma JSON exact (ou un exemple) dans le prompt, pour que `original` puisse répondre correctement.
- **Puissance statistique :** run de test v3.1 plus long, ou `lab batch` par régime de marché.

La comparaison `low`/`high` en v3 est faite (section 6). `high` montre que plus de capacité réduit fortement les boucles, sans corriger le problème BUY ≈ HOLD. Pour une v3.1, partir de `high`.

## 8. Automatisation ajoutée

Les scripts de `scripts\` (synchronisation, statut, enchaînement par profil, mise à jour du serveur, comparaison, captures, installation du portable) sont décrits dans le tableau du [guide de soutenance](trading-lab-defence.md). Usage courant :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\server-status.ps1          # où en est le serveur
powershell -ExecutionPolicy Bypass -File scripts\sync-server.ps1 -Wait      # importer dès que c'est fini
.venv\Scripts\python.exe scripts\compare-runs.py                            # tableau low vs high
powershell -ExecutionPolicy Bypass -File scripts\capture-lab.ps1            # captures pour la soutenance
```

```bash
bash scripts/run-profile.sh high        # sur le serveur, dans tmux
```

### Problèmes rencontrés

| Symptôme | Cause | Solution |
|---|---|---|
| `scripts/gpu.sh: No such file or directory` | Commande lancée depuis `data/training` | Se placer dans `~/marketgpt` |
| `CUDA out of memory` | Mauvais GPU, ou deux jobs sur le GPU 2 | `CUDA_VISIBLE_DEVICES=2` et un seul job ; `run-profile.sh` attend que la mémoire soit libre |
| `invalid portfolio decision` (v2) | Base non conforme, arrêt dur | Protocole v3 |
| Build des news de plus d'une heure | Contention de threads CPU | `OMP_NUM_THREADS=8` |
| Build des news en double | Ctrl+C côté portable sans tuer le processus distant | Build détaché avec verrou dans `sync-server.ps1` |
| `GetBytes` : mauvais nombre d'arguments | Une virgule dans un appel de méthode sous PowerShell 5 | Variable intermédiaire |
| Trading Lab vide sur le portable | Les résultats existent uniquement sur le serveur | `sync-server.ps1` |
| Market Intelligence en erreur | `data/news/spy-news.json` absent | Build sur le serveur, `scp`, puis `merge` en local |
| `powershell: command not found` | Commande PowerShell tapée sur le serveur | `PS C:\…>` = portable, `[…@srv-fisati …]$` = serveur |
