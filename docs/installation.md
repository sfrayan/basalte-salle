# Installer la Salle

## Ce qu'il faut
- La Ruche en place ([basalte-lab](https://github.com/sfrayan/basalte-lab)) : la Salle se connecte avec les bots des agents et lit leurs tokens dans les `.env` de Hermes.
- Le Python de Hermes (le script le trouve tout seul dans `%LOCALAPPDATA%\hermes\tools\python-*`).
- Un salon vocal sur le serveur (le kit crée « général » dans la catégorie de la Ruche).
- Environ 1 Go d'espace (environnement Python + Whisper « small »).

## Étapes
1. Copie le dossier `salle/` dans `%USERPROFILE%\salle` sur le PC de l'IA.
2. Lance `installer.ps1`. Il crée un environnement Python à part (sans toucher à celui de Hermes), installe discord.py avec la voix, `davey` 0.1.7, PyNaCl, faster-whisper et edge-tts, puis télécharge Whisper « small ».
3. Lance `installer-tache.ps1`. Il crée la tâche planifiée `Basalte_Salle`, qui lance `salle.py` sans fenêtre à l'ouverture de session et le relance s'il s'arrête.
4. Va dans le salon vocal, puis écris « @everyone on se voit en vocal » : l'équipe arrive.

## Désinstaller
Arrête et supprime la tâche (`schtasks /End /TN Basalte_Salle`, puis `schtasks /Delete /TN Basalte_Salle /F`), puis efface le dossier `%USERPROFILE%\salle`.
