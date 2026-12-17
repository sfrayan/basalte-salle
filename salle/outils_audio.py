"""Petits outils audio de la Salle de réunion : où est ffmpeg, et lancer ffmpeg sans fenêtre."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def resolve_ffmpeg_executable() -> str:
    """Le ffmpeg fourni avec Hermes (aucune installation en plus), sinon celui du PATH."""
    explicite = (os.getenv("FFMPEG_PATH") or "").strip()
    if explicite:
        return explicite
    outils = Path(os.environ.get("LOCALAPPDATA", "")) / "hermes" / "tools"
    trouves = sorted(outils.glob("ffmpeg-*/bin/ffmpeg.exe"))
    if trouves:
        return str(trouves[-1])
    return shutil.which("ffmpeg") or "ffmpeg"


def windows_hide_flags() -> int:
    """Pas de fenêtre de console quand ffmpeg tourne (Windows)."""
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)
