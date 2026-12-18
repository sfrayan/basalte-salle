![Basalte Salle](assets/banniere.png)

<p align="center"><img alt="Licence MIT" src="https://img.shields.io/badge/licence-MIT-386BFF"> <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-00D9FF"> <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-925CFF"> <img alt="Discord" src="https://img.shields.io/badge/Discord-voix-5865F2"></p>

<p align="center"><b>Une vraie réunion vocale sur Discord avec neuf agents IA : tu parles, ils t'entendent, ils se répondent et ils lancent le travail.</b></p>

---

## Sommaire
- [Ce que c'est](#ce-que-cest)
- [Les voix](#les-voix)
- [Comment ça marche](#comment-ça-marche)
- [Ce qu'il y a dans le dépôt](#ce-quil-y-a-dans-le-dépôt)
- [Démarrage rapide](#démarrage-rapide)
- [Documentation](#documentation)
- [Limites](#limites)

## Ce que c'est

Tu rejoins le salon vocal, tu dis « @everyone on se voit en vocal », et l'équipe arrive. Tu parles normalement : chaque agent t'entend, décide s'il a quelque chose à dire, et répond **avec sa propre voix**. Ils peuvent se couper, se relancer, rire, et ils retiennent ce qui s'est dit.

- 🗣️ **Neuf esprits distincts**, avec leur âme, leur mémoire, leur humeur du jour et leurs pensées privées.
- ⚡ **4 à 8 secondes** entre ta phrase et la réponse.
- ✅ **Des actes** : ce qui est décidé devient des cartes de travail, et ce qui te revient est épinglé.
- 🤝 **Des apartés** : les agents se réunissent aussi entre eux, sans toi, pour trancher.
- 📝 **Un compte rendu** posté dans #réunion à la fin, et un carnet par agent.

## Les voix

![Les neuf voix](assets/les-voix.png)

Chaque agent a une voix neuronale à lui (`salle/voix.json`), avec sa vitesse et sa hauteur.

## Comment ça marche

```mermaid
sequenceDiagram
  participant F as Fondateur
  participant D as Discord (vocal)
  participant S as Salle (salle.py)
  participant W as Whisper (processeur)
  participant C as Contrôleur d'IA
  participant E as Voix Edge
  F->>D: parle
  D->>S: audio
  S->>W: phrase complète
  W-->>S: texte
  S->>S: qui a envie de répondre ?
  S->>C: demande d'IA (priorité voix)
  C-->>S: réponse + pensée privée + actes
  S->>E: texte à dire
  E-->>S: audio
  S->>D: l'agent parle
  S-->>S: cartes, carnet, compte rendu
```

Détails : [docs/fonctionnement.md](docs/fonctionnement.md).

## Ce qu'il y a dans le dépôt

```
basalte-salle/
├── salle/
│   ├── salle.py              le programme : écoute, tours de parole, esprits, actes, apartés
│   ├── recepteur.py          reçoit l'audio de Discord, découpe les phrases
│   ├── outils_audio.py       conversion et mixage du son
│   ├── esprits.json          les sujets qui donnent envie de parler à chacun
│   ├── voix.json             la voix de chaque agent
│   ├── installer.ps1         crée l'environnement Python et télécharge Whisper
│   └── installer-tache.ps1   crée la tâche planifiée Basalte_Salle
├── docs/                     la documentation
└── assets/                   les images du README
```

## Démarrage rapide

```powershell
# sur le PC de l'IA, avec la Ruche déjà en place
Copy-Item -Recurse salle $env:USERPROFILE\salle
cd $env:USERPROFILE\salle
.\installer.ps1          # environnement + Whisper (≈ 1 Go)
.\installer-tache.ps1    # démarrage automatique
```

Puis va dans le salon vocal et écris « @everyone on se voit en vocal ».

## Documentation

| Page | Contenu |
|---|---|
| [Installation](docs/installation.md) | Ce qu'il faut, les étapes, désinstaller |
| [Fonctionnement](docs/fonctionnement.md) | Les trois sens, les esprits, un tour de parole, les actes, les apartés |
| [Guide complet](docs/guide.md) | Les règles de parole, la mémoire, tous les réglages, les essais successifs |
| [Dépannage](docs/depannage.md) | « Ils n'entendent rien », réponses lentes, plantages |

## Limites

- Les voix partent chez Microsoft pour être lues (gratuit, mais pas 100 % local).
- Discord ne dit pas toujours qui parle : avec deux humains en vocal, une phrase peut être attribuée au mauvais.
- Sur une seule carte graphique, une réponse peut attendre qu'un agent finisse à l'écrit (la voix passe en premier dans la file).
- Elle dépend de la Ruche ([basalte-lab](https://github.com/sfrayan/basalte-lab)) pour les bots et les âmes.

> Les adresses dans les fichiers sont des exemples : `192.168.1.10` = le PC de l'IA (PC-NVIDIA), `192.168.1.20` = le second PC (PC-AMD). Aucun token, code, identifiant Discord ni donnée personnelle n'est dans ce dépôt.

## Les autres parties de Basalte

| | Dépôt | Ce que c'est |
|---|---|---|
| 🗺️ | [basalte](https://github.com/sfrayan/basalte) | La carte du projet : architecture, matériel, historique |
| 🐝 | [basalte-lab](https://github.com/sfrayan/basalte-lab) | La Ruche : 9 agents Hermes sur Discord |
| 🎙️ | [basalte-salle](https://github.com/sfrayan/basalte-salle) | Les réunions vocales avec les agents |
| ⚡ | [basalte-cluster](https://github.com/sfrayan/basalte-cluster) | Le contrôleur d'IA à deux PC |
| 🛠️ | [basalte-atelier](https://github.com/sfrayan/basalte-atelier) | Le poste de travail pour suivre et piloter les agents |
| 🧰 | [basalte-outils](https://github.com/sfrayan/basalte-outils) | Installation, accès, sauvegarde, déploiement |
| 💼 | [jobhunter](https://github.com/sfrayan/jobhunter) | Job Hunter, l'appli de recherche d'emploi (projet à part) |

## Licence

[MIT](LICENSE)
