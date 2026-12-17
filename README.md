# Basalte Salle : réunions vocales avec les agents

La Salle fait venir les agents de la Ruche dans un salon vocal Discord. Tu parles, ils t'entendent, ils se répondent entre eux avec leur propre voix. À la fin, Calliope écrit le compte rendu et Nestor crée les tâches décidées.

## Comment ça marche

```mermaid
sequenceDiagram
  participant F as Fondateur (vocal)
  participant S as Salle
  participant W as Whisper (processeur)
  participant E as 9 esprits
  participant O as Modèle local
  participant V as Voix Edge
  F->>S: parle
  S->>W: son
  W-->>S: texte
  S->>E: qui a envie de répondre ?
  E->>O: le plus motivé réfléchit
  O-->>E: 2 phrases (+ pensées privées)
  E->>V: texte à dire
  V-->>F: sa voix dans le salon
  S-->>F: compte rendu dans #réunion, cartes créées
```

- **Un esprit par agent** : son âme, son carnet, son travail récent (lu dans la base de SON profil Hermes), son humeur du jour, et des pensées privées qu'il ne dit jamais à voix haute mais note dans son carnet.
- **Qui parle ?** Chacun calcule son envie : être nommé, le sujet qui touche son métier (`esprits.json`), sa frustration, son tempérament. Les tours sont courts (2 phrases), on peut se couper, et on entend des « hm » d'écoute.
- **Des actes, pas que des mots** : une ligne FAIT devient une vraie carte de travail (5 par réunion au plus), et une ligne POUR_TOI arrive dans la section « À faire par le fondateur » du compte rendu.
- Les agents ne viennent que si tu es déjà en vocal. Commandes à voix haute : « présentez-vous », « parlez entre vous » (Nestor conclut), une question à « vous » (2 ou 3 répondent), « tout le monde part sauf… », « quittez le vocal ».

## Ce qu'il y a dedans

- `salle.py` : le programme principal (écoute, envies de parler, tours, compte rendu, cartes).
- `recepteur.py`, `outils_audio.py` : réception et traitement du son, détection de qui parle.
- `esprits.json` : les sujets qui donnent envie à chaque agent de parler.
- `voix.json` : la voix Edge de chaque agent (voix, débit, hauteur).
- `installer.ps1` : environnement Python à part, Whisper « small », discord.py voix.
- `installer-tache.ps1` : lance la Salle seule à l'ouverture de session.

## Pour l'essayer

Il faut d'abord la Ruche ([basalte-lab](https://github.com/sfrayan/basalte-lab)) : la Salle se sert des bots et des réglages de Hermes, et lit leurs tokens sur ton PC, jamais dans le dépôt. Puis lance `installer.ps1` et `installer-tache.ps1`.

## Pièges connus

- `davey` doit rester en 0.1.7 avec discord.py 2.7.1, sinon la Salle n'entend personne (« NoDecryptorForUser »).
- Ne pas utiliser `/voice join` de Hermes : les 9 bots répondraient en même temps.
- La Salle n'envoie pas `num_ctx` : sinon Ollama recharge le modèle à chaque alternance avec Hermes.
- Le texte des agents part chez Microsoft pour être lu (voix Edge gratuites). C'est un choix assumé.

## Les autres parties de Basalte

| Dépôt | Ce que c'est |
|---|---|
| [basalte](https://github.com/sfrayan/basalte) | La carte de tout le projet : schéma, historique, par où commencer |
| [basalte-lab](https://github.com/sfrayan/basalte-lab) | La Ruche : 9 agents Hermes, chacun son bot Discord |
| [basalte-salle](https://github.com/sfrayan/basalte-salle) | La Salle : réunions vocales avec les agents sur Discord |
| [basalte-cluster](https://github.com/sfrayan/basalte-cluster) | Le contrôleur d'IA : relais, page de contrôle, secours, mode jeu, fusion des 2 cartes |
| [basalte-atelier](https://github.com/sfrayan/basalte-atelier) | L'Atelier : le poste de travail pour suivre et piloter les agents |
| [basalte-outils](https://github.com/sfrayan/basalte-outils) | Les outils autour : accès à distance, installation, sauvegarde, déploiement |
| [jobhunter](https://github.com/sfrayan/jobhunter) | Job Hunter : l'appli de recherche d'emploi, projet à part |

## Licence

MIT
