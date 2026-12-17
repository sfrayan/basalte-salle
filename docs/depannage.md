# Dépannage de la Salle

| Ce que tu vois | La cause | Ce qu'il faut faire |
|---|---|---|
| Les agents arrivent mais n'entendent rien (« NoDecryptorForUser » dans `salle.log`) | `davey` 0.2 installé avec discord.py 2.7.1 | Revenir à `davey==0.1.7` dans l'environnement de la Salle |
| Rien n'est transcrit alors que tu parles | Discord ne dit pas qui parle et deux humains sont en vocal | Rester seul humain dans le salon, ou parler après l'autre |
| Les 9 bots répondent à chaque phrase | `/voice join` de Hermes a été utilisé | Ne pas l'utiliser : la Salle s'occupe de tout |
| Une réponse met 30 s ou plus | Un agent occupe la carte à l'écrit | Normal sur une seule carte ; le relais donne la priorité à la voix |
| Ollama recharge le modèle sans arrêt | Un programme envoie un `num_ctx` différent de celui de Hermes | La Salle n'en envoie pas ; vérifier les autres programmes |
| Un agent dit « J'arrive en vocal » au lieu de parler | La section « Réunions vocales » de l'âme est restée dans le prompt | Elle est retirée par la Salle ; mettre à jour `salle.py` |
| Les noms sont écorchés | `presence_penalty` trop haut | Rester à 0,5 |
| Le PC plante au chargement (« CUDA error: shared object initialization failed ») | Mémoire engagée à la limite (modèle + Whisper) | Agrandir le fichier d'échange |
