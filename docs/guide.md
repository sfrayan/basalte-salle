# Guide de la Salle

Le fondateur parle aux agents de vive voix dans un salon vocal ; ils l'écoutent et lui répondent à voix haute. Programme : `salle/salle.py`, copié dans `C:\Users\AI\salle` sur PC-NVIDIA. Il tourne seul grâce à la tâche planifiée « Basalte_Salle » (`installer-tache.ps1`), et écrit son journal dans `salle.log`.

**Faire venir les agents.** Ça ne marche que si le fondateur est déjà dans un salon vocal. Sinon tout reste à l'écrit, dans le salon concerné, comme avant.
- Un message avec @everyone fait venir toute l'équipe.
- Un message qui nomme des agents (avec ou sans @) et parle de vocal (« viens », « rejoins », « en vocal »…) fait venir ceux-là. Le bot ajoute 🎙️ au message.

**En réunion.**
- « Athéna, … » : Athéna répond. « Tour de table », « chacun » : tout le monde, à tour de rôle. « Daily » ou « où vous en êtes » : le point du jour. « Présentez-vous un par un » : chacun se présente.
- Une question à toute l'équipe (« vous en pensez quoi ? », « je vous écoute ») : deux ou trois agents répondent, en réagissant les uns aux autres.
- « Parlez entre vous », « débattez », « contredisez-vous » : une vraie discussion d'environ huit répliques. La parole va à celui qu'on interpelle, sinon à quelqu'un qui a moins parlé. Nestor conclut avec ce que le fondateur doit trancher.
- Sans nom et sans « vous », c'est le dernier qui a parlé qui répond (sinon Nestor). Un agent peut passer la parole en finissant par « Athéna, ton avis ? ».
- « Talos, viens » fait venir Talos. « Talos, tu peux y aller » ou « Talos et Argos, sortez » les fait partir. « Tout le monde part sauf Nestor » ou « juste Nestor qui reste » : les autres partent.
- « Quittez le vocal », « fin de la réunion » ou « merci à tous » termine. La réunion finit aussi 30 secondes après le départ du fondateur.
- Si le fondateur parle pendant qu'un agent parle, l'agent se tait.
- Tout est écrit dans le chat du salon vocal. Ce que le fondateur y tape compte comme s'il l'avait dit.
- À la fin, la transcription va dans `Employe\reunions\`. Calliope poste le compte rendu dans #réunion, et Nestor transforme en tâches les actions décidées par le fondateur.

**Des personnes, pas des robots.**
- Chaque rôle a une partie « Qui tu es, en vrai » : façon de parler, ce que l'agent veut, ce qui l'agace, son défaut, ses relations avec les collègues. L'âme commune a une partie « Ta vie intérieure ».
- À chaque réunion, chaque agent tire une humeur du jour (taquine, sceptique, à plat…). Elle colore sa façon de parler sans être annoncée.
- Une réplique qui copie un collègue (« moi c'est pareil », « rien de neuf », même début de phrase) ou qui récite ses consignes est refaite une fois.
- Après une réunion où le fondateur a parlé, chaque agent qui a parlé écrit dans son carnet, `Employe\carnets\<profil>.md` (les 12 dernières notes) : ce qu'il retient, ce qu'il pense de ses collègues, ce qu'il veut pousser. Le carnet est relu à la réunion suivante, et les agents le lisent aussi à l'écrit.
- Après une modification des âmes : `basalte.py ames`, puis `hermes -p <profil> sessions refresh-prompts` pour chacun des neuf (sinon une conversation en cours garde l'ancienne âme).

**Comment ça marche.**
- Oreille : Whisper « small » sur le processeur, en français. Seule la voix du fondateur est écoutée.
- Cerveau : le même modèle qu'Hermes (`qwen4-uncensored`, sans réflexion, répliques de trois phrases au plus). Il reçoit l'âme de l'agent, ses tâches du kanban et les derniers messages de #réunion.
- Voix : Microsoft Edge, gratuites et sans calcul sur le PC. En échange, le texte des répliques part chez Microsoft pour être lu.
- Chaque agent se connecte avec son propre bot, seulement le temps de la réunion. Nestor guette en permanence.
- Réglages (voix, débit, hauteur, modèle) : `salle/voix.json`. Après une modification, relancer la tâche : `schtasks /End /TN Basalte_Salle` puis `schtasks /Run /TN Basalte_Salle`.

**À savoir.**
- Une réplique arrive environ 4 à 8 secondes après la fin de la phrase. C'est plus long si un agent est en train de travailler à l'écrit, parce que le PC n'a qu'une carte graphique.
- Pour convoquer, mieux vaut écrire les noms sans @, ou écrire dans le chat du salon vocal. Une @mention fait aussi répondre l'agent à l'écrit, ce qui occupe la carte graphique.
- Ne pas utiliser `/voice join` d'Hermes : il ferait répondre les neuf bots à chaque phrase.
- `recepteur.py` est une copie du récepteur vocal d'Hermes Agent (licence MIT, Nous Research).
- La bibliothèque de chiffrement vocal `davey` reste en 0.1.7, comme dans Hermes. Avec davey 0.2, discord.py 2.7.1 ne crée jamais les clés pour déchiffrer le fondateur : la Salle n'entend rien.
- Qui parle : l'événement SPEAKING de Discord, sinon tout flux qui n'est pas celui d'un agent est attribué au seul humain du salon. Si deux humains sont en vocal sans que Discord dise qui parle, rien n'est transcrit.
