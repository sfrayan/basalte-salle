# Comment marche la Salle

## Les trois sens
| Sens | Outil | Où ça tourne |
|---|---|---|
| Entendre | Whisper « small », en français | Processeur du PC de l'IA (la carte graphique reste au modèle) |
| Réfléchir | Le modèle local, par le relais du contrôleur, en priorité 0 | Carte graphique |
| Parler | Voix neuronales Microsoft Edge, une par agent (`voix.json`) | Chez Microsoft (gratuit, rien à calculer sur le PC) |

## Les esprits
Chaque agent est un « esprit » distinct dans `salle.py`, et pas un seul modèle qui joue neuf rôles :
- il connaît son âme, son carnet, et son travail récent, lu dans la base de **son** profil Hermes ;
- il tire une humeur du jour (taquine, sceptique, à plat…) qui colore sa façon de parler ;
- il a des **pensées privées** (lignes `PENSE`) qu'il ne dit jamais, mais qui vont dans son carnet ;
- il calcule son **envie de parler** : être nommé, un sujet de son métier (`esprits.json`), la frustration de ne pas avoir parlé, son tempérament.

## Un tour de parole
```mermaid
flowchart LR
  A[Phrase entendue] --> B{Quelqu'un est nommé ?}
  B -- oui --> C[Il répond]
  B -- non --> D[Chaque esprit calcule son envie]
  D --> E[Le plus motivé parle, 2 phrases]
  E --> F{Discussion libre ?}
  F -- oui --> G[Un autre réagit, peut couper, « hm » d'écoute]
  F -- non --> H[On attend le fondateur]
  G --> F
```

## Des actes, pas que des mots
- Une ligne `FAIT` dans la réponse d'un agent devient une vraie carte de travail (`hermes kanban create`), au plus une par agent et cinq par réunion, sans doublon.
- Une ligne `POUR_TOI` s'affiche dans le chat avec 📌 et va dans la section « À faire par le fondateur » du compte rendu.
- À la fin : transcription dans `Employe\reunions\`, compte rendu de Calliope dans #réunion, puis Nestor crée une carte par action décidée.

## Les apartés
Les agents peuvent se réunir sans le fondateur. Un agent dépose une demande avec `aparte.py` (dans le kit de la Ruche). La Salle la prend dès que la machine est libre : pas de réunion en cours, heures de travail, et une pause entre deux apartés. Les agents discutent quelques minutes, lancent les cartes décidées, et un résumé est posté dans #réunion.
