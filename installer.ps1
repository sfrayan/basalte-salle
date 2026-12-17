# Installe la Salle de réunion vocale de Basalte Lab sur PC-NVIDIA, dans C:\Users\AI\salle.
# Un venv à part (Python d'Hermes, sans le modifier) : discord.py voix, Whisper local, voix Edge.
# davey est figé en 0.1.7 comme dans Hermes : discord.py 2.7.1 ne sait pas piloter davey 0.2 (clés de déchiffrement jamais créées).
# Tout se supprime en effaçant le dossier C:\Users\AI\salle.
$ErrorActionPreference = "Stop"
$Salle = "$HOME\salle"
$Py = (Get-ChildItem "$env:LOCALAPPDATA\hermes\tools" -Directory -Filter "python-*" | Sort-Object Name -Descending | Select-Object -First 1).FullName + "\python.exe"
New-Item -ItemType Directory -Force $Salle, "$Salle\modeles" | Out-Null
if (-not (Test-Path "$Salle\venv\Scripts\python.exe")) {
    Write-Host "Création du venv"
    & $Py -m venv "$Salle\venv"
}
$VPy = "$Salle\venv\Scripts\python.exe"
& $VPy -m pip install --disable-pip-version-check -q --upgrade pip
Write-Host "Bibliothèques"
& $VPy -m pip install --disable-pip-version-check -q "discord.py[voice]>=2.7" "davey==0.1.7" PyNaCl numpy faster-whisper edge-tts
if ($LASTEXITCODE -ne 0) { throw "pip a échoué" }
Write-Host "Modèle Whisper small"
& $VPy -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', download_root=r'$Salle\modeles'); print('whisper ok')"
& $VPy -c "import discord, nacl, davey, edge_tts, numpy, faster_whisper; print('discord', discord.__version__, '| davey', getattr(davey, '__version__', '?'), '| tout est importable')"
"{0:N0} Mo installés" -f ((Get-ChildItem $Salle -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
