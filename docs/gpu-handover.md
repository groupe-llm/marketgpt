# Lancer l’expérience sur le GPU académique

Pour la soutenance du 11 décembre, suivre le [protocole comparatif à quatre stratégies et la démonstration hors ligne](trading-lab-defence.md).


## 1. Installer et vérifier le matériel

Sur un serveur Linux à disque persistant, utiliser le commit de la PR ou son intégration dans main. Installer Git, uv et Node 22. L’exemple choisit les roues PyTorch CUDA 12.8. Vérifier la compatibilité avec le pilote du laboratoire, puis exécuter depuis la racine.

```bash
git clone --branch feat/final-gpu-readiness https://github.com/groupe-llm/marketgpt.git
cd marketgpt
uv sync --all-packages --locked
uv pip install --python .venv/bin/python torch==2.8.0 --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv/bin/python -r configs/training/requirements.txt
npm ci
bash scripts/gpu.sh preflight
```

Le rapport doit identifier le GPU, la VRAM libre, CUDA, PEFT et bitsandbytes. Prévoir le cache des poids et de la place pour les checkpoints. Choisir le profil avant le smoke. Les profils low et standard utilisent NF4, le profil high utilise LoRA sans quantification. Le premier vrai pas sur le matériel détermine si le profil tient en mémoire.

## 2. Décompresser et contrôler le pilote

Transférer le ZIP privé livré avec la PR sur le serveur. Dans un clone neuf, exécuter les commandes suivantes. Le ZIP contient les JSON prêts pour le Trainer, la série CSV, l’archive de replay, leurs empreintes, la revue de 20 exemples et le rapport de qualité. Les poids sont téléchargés à la demande depuis la révision Hugging Face épinglée. En environnement hors ligne, précharger cette révision et son tokenizer dans le cache Hugging Face avant le lancement.

```bash
(cd ~ && echo "65f680b371d10c54b379aae3816c49e4503f454b8f43acd3c73a7d09b1000e2b  MarketGPT-SPY-pilot.zip" | sha256sum -c -)
unzip ~/MarketGPT-SPY-pilot.zip
sha256sum -c data/SHA256SUMS
export MARKETGPT_TRAIN_CONFIG="$PWD/configs/training/standard.json"
bash scripts/gpu.sh validate
```

> **Protocole v3.** Le ZIP pilote livré précédemment a été construit avec la politique `trend-risk-imitation-v2`, sans dividendes. Avant tout entraînement, reconstruire l’archive puis le pilote (commandes du [guide des données](donnees.md) puis `training.data` et `training.validate`, voir [Fine-tuning](financial-sft.md#passage-au-protocole-v3)), et recalculer les empreintes. Les chiffres du tableau ci-dessous décrivent l’ancien pilote.

La validation reconstruit les exemples depuis l’archive et mesure la longueur après application du chat template. Le rapport est dans `data/training/pilot/quality.json`. L’équipe doit examiner `review-sample.json` avant de figer le protocole. Les labels sont les cibles d’une règle d’imitation. Elle s’appuie sur la tendance récente, le risque et les contradictions, à partir d’expositions initiales variées, et répond HOLD dans la bande de rééquilibrage minimal.

| Split | Première et dernière décision | Exemples | BUY / SELL / HOLD | Tokens par exemple |
|---|---|---:|---|---|
| Entraînement | 10 jan. 2023 – 27 déc. 2024 | 248 | 131 / 104 / 13 | 303–344 |
| Validation | 10 jan. – 29 avr. 2025 | 75 | 34 / 37 / 4 | 304–344 |
| Test réservé | 9 juin 2025 – 27 nov. 2026 | 371 | 181 / 159 / 31 | 294–346 |

Les 1 232 séances XNYS du 3 janvier 2022 au 30 novembre 2026 proviennent de Yahoo. Les fenêtres d’entrée et la prochaine séance restent dans leur partition. Les observations proches restent fréquentes et HOLD est minoritaire. Les barres ont été téléchargées en décembre 2026. La disponibilité à clôture + 10 minutes est une hypothèse historique, avec risque de révision. Les dividendes en espèces sont relevés à leur date de détachement et le collecteur rejette un split signalé. Aucun article ni signal MLP/Transformer ne possède ici les justificatifs nécessaires. Pour une évaluation historique stricte, fournir un historique des versions réellement diffusées à chaque cutoff.

## 3. Entraîner et évaluer

```bash
bash scripts/gpu.sh smoke
bash scripts/gpu.sh baseline
bash scripts/gpu.sh train
bash scripts/gpu.sh export
```

Le smoke fait deux pas et écrit son propre résumé avec durée, mémoire et débit calculable. La baseline évalue le modèle original sur la validation. Le run complet écrit les checkpoints, `summary.json`, `loss.png` et le dossier PEFT `adapter/`. Après interruption, utiliser `bash scripts/gpu.sh resume` avec le même commit, profil et manifeste. Un lancement déjà achevé conserve ses résultats. En cas de mémoire insuffisante, sélectionner `configs/training/low.json` avant un nouveau smoke. La commande export contrôle l’empreinte des poids et écrit `data/training/registry.json`.

Après revue humaine et gel des paramètres, lancer **une seule évaluation finale**. Cette commande explicite autorise la comparaison exploratoire sur les cours reconstruits du pilote.

```bash
bash scripts/gpu.sh evaluate --allow-reconstructed
bash scripts/gpu.sh app
```

Dans Trading Lab, choisir **Comparaison Qwen**. Vérifier les deux variantes, les mêmes observations à entrées fixes et les portefeuilles indépendants. Les sorties brutes, les erreurs, les scores et le replay restent dans `data/training/final/`. La revue à l’aveugle porte sur la fidélité aux entrées, les contradictions et le risque. Le taux de couverture accompagne l’exactitude directionnelle. Pour présenter hors GPU, copier ces résultats et le résumé d’entraînement en conservant leurs chemins. L’inférence interactive requiert toujours le modèle et son adaptateur.

## 4. Activer le papier prospectif sur un hôte permanent

Utiliser une copie distincte du pilote prix seuls. Créer le fichier une fois avant le premier démarrage. Sur Linux, partager entre le collecteur et l’API les mêmes variables et la même base. Utiliser un verrou (`flock`) unique pour tous les travaux de collecte.

```bash
export MARKETGPT_ARCHIVE="$PWD/data/archive/forward.json"
export MARKETGPT_LAB_DB="$PWD/data/archive/forward.sqlite3"
cp -n data/archive/spy-point-in-time.json "$MARKETGPT_ARCHIVE"
flock -n data/archive/forward.lock .venv/bin/python -m marketgpt_eval.forward
bash scripts/gpu.sh app
```

Créer dans **Configurer une expérience** deux tests prospectifs sur les mêmes séances et frais, un par variante, avant la première échéance. Le GPU et les fichiers d’entraînement doivent rester accessibles. Sur l’hôte, programmer la commande `flock` chaque minute de séance et pendant les 15 minutes après la clôture, avec le répertoire de travail et les variables ci-dessus. Planifier aussi des appels avant l’ouverture et après la clôture pour la reprise. Rediriger stdout et stderr vers le journal de l’hôte et superviser le code de sortie. Une invocation sans portefeuille peut servir à vérifier la collecte. Le job marque la première observation de chaque prix, conserve les barres acquises et refuse les changements d’ouverture. Un délai fournisseur dépassant la clôture + 15 min peut coûter une séance. Les décisions manquées restent visibles.

Pour les news, programmer une invocation supplémentaire avec le même verrou, `--news` et la clé `GUARDIAN_API_KEY`, suffisamment avant le cutoff. Ajouter `--sentiment` si FinBERT est installé. La date de collecte du texte scoré détermine son éligibilité. Sur un échec fournisseur, inspecter le journal puis relancer. Sur un échec d’inférence, inspecter le run avant de le reprendre dans l’interface. Aucun service permanent n’a été activé lors de la livraison.
