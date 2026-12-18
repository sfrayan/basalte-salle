"""Salle de réunion vocale de Basalte Lab, sur PC-NVIDIA.

Le fondateur parle dans un salon vocal Discord ; la Ruche l'écoute et lui répond de vive voix.

Convocation (par écrit, quand le fondateur est déjà dans un salon vocal) :
- un @everyone fait venir toute l'équipe ;
- un message qui nomme des agents (avec ou sans @) et parle de vocal (« viens », « rejoins »,
  « en vocal »…) fait venir ceux-là.
S'il n'est pas en vocal, rien ne change : chacun répond à l'écrit, dans le salon concerné.

En vocal, chaque agent est un esprit à part (classe Esprit) : son âme, son carnet, son travail récent à l'écrit,
ses pensées privées pendant la réunion (que les autres n'entendent pas) et son envie de parler, qu'il calcule
lui-même à chaque réplique (on l'a nommé, ça touche son métier, il n'a pas pu parler, son tempérament : esprits.json).
- « Athéna, … » : Athéna répond, puis la discussion continue si quelqu'un a vraiment envie de réagir.
  « tour de table », « daily », « chacun » : tout le monde, avec des réactions à chaud entre deux tours.
  « parlez entre vous », « débattez » : discussion libre, Nestor conclut. Sinon, celui qui a le plus envie répond.
- Tours courts (une ou deux phrases) ; le suivant prépare sa réplique pendant que l'autre parle et peut lui couper
  la parole ; les autres font « hm », « ah ouais ? » pendant qu'on parle (chaque bot a sa propre voix).
- Un agent peut lancer un travail pendant la réunion (ligne FAIT : une vraie carte Hermes, qui démarre tout de suite)
  et dire au fondateur ce que lui seul peut faire (ligne POUR_TOI : écrite dans le chat et reprise au compte rendu).
- « Talos, viens » fait venir Talos ; « Talos, tu peux y aller » le fait partir ;
  « fin de la réunion » termine. Si le fondateur parle pendant qu'un agent parle, l'agent se tait.
- Chaque réplique est écrite dans le chat du salon vocal. Ce que le fondateur y tape compte comme parlé.
- À la fin, la transcription va dans le bureau (reunions\\) et Calliope poste le compte rendu dans #réunion.

Écoute : Whisper « small » sur le processeur. Cerveau : Ollama (qwen4, sans réflexion, réponses courtes).
Voix : Microsoft Edge (gratuites, en ligne : le texte des agents part chez Microsoft pour être lu).
Chaque agent se connecte à Discord avec son propre bot, seulement le temps de la réunion.

Lancement : venv\\Scripts\\pythonw.exe salle.py (tâche planifiée « Basalte_Salle », ex-Basalte_Salle). Journal : salle.log.
"""
from __future__ import annotations

import asyncio
import datetime
import difflib
import json
import logging
import logging.handlers
import os
import queue
import random
import re
import socket
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")    # numpy réserverait ~350 Mo de mémoire pour rien
ICI = Path(__file__).resolve().parent
KIT = Path.home() / "kit-lab"
sys.path.insert(0, str(ICI))
sys.path.insert(0, str(KIT))

import discord  # noqa: E402
import edge_tts  # noqa: E402

try:
    import basalte as o  # noqa: E402
except ImportError:
    import basalte as o  # noqa: E402  (ancien nom)
import recepteur  # noqa: E402
from outils_audio import resolve_ffmpeg_executable  # noqa: E402
from recepteur import VoiceReceiver  # noqa: E402

# ---------------------------------------------------------------- réglages
CONF = json.loads((ICI / "voix.json").read_text(encoding="utf-8"))
try:
    ESPRITS = json.loads((ICI / "esprits.json").read_text(encoding="utf-8"))
except (OSError, ValueError):
    ESPRITS = {}
MODELE = CONF.get("modele", "qwen4-uncensored")
ETAT = o.charger()
GUILD = int(ETAT["guild"])
FONDATEUR = int(ETAT["fondateur"])
BOTS = {p: int(b["id"]) for p, b in ETAT["bots"].items()}
AGENTS = {a["profil"]: a for a in o.AGENTS}
ORDRE = [a["profil"] for a in o.AGENTS]          # Nestor d'abord
SALON_REUNION = int(ETAT["salons"]["réunion"])
BUREAU = Path.home() / "Employe"
SUJETS = ICI / "sujets"                           # apartés demandés par les agents (kit-lab\aparte.py)
APARTES = {"actif": True, "heures": [0, 24], "pause_minutes": 0, "max_par_jour": 60, "repliques": 8,
           "peremption_heures": 8}                     # tout de suite, à toute heure ; 60 par jour au plus (garde-fou)
APARTES.update(CONF.get("apartes") or {})
FFMPEG = resolve_ffmpeg_executable()
OLLAMA = "http://127.0.0.1:11500/api/chat"   # relais du cluster (kit-cluster) ; 11434 = Ollama en direct
OCTETS_PAR_SECONDE = 48000 * 2 * 2                # PCM Discord : 48 kHz, stéréo, 16 bits
AVANT_FFMPEG = "-f mp3 -analyzeduration 0 -probesize 32"          # joue dès le premier morceau reçu
SANS_MENTION = discord.AllowedMentions.none()
VoiceReceiver.SILENCE_THRESHOLD = 1.2               # fin de phrase après 1,2 s de silence

log = logging.getLogger("salle")


def journalisation():
    h = logging.handlers.RotatingFileHandler(ICI / "salle.log", maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s", "%d/%m %H:%M:%S"))
    racine = logging.getLogger()
    racine.addHandler(h)
    racine.setLevel(logging.INFO)
    logging.getLogger("discord").setLevel(logging.WARNING)
    logging.getLogger("faster_whisper").setLevel(logging.WARNING)


# ---------------------------------------------------------------- texte
def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", (t or "").lower().replace("’", "'"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9' ]+", " ", t)


ALIAS = {
    "default": ["nestor"],
    "mentor": ["mentor"],
    "architecte": ["athena", "athene", "atena"],
    "developpeur": ["hephaistos", "ephaistos", "hephaestos", "efaistos", "hephaestus", "ephestos"],
    "securite": ["argos"],
    "ecran": ["talos", "thalos"],
    "designer": ["dedale", "dedal", "daedale", "dedalus"],
    "redacteur": ["calliope", "caliope", "kalliope"],
    "chercheur": ["tiresias", "tiresia", "tyresias", "tiresiasse"],
}


def noms_cites(texte: str) -> list[str]:
    """Les agents nommés dans la phrase, dans l'ordre où ils sont nommés (tolère les fautes de Whisper)."""
    trouves: list[str] = []
    for mot in norm(texte).split():
        mot = mot.split("'")[-1]                     # « d'Athéna » → athena
        for profil, alias in ALIAS.items():
            if profil in trouves:
                continue
            if any(mot == a or (len(a) >= 5 and mot.startswith(a))
                   or (len(mot) >= 6 and difflib.SequenceMatcher(None, mot, a).ratio() >= 0.8) for a in alias):
                trouves.append(profil)
    return trouves


R_FIN = re.compile(r"\b(fin de (la )?reunion|on (s'arrete|arrete) (la|ici)|c'est (tout|bon) pour (aujourd'hui|ce soir|moi|cette fois)"
                   r"|vous pouvez (y aller|partir|disposer)|merci a tous|merci tout le monde|la reunion est (finie|terminee)"
                   r"|on (clot|cloture|leve) la (seance|reunion)|bonne (soiree|journee|nuit) (a tous|tout le monde))\b")
R_VIENS = re.compile(r"\b(viens|venez|rejoins|rejoignez|rejoindre|appelle|appelez|fais venir|faites venir|ramene|ramenez)\b")
R_PARS = re.compile(r"\b(tu peux (y aller|partir|nous laisser|disposer|sortir)|au revoir|a plus tard|merci,? (c'est|ce sera) tout)\b")
R_PARTEZ = re.compile(r"\b(partez|sortez|quittez|quitter le voc\w*|quitte le voc\w*|tout le monde (part|sort|quitte|dehors|s'en va|degage)"
                      r"|laissez nous|allez vous en|vous pouvez (partir|disposer|sortir|nous laisser))\b")
R_PAS_DEPART = re.compile(r"\b(partez|partir|pars) (sur|la dessus|avec|en|dans|vers|du principe|de l'idee|d'un|d'une)\b")
R_SAUF = re.compile(r"\b(sauf|juste|seul|seule|seulement|uniquement|reste|restes|restent|restez|garde|gardez)\b")
R_GARDER = re.compile(r"\b(juste|seul|seule|seulement|uniquement)\b.*\b(reste|restes|restent|restez)\b"
                      r"|\b(reste|restez)\b.*\b(juste|seul|seule|seulement|uniquement)\b")
R_PRESENTER = re.compile(r"\b(presentez|presenter|presentation|presentations|qui vous etes|un par un|une par une)\b")
R_DEBAT = re.compile(r"\b(entre vous|debattez|debattre|debat|discutez|discuter|interagissez|interagir|contredi\w*"
                     r"|echangez|mettez vous d'accord|reagissez|disputez)\b")
R_VOUS = re.compile(r"\b(vous avez|vous en pensez|vous pensez|vous proposez|vous feriez|vous voulez|je vous ecoute"
                    r"|des idees|des propositions|qui veut|qui a une|quelqu'un|l'equipe|tout le monde|qui d'autre"
                    r"|qui est bloque|qui bloque|vous etes|vous faites|vous en etes)\b")
R_TOUR = re.compile(r"\b(tour de table|chacun|chacune|daily|point du jour|chacun votre tour|vos (avis|points|idees|avancees)"
                    r"|a tour de role|tour a tour|chacun son tour"
                    r"|votre avis a tous|tout le monde (donne|dit|me dit|me donne|son avis|a un avis)|ou vous en etes)\b")
R_DAILY = re.compile(r"\b(daily|point du jour|vos avancees|ou vous en etes|ce que vous avez fait|avancement)\b")
R_VOCAL_ECRIT = re.compile(r"\b(vocal|voc|viens|venez|rejoins|rejoignez|en voix|appel|reunion vocale)\b")
HALLU = re.compile(r"(sous-titr|amara\.org|merci d'avoir regard|abonnez-vous|vous abonner|^\W*$|^(euh|hum|hm|mh)\W*$"
                   r"|^merci\.?$|^\.+$)", re.IGNORECASE)
NOMS_POUR_WHISPER = ("Réunion de Basalte Lab avec Nestor, Mentor, Athéna, Héphaïstos, Argos, Talos, Dédale, "
                     "Calliope et Tirésias. On parle de projets, de code, de design et de recherche. "
                     "Présentez-vous un par un. Parlez entre vous. Tout le monde part sauf Nestor. Quittez le vocal.")


SOSIES = str.maketrans("аеосрхуікмтнвАЕОСРХУІКМТНВ", "aeocpxyikmtnbAEOCPXYIKMTHB")
ANGLAIS = re.compile(r"\b(side|anyway|basically|actually|by the way|whatever|though|sorry|yeah|right now|point is)\b", re.I)
META = re.compile(r"(phrases? max|quarante mots|mots max|r[ée]ponse courte|ma r[ée]plique|à voix haute|consigne"
                  r"|j'arrive en vocal|en tant qu'ia|ton humeur|mon humeur du moment|\(.*(ton|humeur|style).*\))", re.I)


def _latin(m: re.Match) -> str:
    """Un mot écrit avec des lettres cyrilliques (« Talос ») : on remet des lettres latines, et le bon nom si c'en est un."""
    mot = re.sub(r"[Ѐ-ӿ]", "", m.group(0).translate(SOSIES))
    for a in AGENTS.values():
        if difflib.SequenceMatcher(None, norm(mot), norm(a["nom"])).ratio() >= 0.7:
            return a["nom"]
    return mot


def nettoyer(t: str, nom: str, limite: int = 320, phrases: int = 3) -> str:
    """Texte prononçable : sans réflexion cachée, sans caractères chinois, markdown, emojis ni liens."""
    t = re.sub(r"<think>.*?</think>", "", t or "", flags=re.S)
    t = re.sub(r"[⺀-鿿가-힯぀-ヿ＀-￯]+", "", t)
    t = re.sub(r"\w*[Ѐ-ӿ]\w*", _latin, t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[*_#`>|~]+", "", t)
    t = re.sub(r"[\U0001F000-\U0001FAFF☀-➿️]", "", t)
    t = re.sub(rf"^\s*{re.escape(nom)}\s*:\s*", "", t.strip())
    t = re.sub(r"\s+", " ", t).strip()
    garde, n = [], 0
    for phrase in re.findall(r"[^.!?…]+[.!?…]*", t):
        phrase = phrase.strip()
        if not phrase:
            continue
        if garde and (n + len(phrase) > limite or len(garde) >= phrases):
            break
        garde.append(phrase)
        n += len(phrase)
    return " ".join(garde).strip()


def relais_vers(phrase: str, auteur: str, presents: list[str]) -> str | None:
    """Un agent qui finit par « Athéna, ton avis ? » passe la parole à Athéna (si elle est là)."""
    fin = re.findall(r"[^.!?…]+[.!?…]*", phrase)[-1:] or [phrase]
    if "?" not in fin[0]:
        return None
    for p in noms_cites(fin[0]):
        if p != auteur and p in presents:
            return p
    return None


# ---------------------------------------------------------------- cerveau, oreille, voix
GPU = asyncio.Lock()


def _ollama(messages: list[dict], num_predict: int, reglages: dict | None = None) -> str:
    # Pas de num_ctx : on garde celui du modèle, comme Hermes. Sinon Ollama recharge le modèle (~20 s)
    # à chaque passage entre une réplique vocale et un tour d'Hermes.
    corps = {"model": MODELE, "think": False, "stream": False, "keep_alive": "30m",
             "options": {"temperature": 0.7, "num_predict": num_predict, **(reglages or {})},
             "messages": messages}
    for essai in range(3):
        req = urllib.request.Request(OLLAMA, data=json.dumps(corps).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.load(r)["message"]["content"]
        except urllib.error.HTTPError as e:            # chargement raté (carte graphique pas prête) : on réessaie
            if e.code != 500 or essai == 2:
                raise
            log.warning("Ollama a échoué au chargement, nouvel essai")
            time.sleep(4 + 8 * essai)
    return ""


async def penser(messages: list[dict], num_predict: int = 160, reglages: dict | None = None) -> str:
    async with GPU:
        return await asyncio.to_thread(_ollama, messages, num_predict, reglages)


# Répliques vivantes : plus de variété, et une pénalité sur les mots déjà employés (recommandée par Qwen
# hors mode réflexion) pour éviter que chacun reprenne les tournures du précédent.
VIVANT = {"temperature": 0.85, "top_p": 0.9, "top_k": 40, "presence_penalty": 0.5}   # plus fort, il écorche les noms


async def prechauffer(oreille: bool = True):
    """Charge le modèle dès la convocation, pour que la première réponse ne l'attende pas."""
    try:
        await penser([{"role": "user", "content": "Réponds juste : ok."}], num_predict=2)
    except Exception as e:
        log.warning("Préchauffage du modèle : %s", e)
    if oreille:                                         # un aparté sans le fondateur n'a pas besoin de Whisper
        await asyncio.to_thread(_charger_whisper)


_whisper = None
STT = asyncio.Lock()


def _charger_whisper():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        t = time.time()
        _whisper = WhisperModel(CONF.get("whisper", "small"), device="cpu", compute_type="int8",
                                cpu_threads=4, download_root=str(ICI / "modeles"))
        log.info("Whisper chargé en %.1f s", time.time() - t)
    return _whisper


def _vers_16k(pcm: bytes):
    """PCM Discord (48 kHz stéréo) → tableau 16 kHz mono pour Whisper, par le ffmpeg d'Hermes."""
    import numpy as np
    sortie = subprocess.run([FFMPEG, "-loglevel", "error", "-f", "s16le", "-ar", "48000", "-ac", "2", "-i", "pipe:0",
                             "-f", "f32le", "-ar", "16000", "-ac", "1", "pipe:1"], input=pcm, capture_output=True,
                            check=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    return np.frombuffer(sortie, dtype=np.float32)


def _transcrire(audio) -> str:
    segments, _ = _charger_whisper().transcribe(audio, language="fr", beam_size=2, vad_filter=True,
                                                initial_prompt=NOMS_POUR_WHISPER,
                                                condition_on_previous_text=False)
    return " ".join(s.text.strip() for s in segments).strip()


async def transcrire(pcm: bytes) -> str:
    audio = await asyncio.to_thread(_vers_16k, pcm)
    async with STT:
        return await asyncio.to_thread(_transcrire, audio)


def reglage_voix(profil: str) -> dict:
    return CONF["voix"].get(profil) or CONF["voix"]["default"]


class FluxSon:
    """Le son d'Edge, morceau par morceau, lu par le ffmpeg de discord.py dans son propre fil.
    Écrire n'attend jamais ; arreter() débloque la lecture quand l'agent est coupé."""

    def __init__(self):
        self.file: queue.Queue = queue.Queue()
        self.arrete = False

    def ajouter(self, morceau: bytes):
        self.file.put(morceau)

    def finir(self):
        self.file.put(None)

    def arreter(self):
        self.arrete = True
        self.file.put(None)

    def read(self, _n: int = -1) -> bytes:
        while not self.arrete:
            try:
                morceau = self.file.get(timeout=0.5)
            except queue.Empty:
                continue
            if morceau is None:
                self.arrete = True
                return b""
            return morceau
        return b""


def orateur(r: VoiceReceiver, ssrc: int) -> int:
    """Qui a envoyé ce paquet audio. Discord n'envoie pas toujours l'événement SPEAKING qui le dit,
    et le repli d'Hermes (« le seul autre participant ») ne marche pas quand les agents sont là.
    Ici : un flux qui n'est pas celui d'un de nos agents vient du seul humain du salon."""
    uid = r._ssrc_to_user.get(ssrc, 0)
    if uid:
        return uid
    if ssrc in SSRC_AGENTS:
        return 0
    try:
        humains = [int(u) for u in r._vc.channel.voice_states if int(u) not in BOTS.values()]
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return 0
    return humains[0] if humains == [FONDATEUR] else 0


SSRC_AGENTS: set[int] = set()        # flux audio de nos agents en vocal (tenu à jour par la réunion)
recepteur.packet_speaker = orateur


# ---------------------------------------------------------------- un agent en vocal
class Membre:
    """Un agent : son bot Discord (connecté seulement pendant la réunion, sauf Nestor qui guette)."""

    def __init__(self, profil: str):
        self.profil = profil
        self.nom = AGENTS[profil]["nom"]
        self.client: discord.Client | None = None
        self.tache: asyncio.Task | None = None
        self.vc: discord.VoiceClient | None = None
        self.son: FluxSon | None = None

    async def connecter(self):
        if self.client is not None and not self.client.is_closed():
            await asyncio.wait_for(self.client.wait_until_ready(), 60)   # déjà connecté ou en reconnexion
            return
        intents = discord.Intents.none()
        intents.guilds = True
        intents.voice_states = True
        if self.profil == "default":
            intents.guild_messages = True
            intents.message_content = True
        c = discord.Client(intents=intents, chunk_guilds_at_startup=False, allowed_mentions=SANS_MENTION)
        if self.profil == "default":
            brancher_evenements(c)
        self.client = c
        await c.login(o.token(self.profil))
        self.tache = asyncio.create_task(c.connect(reconnect=True), name=f"discord-{self.profil}")
        await asyncio.wait_for(c.wait_until_ready(), 60)

    def present(self) -> bool:
        return bool(self.vc is not None and self.vc.is_connected())

    async def rejoindre(self, salon_id: int) -> bool:
        await self.connecter()
        salon = self.client.get_channel(salon_id)
        if salon is None:
            log.warning("%s ne voit pas le salon vocal %s", self.nom, salon_id)
            return False
        if self.present():
            if self.vc.channel.id != salon_id:
                await self.vc.move_to(salon)
            return True
        self.vc = await salon.connect(self_deaf=False, self_mute=False, timeout=30, reconnect=True)
        SSRC_AGENTS.add(self.vc._connection.ssrc)
        log.info("%s est en vocal (%s, flux %s)", self.nom, salon.name, self.vc._connection.ssrc)
        return True

    async def partir(self):
        self.taire()
        if self.vc is not None:
            SSRC_AGENTS.discard(getattr(self.vc._connection, "ssrc", None))
            try:
                await self.vc.disconnect(force=True)
            except Exception as e:
                log.warning("%s : départ du vocal : %s", self.nom, e)
            self.vc = None
        if self.profil != "default" and self.client is not None:
            try:
                await self.client.close()
            except Exception:
                pass
            self.client = None

    def taire(self):
        if self.son is not None:
            self.son.arreter()
            self.son = None
        if self.vc is not None and self.vc.is_playing():
            self.vc.stop()

    async def ecrire(self, texte: str):
        if self.present():
            try:
                await self.vc.channel.send(texte[:1990], allowed_mentions=SANS_MENTION)
            except Exception as e:
                log.warning("%s n'arrive pas à écrire dans le chat vocal : %s", self.nom, e)

    async def parler(self, texte: str):
        """Dit le texte avec la voix Edge de l'agent ; le son part dès les premières secondes reçues."""
        if not texte or not self.present():
            return
        v = reglage_voix(self.profil)
        flux = edge_tts.Communicate(texte, v["voix"], rate=v.get("debit", "+0%"), pitch=v.get("hauteur", "+0Hz")).stream()
        tampon, complet = bytearray(), True
        try:
            async for morceau in flux:                   # ~1,5 s de son d'avance avant de démarrer
                if morceau["type"] == "audio":
                    tampon += morceau["data"]
                    if len(tampon) >= 9000:
                        complet = False
                        break
        except Exception as e:                            # pas d'Internet, voix inconnue… : le texte reste écrit
            log.warning("Voix Edge indisponible pour %s : %s", self.nom, e)
            return
        if not tampon or not self.present():
            return
        self.taire()
        son = self.son = FluxSon()
        son.ajouter(bytes(tampon))
        fini = asyncio.Event()
        boucle = asyncio.get_running_loop()
        debut = time.time()

        def apres(erreur):
            if erreur:
                log.warning("%s : lecture interrompue : %s", self.nom, erreur)
            boucle.call_soon_threadsafe(fini.set)
        self.vc.play(discord.FFmpegPCMAudio(son, pipe=True, executable=FFMPEG, before_options=AVANT_FFMPEG), after=apres)
        log.info("%s parle", self.nom)
        try:
            if not complet:
                async for morceau in flux:
                    if son.arrete:                       # coupé pendant qu'il parlait
                        break
                    if morceau["type"] == "audio":
                        son.ajouter(morceau["data"])
        except Exception as e:
            log.warning("Voix Edge interrompue pour %s : %s", self.nom, e)
        son.finir()
        try:
            await asyncio.wait_for(fini.wait(), 120)
        except asyncio.TimeoutError:
            log.warning("%s : lecture trop longue, coupée", self.nom)
        else:
            log.info("%s a fini de parler (%.1f s)", self.nom, time.time() - debut)
        finally:
            if self.son is son:
                self.taire()


# ---------------------------------------------------------------- la réunion
APARTE_REGLES = """

CETTE FOIS, LE FONDATEUR N'EST PAS LÀ : c'est un aparté entre collègues, que {de} a demandé pour parler de : « {sujet} ».
Vous parlez entre vous, de vive voix, pour décider ou vous répartir le travail. Ne t'adresse pas au fondateur et ne lui pose
pas de question : s'il doit agir, mets-le dans POUR_TOI. Quand une décision est prise, la personne concernée lance la carte
avec FAIT. Pas de politesses ni de « merci pour ce point » : allez droit au but.{carte}"""

REGLES_VOCAL = """

# En ce moment : réunion vocale

Tu es en réunion vocale sur le Discord de Basalte Lab, avec le fondateur. Présents : {collegues}.
Tu es une personne à part entière : tu n'entends que ce qui se dit à voix haute, tu as ta mémoire à toi (ton carnet,
ton travail récent) et tes pensées à toi, que personne d'autre n'entend. Ce que dit le fondateur est transcrit
automatiquement : il peut y avoir des fautes, devine le sens.

Comment on parle ici : une vraie discussion, pas des exposés.
- Une ou deux phrases courtes, vingt-cinq mots au plus, en français parlé. Pas de liste, pas de markdown, pas d'emoji,
  pas de lien, pas de code, pas un mot d'une autre langue. Tu n'as pas à tout dire d'un coup : la discussion continue.
- Tu réagis à ce qui vient d'être dit : tu rebondis, tu contredis avec tes raisons, tu complètes, tu chambres, tu poses
  une question à quelqu'un en le nommant. Tu es toi-même : ton caractère, ta façon de parler (« Qui tu es, en vrai »).
- Jamais de bilan de toi-même si on ne te l'a pas demandé. Jamais « moi c'est pareil », « moi aussi », « rien de neuf »,
  « de mon côté », « même tableau ». Ne reprends ni les mots ni les idées d'un collègue.
- Va droit au but : pas de « bonne question », ne commence pas par ton nom.

Quand quelque chose bloque :
- Tu ne dis jamais juste « je suis bloqué ». Tu dis ce qui bloque précisément, et ce que tu fais, toi, maintenant,
  pour le régler : un autre chemin, ou le collègue dont c'est le métier.
- Si ça dépend vraiment du fondateur, tu lui dis exactement quoi faire (sur quel PC, quoi ouvrir, quoi cliquer ou
  taper), en une phrase, et tu le mets aussi dans la ligne POUR_TOI.

Agir pendant la réunion :
- Si le fondateur demande quelque chose, ou si une action évidente débloque l'équipe, tu la lances tout de suite avec
  la ligne FAIT : la Salle crée une vraie carte de travail qui démarre dès maintenant, pour toi ou pour le collègue
  dont c'est le métier. Tu ne dis « je m'en occupe » ou « c'est lancé » que si tu écris la ligne FAIT.
- Ton vrai travail, c'est ce que dit ton contexte écrit ci-dessous : n'invente ni tâche, ni résultat, ni souvenir.
  Tes envies et tes avis, eux, sont libres.

Ta réponse a exactement ce format, sans rien d'autre :
PENSE: ce que tu penses vraiment à cet instant, pour toi seul (une phrase courte, personne ne l'entend)
DIT: ce que tu dis à voix haute
Et seulement si c'est utile, une ou deux lignes de plus :
FAIT: profil | titre court | ce qu'il faut faire, précisément (profils : {profils})
POUR_TOI: l'action précise que seul le fondateur peut faire
"""

CONSIGNES = {
    "tour": "C'est un tour de table : donne ton avis à toi, avec ton caractère, différent de ce que les autres ont "
            "déjà dit. Si tu n'es pas d'accord avec quelqu'un, dis-le. ",
    "daily": "C'est le point du jour. Une phrase sur où tu en es vraiment (d'après ton contexte écrit) ; si quelque "
             "chose bloque, ce que tu fais pour le débloquer ou ce que le fondateur doit faire. Si un collègue vient de "
             "dire quelque chose qui te fait réagir, réagis plutôt que de réciter. ",
    "presentation": "Le fondateur vous demande de vous présenter. Présente-toi à ta façon, en deux ou trois phrases : "
                    "qui tu es, ce que tu fais au Lab, et un trait de ton caractère, une envie ou un agacement. "
                    "Pas de liste de casquettes, et rien qui ressemble à la présentation d'un collègue. ",
    "debat": "C'est une discussion libre entre collègues sur ce que le fondateur vient de lancer ; lui écoute. "
             "Réponds directement à {dernier} : d'accord ou pas, et pourquoi, puis fais avancer la discussion "
             "(une proposition concrète, une objection, ou une question à un collègue que tu nommes). ",
    "spontane": "Le fondateur s'adresse à toute l'équipe. Tu prends la parole parce que tu as quelque chose à dire, "
                "avec ton avis à toi. ",
    "suite": "Réponds à ce que le fondateur vient de dire, à ta façon. ",
    "libre": "La discussion continue : ce que {dernier} vient de dire te fait réagir. Réponds-lui directement, avec ton "
             "avis à toi, et fais avancer (une idée, une objection, ou une question à quelqu'un que tu nommes). ",
    "reaction": "Tu réagis à chaud à ce que {dernier} vient de dire, en une seule phrase courte, avant que la parole "
                "reprenne. ",
    "reponse": "{dernier} vient de t'interpeller : réponds-lui directement. ",
    "conclure": "La discussion s'arrête là. En deux phrases, à ta façon : où en est l'équipe, ce qui est lancé, et ce que "
                "le fondateur doit trancher ou faire. ",
    "aparte": "C'est un aparté entre collègues, sans le fondateur. Réponds à {dernier} : d'accord ou pas, et pourquoi, "
              "puis fais avancer vers une décision (une proposition concrète, une objection, ou qui fait quoi). Si un "
              "travail est décidé, lance-le avec FAIT. ",
    "aparte_ouvrir": "Tu as demandé cet aparté. Lance le sujet en deux phrases : ce qu'il faut décider ou se répartir, et "
                     "ta proposition à toi. Interpelle le collègue dont tu as le plus besoin, par son prénom. ",
    "aparte_conclure": "L'aparté s'arrête là. En deux phrases : ce que vous avez décidé et qui fait quoi. Si un travail "
                       "décidé n'est pas encore lancé, lance-le avec FAIT. ",
    "daily_libre": "C'est le point du jour. Tu n'as aucune tâche en ce moment : n'en parle pas du tout (le fondateur "
                   "le sait). Va droit à ce qui t'occupe la tête : une envie, une idée que tu veux pousser, un avis sur "
                   "ce qu'un collègue vient de dire, ou un truc qui te gêne. ",
}
COUPE = ("Tu coupes la parole à {dernier} au milieu de sa phrase, parce que ça te fait réagir : commence par une amorce "
         "naturelle (« Attends, », « Non mais », « Pardon, mais ») et va droit à ton objection ou ton idée. ")

# Comment la parole circule, selon ce que le fondateur a lancé : combien de répliques libres au plus après les
# réponses obligées, et l'envie qu'il faut avoir pour les prendre (voir Esprit.envie).
MODES = {
    "cible": {"budget": 3, "seuil": 2.4},
    "suite": {"budget": 2, "seuil": 1.9},
    "spontane": {"budget": 4, "seuil": 1.1},
    "debat": {"budget": 8, "seuil": 0.4},
    "tour": {"budget": 1, "seuil": 2.6, "reactions": 3},
    "daily": {"budget": 1, "seuil": 2.6, "reactions": 3},
    "presentation": {"budget": 0, "seuil": 9, "reactions": 1},
    "aparte": {"budget": 8, "seuil": 0.3},
}
COURTS = ("libre", "reaction", "reponse", "debat", "suite", "spontane", "cible", "aparte", "aparte_ouvrir",
          "aparte_conclure")

HUMEURS = ["pleine forme, envie de parler", "un peu à plat aujourd'hui", "bonne humeur", "humeur taquine",
           "humeur sceptique", "impatience, envie que ça avance", "la tête pleine d'idées", "calme et concentration",
           "envie de bousculer les habitudes", "un peu de mauvaise humeur, sans raison particulière"]

BANNIS = re.compile(r"\b(moi c'est pareil|c'est pareil|pareil pour moi|moi aussi|moi non plus|rien de neuf|rien sur moi"
                    r"|je rebondis"
                    r"|de mon cote|meme tableau"
                    r"|meme chose (pour moi|de mon cote)|comme (l'a dit|disait|vient de dire))\b")


def trop_proche(texte: str, autres: list[str]) -> bool:
    """La réplique reprend une formule interdite ou commence comme celle d'un collègue."""
    n = norm(texte)
    debut = " ".join(n.split()[:3])
    return bool(BANNIS.search(n)) or any(debut and debut == " ".join(norm(a).split()[:3]) for a in autres)


def lire_carnet(profil: str, taille: int = 1200) -> str:
    try:
        texte = (BUREAU / "carnets" / f"{profil}.md").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return texte[-taille:]


def premier_mot(texte: str) -> str:
    mots = norm(texte).split()
    return mots[0] if mots else ""


def travail_recent(profil: str, jours: float = 3, combien: int = 5) -> str:
    """Ce que cet agent a lui-même écrit ces derniers jours (sa session Hermes à lui) : sa mémoire de travail."""
    import sqlite3
    base = o.dossier(profil) / "state.db"
    if not base.exists():
        return ""
    try:
        con = sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            lignes = con.execute(
                "SELECT content FROM messages WHERE role='assistant' AND content IS NOT NULL AND length(content) > 30 "
                "AND (tool_calls IS NULL OR tool_calls IN ('', '[]', 'null')) AND timestamp > ? "
                "ORDER BY timestamp DESC LIMIT ?", (time.time() - jours * 86400, combien)).fetchall()
        finally:
            con.close()
    except Exception as e:
        log.warning("Mémoire de travail de %s illisible : %s", AGENTS[profil]["nom"], e)
        return ""
    vus = []
    for (texte,) in reversed(lignes):
        texte = re.sub(r"<think>.*?</think>", "", texte, flags=re.S)
        texte = re.sub(r"\s+", " ", re.sub(r"[*_#`>|]+", "", texte)).strip()
        if texte:
            vus.append("- " + (texte[:220] + "…" if len(texte) > 220 else texte))
    return "\n".join(vus)


class Esprit:
    """Un agent tel qu'il vit la réunion : ce qu'il pense sans le dire, combien il a parlé, ce qu'il a sur le cœur,
    et son envie de parler, qu'il calcule lui-même à chaque réplique entendue."""

    def __init__(self, profil: str):
        self.profil = profil
        c = ESPRITS.get(profil, {})
        self.bavard = float(c.get("bavard", 0.5))
        self.impulsif = float(c.get("impulsif", 0.4))
        self.domaines = [norm(d).strip() for d in c.get("domaines", []) if norm(d).strip()]
        self.reactions = c.get("reactions") or ["Hm."]
        self.nouvelle_reunion()

    def nouvelle_reunion(self):
        self.pensees: list[str] = []      # à lui seul : jamais dites, jamais montrées aux autres
        self.paroles = 0
        self.frustration = 0.0           # il voulait parler et n'a pas eu la parole
        self.cartes = 0
        self.humeur = random.choice(HUMEURS)

    def envie(self, texte: str, auteur: str, presents: list[str], ordre: list[str]) -> float:
        n = f" {norm(texte)} "
        e = self.bavard + random.gauss(0, 0.35) + self.frustration
        cites = noms_cites(texte)
        if self.profil in cites and auteur != self.profil:
            e += 3.0
            if relais_vers(texte, auteur, presents) == self.profil:
                e += 2.0                                   # on lui pose une question
        elif cites and auteur == "fondateur":
            e -= 1.2                                       # le fondateur parle à quelqu'un d'autre
        e += min(1.5, 0.55 * sum(1 for d in self.domaines if f" {d}" in n))
        if auteur == "fondateur" and R_VOUS.search(n):
            e += 0.6
        if ordre and ordre[-1] == self.profil:
            e -= 6                                         # vient de parler
        elif self.profil in ordre[-3:]:
            e -= 0.9
        e -= 0.3 * self.paroles
        if any(m in self.humeur for m in ("pleine forme", "pleine d'idées", "impatience", "bousculer", "taquine")):
            e += 0.35
        elif any(m in self.humeur for m in ("à plat", "calme")):
            e -= 0.3
        return e


def lire_reponse(brut: str, nom: str, mode: str) -> dict:
    """PENSE / DIT / FAIT / POUR_TOI. Ce qui n'est pas dans DIT n'est jamais prononcé."""
    texte = re.sub(r"<think>.*?</think>", "", brut or "", flags=re.S)
    champs: dict[str, str] = {}
    courant = None
    for ligne in texte.splitlines():
        m = re.match(r"^\s*[*_]*\s*(PENSE|PENSÉE|PENSEE|DIT|FAIT|POUR[_ ]TOI)\s*[*_]*\s*:\s*(.*)$", ligne, re.I)
        if m:
            courant = norm(m.group(1)).replace(" ", "_").replace("pensee", "pense")
            champs[courant] = m.group(2).strip()
        elif courant and ligne.strip():
            champs[courant] = (champs[courant] + " " + ligne.strip()).strip()
    if "dit" not in champs:                              # le modèle a oublié le format : tout est la réplique,
        champs = {"dit": re.sub(r"(?im)^\s*(pense|pensée|fait|pour[_ ]toi)\s*:.*$", "", texte)}   # sauf ses notes
    courte = mode in COURTS
    return {"dit": nettoyer(champs.get("dit", ""), nom, 230 if courte else 320, 2 if courte else 3),
            "pense": re.sub(r"\s+", " ", champs.get("pense", ""))[:300],
            "fait": re.sub(r"\s+", " ", champs.get("fait", ""))[:600],
            "pour_toi": re.sub(r"\s+", " ", champs.get("pour_toi", ""))[:400]}


VIDE = re.compile(r"^\s*(\(?facultatif\)?|aucun|aucune|rien|non|néant|-|n/?a|none)\W*$", re.I)


def semblable(a: str, b: str) -> bool:
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio() >= 0.72


def question_au_fondateur(phrase: str, auteur: str) -> bool:
    """La réplique se termine par une question pour le fondateur : on lui laisse la parole."""
    fin = (re.findall(r"[^.!?…]+[.!?…]*", phrase)[-1:] or [phrase])[0]
    if "?" not in fin or auteur == "fondateur":
        return False
    n = f" {norm(fin)} "
    if any(p != auteur for p in noms_cites(fin)) or re.search(r" (vous|quelqu'un|l'equipe|les autres|on) ", n):
        return False
    return bool(re.search(r" (fondateur|patron|tu|toi|ton|ta|tes|t'|t) ", n))


def lancer_carte(assignee: str, auteur: str, titre: str, corps: str, cle: str) -> tuple[bool, str]:
    env = dict(os.environ, USERDOMAIN=os.environ.get("COMPUTERNAME", ""))
    r = subprocess.run([str(o.HERMES), "kanban", "create", "--assignee", assignee, "--created-by", auteur,
                        "--workspace", f"dir:{BUREAU}", "--max-runtime", "2h", "--idempotency-key", cle,
                        "--body-file", "-", "--json", titre],
                       input=corps, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                       timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    sortie = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"\bt_[0-9a-f]{6,}\b", sortie)
    return r.returncode == 0 and m is not None, (m.group(0) if m else sortie[-300:])



CR_APARTE = """Voici la transcription d'un aparté vocal entre agents du Lab (sans le fondateur), sur : « {sujet} ».
Rédige son compte rendu pour le salon #réunion, en Markdown Discord, très court et en français :
**Décidé** (deux lignes au plus ; « rien de tranché » sinon)
**Qui fait quoi** (seulement ce qui a été dit ; « personne » sinon)
**Pour le fondateur** (seulement s'il doit agir ou trancher ; sinon n'écris pas cette partie)
N'invente rien : la transcription peut contenir des fautes, ne garde que ce qui est clair.
Dernière ligne, seule : ACTIONS: oui ou ACTIONS: non.

Transcription :
"""

CR_CONSIGNE = """Voici la transcription d'une réunion vocale du Lab. Rédige son compte rendu pour le salon #réunion, en Markdown Discord, court et en français :
**Résumé** (trois lignes au plus)
**Décisions du fondateur** (seulement ce que le fondateur a dit ou validé ; « aucune » sinon)
**Actions** (qui fait quoi, seulement si c'est décidé ; « aucune » sinon)
**Questions ouvertes**
N'invente rien : la transcription automatique peut contenir des fautes, ne garde que ce qui est clair.
Dernière ligne, seule : ACTIONS: oui (s'il y a des actions décidées) ou ACTIONS: non.

Transcription :
"""


def lire_ame(profil: str) -> str:
    try:
        ame = (o.dossier(profil) / "SOUL.md").read_text(encoding="utf-8")
        # la partie « Réunions vocales » sert aux agents à l'écrit (« J'arrive en vocal. ») : ici, on y est déjà
        return re.sub(r"^# Réunions vocales\n.*?(?=^# )", "", ame, flags=re.S | re.M)
    except OSError:
        return f"Tu es {AGENTS[profil]['nom']}, {AGENTS[profil]['titre']} chez Basalte Lab."


class Reunion:
    def __init__(self):
        self.membres = {p: Membre(p) for p in ORDRE}
        self.salon: int | None = None
        self.journal: list[tuple[str, str]] = []
        self.contexte: dict[str, str] = {}
        self.debut = 0.0
        self.oreille: Membre | None = None
        self.recepteur: VoiceReceiver | None = None
        self.t_ecoute: asyncio.Task | None = None
        self.t_paroles: asyncio.Task | None = None
        self.paroles: asyncio.Queue = asyncio.Queue()
        self.tour: asyncio.Task | None = None
        self.dernier: str | None = None
        self.t_fin: asyncio.Task | None = None
        self.verrou = asyncio.Lock()
        self.esprits = {p: Esprit(p) for p in ORDRE}     # neuf esprits distincts, chacun sa mémoire
        self.memoires: dict[str, str] = {}
        self.cartes: list[str] = []                       # travail lancé pendant la réunion
        self.lancees: list[tuple[str, str]] = []          # (pour qui, titre), pour ne pas lancer deux fois la même chose
        self.demandes: list[tuple[str, str]] = []         # ce que seul le fondateur peut faire
        self.occupe: dict[str, bool] = {}
        self.aparte: dict | None = None                   # aparté en cours (sans le fondateur), sinon None
        self.dernier_aparte = 0.0
        self.apartes_du_jour: list[float] = []
        self.t_apartes: asyncio.Task | None = None

    @property
    def active(self) -> bool:
        return self.salon is not None

    def sans_fondateur(self) -> bool:
        return self.aparte is not None and not self.aparte.get("fondateur")

    def presents(self) -> list[str]:
        return [p for p in ORDRE if self.membres[p].present()]

    # --- arrivées et départs
    async def convoquer(self, profils: list[str], salon_id: int, ecrit: str | None = None, silencieux: bool = False):
        async with self.verrou:
            nouvelle = not self.active
            if nouvelle:
                self.salon, self.journal, self.debut, self.dernier = salon_id, [], time.time(), None
                for e in self.esprits.values():
                    e.nouvelle_reunion()
                self.cartes, self.demandes, self.lancees = [], [], []
                asyncio.create_task(self.charger_contexte())
                asyncio.create_task(prechauffer(not silencieux))   # le modèle d'abord, Whisper ensuite
            elif salon_id != self.salon:
                await self.demenager(salon_id)
            a_venir = [p for p in profils if not self.membres[p].present()]
            resultats = await asyncio.gather(*(self.membres[p].rejoindre(self.salon) for p in a_venir),
                                             return_exceptions=True)
            arrives = []
            for p, r in zip(a_venir, resultats):
                if r is True:
                    arrives.append(p)
                else:
                    log.warning("%s n'a pas pu venir en vocal : %r", AGENTS[p]["nom"], r)
            if not self.presents():
                log.warning("Personne n'a pu venir : réunion annulée")
                self.salon = None
                return
            await self.assurer_oreille()
            if self.t_paroles is None or self.t_paroles.done():
                self.t_paroles = asyncio.create_task(self.boucle_paroles())
        log.info("Convocation : %s (nouvelle réunion : %s)", ", ".join(AGENTS[p]["nom"] for p in arrives) or "personne", nouvelle)
        if ecrit:
            await self.traiter(f"(écrit) {ecrit}", ecrit=True)
        elif arrives and not silencieux:
            qui = "default" if "default" in arrives else arrives[0]
            if nouvelle and len(arrives) > 2:
                texte = "Salut ! Toute l'équipe est là, on t'écoute."
            elif nouvelle:
                texte = "Salut, je suis là. Je t'écoute."
            else:
                texte = "Me voilà."
            await self.dire(qui, texte)

    async def demenager(self, salon_id: int):
        """Le fondateur a changé de salon vocal : tout le monde le suit."""
        self.couper()
        if self.recepteur is not None:
            self.recepteur.stop()
            self.recepteur = None
        for p in self.presents():
            try:
                await self.membres[p].rejoindre(salon_id)
            except Exception as e:
                log.warning("%s ne suit pas : %s", AGENTS[p]["nom"], e)
        self.salon = salon_id
        await self.assurer_oreille()

    async def assurer_oreille(self):
        """Un seul agent écoute (Nestor s'il est là) et ne garde que la voix du fondateur."""
        if not self.active:
            return
        pres = self.presents()
        if self.oreille is not None and self.oreille.profil in pres and self.recepteur is not None and self.recepteur._running:
            return
        if self.recepteur is not None:
            self.recepteur.stop()
            self.recepteur = None
        if self.t_ecoute is not None:
            self.t_ecoute.cancel()
            self.t_ecoute = None
        if not pres:
            self.oreille = None
            return
        self.oreille = self.membres["default" if "default" in pres else pres[0]]
        r = VoiceReceiver(self.oreille.vc, allowed_user_ids={str(FONDATEUR)})
        r.start()
        self.recepteur = r
        self.t_ecoute = asyncio.create_task(self.boucle_ecoute(r))
        log.info("%s écoute le fondateur", self.oreille.nom)

    async def renvoyer(self, profil: str):
        m = self.membres[profil]
        await self.dire(profil, "Ça marche, à plus tard.")
        await m.partir()
        if not self.presents():
            await self.terminer(au_revoir=False)
        else:
            await self.assurer_oreille()

    async def renvoyer_groupe(self, partants: list[str]):
        """Plusieurs agents quittent la réunion d'un coup ; un seul dit au revoir pour tous."""
        if len(partants) == 1:
            await self.renvoyer(partants[0])
            return
        qui = random.choice(partants)
        await self.dire(qui, random.choice(["Allez, on vous laisse. À plus !", "Ça marche, on file. À tout à l'heure.",
                                            "Compris, on sort. Bonne suite !"]))
        await asyncio.gather(*(self.membres[p].partir() for p in partants), return_exceptions=True)
        log.info("Partis : %s", ", ".join(AGENTS[p]["nom"] for p in partants))
        if not self.presents():
            await self.terminer(au_revoir=False)
        else:
            await self.assurer_oreille()

    def programmer_fin(self, delai: float = 30):
        if self.t_fin is None or self.t_fin.done():
            async def fin():
                await asyncio.sleep(delai)
                log.info("Le fondateur est parti : fin de réunion")
                await self.terminer(au_revoir=False)
            self.t_fin = asyncio.create_task(fin())

    def annuler_fin(self):
        if self.t_fin is not None and not self.t_fin.done() and self.t_fin is not asyncio.current_task():
            self.t_fin.cancel()
        self.t_fin = None

    async def terminer(self, au_revoir: bool = True):
        if not self.active:
            return
        self.couper()
        pres = self.presents()
        parole_fondateur = sum(1 for q, _ in self.journal if q == "fondateur")
        if au_revoir and pres:
            qui = "default" if "default" in pres else pres[0]
            await self.dire(qui, "Merci à tous. Calliope poste le compte rendu dans réunion." if parole_fondateur >= 2
                            else "Ça marche, à plus tard.")
        journal, debut = list(self.journal), self.debut
        aparte, self.aparte = self.aparte, None
        self.salon = None                                # plus de réunion : les événements de départ sont ignorés
        self.annuler_fin()
        if self.recepteur is not None:
            self.recepteur.stop()
        ici = asyncio.current_task()
        for t in (self.t_ecoute, self.t_paroles):
            if t is not None and t is not ici:
                t.cancel()
        await asyncio.gather(*(self.membres[p].partir() for p in self.presents()), return_exceptions=True)
        self.oreille, self.recepteur, self.t_ecoute, self.t_paroles = None, None, None, None
        self.journal, self.contexte, self.paroles = [], {}, asyncio.Queue()
        global _whisper
        _whisper = None                                  # rend la mémoire au PC entre deux réunions
        log.info("Réunion terminée (%d répliques)", len(journal))
        pensees = {p: list(e.pensees) for p, e in self.esprits.items()}
        if parole_fondateur >= 2:
            asyncio.create_task(apres_reunion(journal, debut, pensees, list(self.cartes), list(self.demandes)))
        elif aparte and sum(1 for q, _ in journal if q != "fondateur") >= 3:
            asyncio.create_task(apres_reunion(journal, debut, pensees, list(self.cartes), list(self.demandes), aparte))

    # --- apartés : les agents se parlent de vive voix, sans le fondateur
    def lancer_boucle_apartes(self):
        if APARTES.get("actif") and (self.t_apartes is None or self.t_apartes.done()):
            self.t_apartes = asyncio.create_task(self.boucle_apartes())

    def prochain_sujet(self) -> tuple[Path, dict] | None:
        maintenant = time.time()
        for f in sorted(SUJETS.glob("*.json")):          # « 0-… » (urgent) avant « 1-… », puis le plus ancien
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                f.unlink(missing_ok=True)
                continue
            if maintenant - float(d.get("quand", 0)) > APARTES["peremption_heures"] * 3600:
                log.info("Aparté périmé, abandonné : %s", d.get("sujet"))
                f.unlink(missing_ok=True)
                continue
            if d.get("de") in AGENTS and all(p in AGENTS for p in d.get("avec", [])) and d.get("sujet"):
                return f, d
            f.unlink(missing_ok=True)
        return None

    async def boucle_apartes(self):
        SUJETS.mkdir(parents=True, exist_ok=True)
        await asyncio.sleep(20)
        while True:
            try:
                await asyncio.sleep(3)
                if self.active or not ETAT.get("vocal"):
                    continue
                h = datetime.datetime.now().hour
                debut, fin = APARTES["heures"]
                if not (debut <= h < fin):
                    continue
                if time.time() - self.dernier_aparte < max(APARTES["pause_minutes"] * 60, 0) or time.time() < self.dernier_aparte:
                    continue
                self.apartes_du_jour = [t for t in self.apartes_du_jour if time.time() - t < 86400]
                if len(self.apartes_du_jour) >= APARTES["max_par_jour"]:
                    continue
                prochain = self.prochain_sujet()
                if prochain is None:
                    continue
                f, d = prochain
                f.unlink(missing_ok=True)
                self.dernier_aparte = time.time()
                self.apartes_du_jour.append(time.time())
                try:
                    await self.tenir_aparte(d)
                except Exception:
                    if d.get("essais", 0) < 2:           # IA ou Discord injoignable : on le refera dans une minute
                        d["essais"] = d.get("essais", 0) + 1
                        f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
                        self.dernier_aparte = time.time() + 60 - APARTES["pause_minutes"] * 60
                    raise
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Aparté")
                if self.aparte is not None and self.active:
                    await self.terminer(au_revoir=False)

    async def tenir_aparte(self, d: dict):
        """Réunit l'agent qui a demandé et ses collègues dans le salon vocal du Lab ; ils discutent, décident, lancent."""
        de, avec = d["de"], [p for p in d["avec"] if p != d["de"]]
        log.info("Aparté demandé par %s avec %s : %s", AGENTS[de]["nom"], ", ".join(AGENTS[p]["nom"] for p in avec), d["sujet"])
        self.aparte = {"de": de, "sujet": d["sujet"], "carte": d.get("carte", ""), "fondateur": False}
        await self.convoquer([de] + avec, int(ETAT["vocal"]), silencieux=True)
        if not self.active or self.aparte is None:
            self.aparte = None
            return
        ap = self.aparte
        guetteur = self.membres["default"].client
        salon = guetteur.get_channel(int(ETAT["vocal"])) if guetteur else None
        if salon is not None and FONDATEUR in getattr(salon, "voice_states", {}):
            ap["fondateur"] = True                       # il est déjà là : il entend tout, il peut intervenir
        try:
            await self.membres[de].ecrire(f"🗣️ **Aparté** demandé par {AGENTS[de]['nom']} : {d['sujet']}")
        except Exception:
            pass
        budget = int(APARTES["repliques"])
        reglage = MODES["aparte"]
        reglage["budget"] = max(2, budget - 2)
        self.tour = asyncio.create_task(self.faire_tour([de], "aparte", d["sujet"], chef=de))
        try:
            await self.tour
        except asyncio.CancelledError:
            if self.aparte is None or not self.aparte.get("fondateur"):
                raise
        if self.aparte is ap and not ap.get("fondateur") and self.active:
            await asyncio.sleep(2)
            await self.terminer(au_revoir=False)
        # si le fondateur a pris la parole, la réunion continue comme une réunion normale

    # --- écoute
    def secondes_fondateur(self, r: VoiceReceiver) -> float:
        with r._lock:
            total = sum(len(buf) for ssrc, buf in r._buffers.items()
                        if (r._ssrc_to_user.get(ssrc) or r._capture_speaker.get(ssrc, 0)) == FONDATEUR)
        return total / OCTETS_PAR_SECONDE

    async def boucle_ecoute(self, r: VoiceReceiver):
        dernier_signal = time.monotonic()
        try:
            while r._running:
                await asyncio.sleep(0.2)
                if time.monotonic() - dernier_signal >= 15:
                    dernier_signal = time.monotonic()
                    bilan = (r._packet_debug_count, r._decode_ok, r._decode_failed, r._dave_unmapped_dropped)
                    if bilan != getattr(self, "_bilan", None):
                        self._bilan = bilan
                        log.info("Oreille : %d paquets reçus, %d décodés, %d illisibles, %d sans orateur connu ; "
                                 "orateurs connus %s", *bilan, dict(r._ssrc_to_user))
                    try:
                        self.oreille.vc._connection.send_packet(b"\xf8\xff\xfe")
                    except Exception:
                        pass
                if self.tour is not None and not self.tour.done() and self.secondes_fondateur(r) > 0.8:
                    log.info("Le fondateur coupe la parole")
                    self.couper()
                for uid, pcm in r.check_silence():
                    if int(uid) == FONDATEUR:
                        await self.paroles.put(pcm)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("Boucle d'écoute")

    async def boucle_paroles(self):
        while True:
            pcm = await self.paroles.get()
            try:
                t = time.time()
                texte = await transcrire(pcm)
                log.info("Transcrit en %.1f s : %s", time.time() - t, texte)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Transcription")
                continue
            if texte and not HALLU.search(texte.strip()):
                try:
                    await self.traiter(texte)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    log.exception("Traitement de « %s »", texte)
            if not self.active:
                return                                   # la réunion vient de se terminer

    # --- qui répond
    def couper(self):
        if self.tour is not None and not self.tour.done():
            self.tour.cancel()
        for m in self.membres.values():
            m.taire()

    async def traiter(self, texte: str, ecrit: bool = False):
        if not self.active:
            return
        self.couper()
        if self.aparte is not None and not self.aparte.get("fondateur"):
            self.aparte["fondateur"] = True                # il est arrivé : l'aparté devient une réunion normale
            log.info("Le fondateur rejoint l'aparté")
        self.journal.append(("fondateur", texte))
        if not ecrit and self.oreille is not None:
            asyncio.create_task(self.oreille.ecrire(f"🎙️ **Fondateur** : {texte}"))
        n = norm(texte)
        cites = noms_cites(texte)
        pres = self.presents()
        cites_pres = [p for p in cites if p in pres]
        depart = (R_PARTEZ.search(n) or R_FIN.search(n)) and not R_PAS_DEPART.search(n)
        if cites_pres and (depart or R_GARDER.search(n)):
            if R_SAUF.search(n):                         # « tout le monde part sauf Nestor », « juste Nestor qui reste »
                partants = [p for p in pres if p not in cites_pres]
            else:                                        # « Talos et Argos, sortez »
                partants = cites_pres
            if partants:
                await self.renvoyer_groupe(partants)
            return
        if depart:
            await self.terminer()
            return
        partants = [p for p in cites if p in pres]
        if partants and R_PARS.search(n):
            for p in partants:
                await self.renvoyer(p)
            return
        absents = [p for p in cites if p not in pres]
        if absents and R_VIENS.search(n):
            await self.convoquer(absents, self.salon)
            if len(n.split()) <= 6:                     # « Talos, viens » : rien d'autre à répondre
                return
        pres = self.presents()
        if not pres:
            return
        mode = "cible"
        cibles = [p for p in cites if p in pres]
        if len(pres) > 1 and R_PRESENTER.search(n) and not cibles:
            autres = [p for p in pres if p != "default"]
            random.shuffle(autres)
            file, mode = (["default"] if "default" in pres else []) + autres, "presentation"
        elif len(pres) > 1 and R_DEBAT.search(n):
            file, mode = cibles[:1], "debat"                  # sinon, celui qui a le plus envie commence
        elif len(pres) > 1 and R_TOUR.search(n):
            autres = [p for p in pres if p != "default"]
            random.shuffle(autres)
            file = (["default"] if "default" in pres else []) + autres
            mode = "daily" if R_DAILY.search(n) else "tour"
        elif cibles:
            file = cibles
        elif len(pres) > 1 and R_VOUS.search(n):
            file, mode = [], "spontane"
        else:
            file, mode = [], "suite"
        self.tour = asyncio.create_task(self.faire_tour(file, mode, texte))

    # --- la discussion
    def contexte_de(self, profil: str) -> str:
        """Tout ce que cet agent sait, à lui : ses tâches, son travail récent, son carnet, ses pensées de la réunion."""
        e = self.esprits[profil]
        morceaux = []
        if self.contexte.get(profil):
            morceaux.append(self.contexte[profil])
        if self.memoires.get(profil):
            morceaux.append("Ce que tu as écrit toi-même ces derniers jours (ta mémoire de travail, à toi) :\n"
                            + self.memoires[profil])
        carnet = lire_carnet(profil)
        if carnet:
            morceaux.append("Ton carnet (tes pensées des dernières réunions, à toi) :\n" + carnet)
        if e.pensees:
            morceaux.append("Ce que tu as pensé sans le dire depuis le début de la réunion (personne d'autre ne le sait) :\n"
                            + "\n".join(f"- {t}" for t in e.pensees[-5:]))
        morceaux.append(f"Ton humeur du moment : {e.humeur}. Ne l'annonce pas : elle colore juste ta façon de parler.")
        if self.cartes:
            morceaux.append("Cartes de travail déjà lancées pendant cette réunion :\n" + "\n".join(f"- {c}" for c in self.cartes))
        return "\n\n".join(morceaux)

    async def generer(self, profil: str, mode: str, coupe: str | None = None) -> dict:
        a = AGENTS[profil]
        collegues = ", ".join(AGENTS[p]["nom"] for p in self.presents() if p != profil) or "aucun"
        profils = ", ".join(f"{AGENTS[p]['nom']} = {p}" for p in ORDRE)
        systeme = lire_ame(profil) + REGLES_VOCAL.format(collegues=collegues, profils=profils)
        ap = self.aparte
        if ap is not None and not ap.get("fondateur"):
            systeme += APARTE_REGLES.format(de=AGENTS[ap["de"]]["nom"], sujet=ap["sujet"],
                                            carte=f"\nCarte concernée : {ap['carte']}." if ap.get("carte") else "")
        lignes = [f"{'Le fondateur' if q == 'fondateur' else AGENTS[q]['nom']} : {t}" for q, t in self.journal[-30:]]
        if ap is not None and not self.journal:
            lignes = [f"(L'aparté commence. Sujet demandé par {AGENTS[ap['de']]['nom']} : {ap['sujet']})"]
        # les répliques des collègues depuis la dernière prise de parole du fondateur
        recentes = []
        for q, t in reversed(self.journal):
            if q == "fondateur":
                break
            if q != profil:
                recentes.append(t)
        miennes = [t for q, t in self.journal if q == profil][-2:]
        if mode == "daily" and not self.occupe.get(profil, True):
            mode = "daily_libre"
        avant = next((q for q, _ in reversed(self.journal) if q != profil), "fondateur")
        dernier = "ce que le fondateur vient de dire" if avant == "fondateur" else AGENTS[avant]["nom"]
        if mode == "aparte" and ap is not None and profil == ap["de"] and not any(q == profil for q, _ in self.journal):
            mode = "aparte_ouvrir"
        if mode == "conclure" and ap is not None and not ap.get("fondateur"):
            mode = "aparte_conclure"
        consigne = CONSIGNES.get(mode, "").replace("{dernier}", dernier)
        if coupe:
            consigne += COUPE.replace("{dernier}", AGENTS[coupe]["nom"])
        premiers = sorted({re.sub(r"\W+$", "", r.split()[0]).capitalize() for r in recentes + miennes if r.split()})
        if premiers:                                   # les tics des autres (et les tiens) ne deviennent pas des réflexes
            consigne += "Ne commence pas par " + ", ".join(f"« {m} »" for m in premiers) + \
                        ", et n'emprunte pas les expressions des collègues. "
        demande = "\n\n".join([self.contexte_de(profil), "La réunion jusqu'ici :\n" + "\n".join(lignes)]) + \
            f"\n\n{consigne}À toi, {a['nom']}."
        t = time.time()
        rep = {"dit": "", "pense": "", "fait": "", "pour_toi": ""}
        for essai in range(2):
            brut = await penser([{"role": "system", "content": systeme}, {"role": "user", "content": demande}],
                                num_predict=260, reglages=VIVANT)
            rep = lire_reponse(brut, a["nom"], mode)
            texte = rep["dit"]
            if not texte:
                demande += "\n\n(Réponds au format demandé : une ligne PENSE, puis une ligne DIT.)"
                continue
            if ANGLAIS.search(texte) and essai == 0:
                log.info("%s glissait de l'anglais (« %s »), nouvel essai", a["nom"], texte[:60])
                demande += "\n\n(Tout en français, sans un mot d'anglais.)"
                continue
            if META.search(texte):
                log.info("%s récitait ses consignes (« %s »), nouvel essai", a["nom"], texte[:60])
                demande += "\n\n(Dans DIT, seulement ce que tu dis à voix haute, sans parler de tes consignes.)"
                rep["dit"] = ""
                continue
            mien = premier_mot(texte) in {premier_mot(m) for m in miennes}
            if not trop_proche(texte, recentes) and not mien:
                break
            log.info("%s se répétait ou copiait (« %s »), nouvel essai", a["nom"], texte[:60])
            demande += ("\n\n(Ta première idée ressemblait trop à ce qui vient d'être dit, ou commençait comme ta "
                        "dernière réplique. Dis autre chose, à ta façon.)")
        log.info("%s (%.1f s, %s%s) : %s%s", a["nom"], time.time() - t, mode, ", coupe" if coupe else "", rep["dit"],
                 f"  [pense : {rep['pense']}]" if rep["pense"] else "")
        return rep

    async def preparer(self, profil: str, mode: str, coupe: str | None = None):
        return profil, mode, coupe, await self.generer(profil, mode, coupe)

    def designer(self, file: list[str], mode: str, phrase: str, auteur: str, ordre: list[str],
                 etat: dict) -> tuple[str, str, str | None] | None:
        """Qui parle maintenant. Chaque agent présent calcule son envie ; on donne la parole à qui en a le plus,
        sauf réponse obligée (on l'a nommé, c'est son tour de table). Peut-être qu'il coupera celui qui parle."""
        pres = self.presents()
        reglage = MODES.get(mode, MODES["suite"])
        if auteur != "fondateur":
            appele = relais_vers(phrase, auteur, pres)
            if appele and etat["relais"] < 4:
                etat["relais"] += 1
                if appele in file:
                    file.remove(appele)
                return appele, "reponse", None
        envies = {p: self.esprits[p].envie(phrase, auteur, pres, ordre) for p in pres if p != auteur and p not in file[:1]}
        if mode == "suite" and not ordre and self.dernier in envies:
            envies[self.dernier] += 0.8                     # on répond d'abord à celui qui vient de parler
        if mode == "aparte" and len(ordre) >= 2 and ordre[-2] in envies and "?" in phrase[-80:] and not noms_cites(phrase[-80:]):
            envies[ordre[-2]] += 1.5                         # « tu en penses quoi ? » : à celui à qui il répondait
        meilleur = max(envies, key=envies.get) if envies else None

        def coupe(p: str) -> str | None:
            if auteur == "fondateur" or len(phrase) < 90:
                return None
            e = self.esprits[p]
            return auteur if envies.get(p, 0) >= 2.5 and random.random() < e.impulsif * 0.7 else None

        if file:
            if (meilleur and auteur != "fondateur" and etat["reactions"] < reglage.get("reactions", 0)
                    and envies[meilleur] >= reglage["seuil"]):
                etat["reactions"] += 1
                self.esprits[meilleur].frustration = 0
                return meilleur, "reaction", coupe(meilleur)
            return file.pop(0), mode, None
        if meilleur is None:
            return None
        premier = not ordre                            # personne n'a encore répondu au fondateur : quelqu'un doit
        if not premier:
            if question_au_fondateur(phrase, auteur) and not self.sans_fondateur():
                return None
            if etat["libres"] >= reglage["budget"] or envies[meilleur] < reglage["seuil"]:
                chef = etat.get("chef") or "default"
                if mode in ("debat", "aparte") and not etat["conclu"] and chef in pres and auteur != chef:
                    etat["conclu"] = True
                    return chef, "conclure", None
                return None
            etat["libres"] += 1
        for p, e in envies.items():                     # ceux qui avaient envie et n'ont pas eu la parole
            if p != meilleur and e >= reglage["seuil"]:
                self.esprits[p].frustration = min(1.2, self.esprits[p].frustration + 0.35)
        self.esprits[meilleur].frustration = 0
        return meilleur, (mode if premier else "libre"), coupe(meilleur)

    async def faire_tour(self, file: list[str], mode: str, texte_fondateur: str, chef: str | None = None):
        """La discussion qui suit une prise de parole du fondateur. Pendant qu'un agent parle, le suivant prépare
        sa réplique ; s'il est impulsif et que ça le touche, il coupe ; un autre glisse parfois un « hm »."""
        file = list(file)
        etat = {"relais": 0, "reactions": 0, "libres": 0, "conclu": False, "chef": chef}
        ordre: list[str] = []
        parole: asyncio.Task | None = None             # la réplique qu'on entend en ce moment
        locuteur, debut_parole, mots = None, 0.0, 0
        vides = 0
        choix = self.designer(file, mode, texte_fondateur, "fondateur" if chef is None else "sujet", ordre, etat)
        attente = asyncio.create_task(self.preparer(*choix)) if choix else None
        try:
            while attente is not None:
                profil, m_mode, coupe, rep = await attente
                attente = None
                phrase = rep["dit"]
                if parole is not None and not parole.done():
                    if coupe == locuteur and phrase:
                        reste = 2.5 - (time.monotonic() - debut_parole)
                        if reste > 0:
                            await asyncio.sleep(reste)
                        if not parole.done():
                            self.membres[locuteur].taire()
                            self.tronquer(locuteur, time.monotonic() - debut_parole, mots)
                            log.info("%s coupe la parole à %s", AGENTS[profil]["nom"], AGENTS[locuteur]["nom"])
                    await parole
                    await asyncio.sleep(random.uniform(0.1, 0.45))     # le petit blanc entre deux personnes
                if not phrase or not self.membres[profil].present():
                    vides += 1
                    if vides >= 3:
                        break
                    choix = self.designer(file, mode, self.journal[-1][1], self.journal[-1][0], ordre, etat) \
                        if self.journal else None
                    if choix:
                        attente = asyncio.create_task(self.preparer(*choix))
                    continue
                e = self.esprits[profil]
                e.paroles += 1
                if rep["pense"]:
                    e.pensees.append(rep["pense"])
                self.journal.append((profil, phrase))
                self.dernier = profil
                ordre.append(profil)
                locuteur, debut_parole, mots = profil, time.monotonic(), len(phrase.split())
                m = self.membres[profil]
                parole = asyncio.create_task(self.dire_vraiment(m, phrase))
                if rep["fait"] or rep["pour_toi"]:
                    asyncio.create_task(self.agir(profil, rep))
                self.petit_bruit(profil, mots)
                choix = self.designer(file, mode, phrase, profil, ordre, etat)   # le suivant réfléchit déjà
                if choix:
                    attente = asyncio.create_task(self.preparer(*choix))
            if parole is not None:
                await parole
        except asyncio.CancelledError:
            if attente is not None:
                attente.cancel()
            for m in self.membres.values():
                m.taire()
            raise

    async def dire_vraiment(self, m: Membre, phrase: str):
        await asyncio.gather(m.ecrire(phrase), m.parler(phrase))

    def tronquer(self, profil: str, ecoule: float, mots: int):
        """Celui qu'on a coupé n'a pas fini sa phrase : le journal garde ce qu'on a vraiment entendu."""
        for i in range(len(self.journal) - 1, -1, -1):
            q, t = self.journal[i]
            if q == profil:
                garde = max(3, int(len(t.split()) * min(1.0, ecoule / max(2.0, mots / 2.6))))
                if garde < len(t.split()):
                    self.journal[i] = (q, " ".join(t.split()[:garde]) + "… (coupé)")
                return

    def petit_bruit(self, locuteur: str, mots: int):
        """Pendant qu'un collègue parle un moment, quelqu'un d'autre fait « hm » ou « ah ouais ? » (sa propre voix)."""
        if mots < 14 or random.random() > 0.35:
            return
        ecoutants = [p for p in self.presents() if p != locuteur and not (self.membres[p].vc and self.membres[p].vc.is_playing())]
        if not ecoutants:
            return
        p = random.choice(ecoutants)
        bruit = random.choice(self.esprits[p].reactions)

        async def plus_tard():
            await asyncio.sleep(random.uniform(0.35, 0.6) * mots / 2.6)
            m = self.membres[p]
            if self.membres[locuteur].vc is not None and self.membres[locuteur].vc.is_playing() and m.present():
                await m.parler(bruit)
        asyncio.create_task(plus_tard())

    async def agir(self, profil: str, rep: dict):
        """Les lignes FAIT et POUR_TOI : une vraie carte Hermes qui démarre, ou une demande claire au fondateur."""
        m, nom = self.membres[profil], AGENTS[profil]["nom"]
        pour_toi = rep["pour_toi"]
        if (pour_toi and not VIDE.match(pour_toi) and len(pour_toi) > 12
                and not any(semblable(pour_toi, t) for _, t in self.demandes)):
            self.demandes.append((profil, pour_toi))
            await m.ecrire(f"📌 **Pour toi** ({nom}) : {pour_toi}")
        fait = rep["fait"]
        e = self.esprits[profil]
        if not fait or VIDE.match(fait) or e.cartes >= 1 or len(self.cartes) >= 5:
            return
        morceaux = [x.strip() for x in fait.split("|")]
        if len(morceaux) < 2:
            morceaux = [profil, fait[:60], fait]
        qui = morceaux[0]
        cible = next((p for p in ORDRE if norm(qui).strip() == p), None) or (noms_cites(qui)[:1] or [profil])[0]
        titre = re.sub(r"\s+", " ", morceaux[1] if len(morceaux) > 2 else morceaux[-1])[:80].strip(" .")
        consigne = morceaux[-1]
        deja = [c for c in self.lancees if c[0] == cible]
        if len(consigne) < 15 or not titre or len(deja) >= 2 or any(semblable(titre, t) for _, t in self.lancees):
            return
        e.cartes += 1
        self.lancees.append((cible, titre))
        fondateur = [t for q, t in self.journal if q == "fondateur"][-2:]
        extrait = "\n".join(f"{'Fondateur' if q == 'fondateur' else AGENTS[q]['nom']} : {t}" for q, t in self.journal[-8:])
        corps = (f"Carte lancée par {nom} pendant la réunion vocale du {datetime.datetime.fromtimestamp(self.debut):%d/%m à %H:%M}.\n\n"
                 f"Ce qu'il faut faire : {consigne}\n\n"
                 f"Ce que le fondateur a dit juste avant :\n" + "\n".join(f"« {t} »" for t in fondateur) + "\n\n"
                 f"Extrait de la réunion :\n{extrait}\n\n"
                 "Livre un résultat concret (un fichier dans le bureau, une réponse vérifiée), puis poste un résumé de "
                 "deux ou trois lignes dans #réunion. Si quelque chose bloque, essaie d'abord un autre chemin ou le "
                 "collègue dont c'est le métier ; si ça dépend vraiment du fondateur, dis-lui exactement quoi faire.")
        cle = f"reunion-{int(self.debut)}-{cible}-{norm(titre).replace(' ', '')[:40]}"
        try:
            ok, ident = await asyncio.to_thread(lancer_carte, cible, profil, titre, corps, cle)
        except Exception as err:
            ok, ident = False, str(err)
        if ok:
            ligne = f"{titre} ({AGENTS[cible]['nom']}, carte {ident})"
            self.cartes.append(ligne)
            log.info("Carte lancée par %s : %s", nom, ligne)
            await m.ecrire(f"🛠️ Carte lancée pour **{AGENTS[cible]['nom']}** : {titre} (`{ident}`)")
        else:
            e.cartes -= 1
            self.lancees.remove((cible, titre))
            log.warning("Carte de %s refusée par Hermes : %s", nom, ident)

    async def dire(self, profil: str, texte: str):
        """Une phrase toute faite, sans passer par le modèle."""
        m = self.membres[profil]
        if not m.present():
            return
        self.journal.append((profil, texte))
        await asyncio.gather(m.ecrire(texte), m.parler(texte))

    # --- contexte écrit : tâches et derniers messages
    async def charger_contexte(self):
        try:
            taches = await asyncio.to_thread(lire_taches)
        except Exception as e:
            log.warning("Tâches illisibles : %s", e)
            taches = []
        try:
            msgs = await asyncio.to_thread(o.appel, "GET", f"/channels/{SALON_REUNION}/messages?limit=8", o.token("default"))
        except Exception as e:
            log.warning("#réunion illisible : %s", e)
            msgs = []
        noms = {i: AGENTS[p]["nom"] for p, i in BOTS.items()}
        recents = []
        for m in reversed(msgs or []):
            if not m.get("content") or m["content"].startswith("⚠") or "Hermes is" in m["content"]:
                continue
            auteur = int(m["author"]["id"])
            qui = noms.get(auteur) or ("Le fondateur" if auteur == FONDATEUR else m["author"]["username"])
            recents.append(f"- {qui} : " + re.sub(r"\s+", " ", m["content"])[:220])
        il_y_a_3_jours = time.time() - 3 * 86400
        for p in ORDRE:
            miennes = [t for t in taches if t.get("assignee") == p]
            en_cours = [f"- {t.get('title')} ({t.get('status')}{pourquoi_bloquee(t)})" for t in miennes
                        if t.get("status") not in ("done", "archived")]
            finies = [f"- {t.get('title')}" for t in miennes
                      if t.get("status") == "done" and (t.get("completed_at") or 0) >= il_y_a_3_jours]
            morceaux = ["Contexte écrit (ce qui est réellement dans le Lab, pas ce qui est dit en réunion) :",
                        "Tes tâches en cours :\n" + ("\n".join(en_cours[:6]) or "- aucune"),
                        "Tes tâches finies ces trois derniers jours :\n" + ("\n".join(finies[:6]) or "- aucune")]
            if recents:
                morceaux.append("Derniers messages de #réunion :\n" + "\n".join(recents))
            self.contexte[p] = "\n".join(morceaux)
            self.occupe[p] = bool(en_cours or finies)
        for p in ORDRE:
            self.memoires[p] = await asyncio.to_thread(travail_recent, p)
        log.info("Contexte chargé (%d tâches, mémoire de travail : %s)", len(taches),
                 ", ".join(AGENTS[p]["nom"] for p in ORDRE if self.memoires.get(p)) or "aucune")


def pourquoi_bloquee(t: dict) -> str:
    if t.get("status") != "blocked":
        return ""
    err = t.get("last_failure_error") or ""
    if re.search(r"control-pipe|managed_worker|Gateway connection|owner silent|timed out|exit code", err, re.I):
        return " : elle a planté à cause d'une panne de la machine, pas de ton travail ; le Gardien la relance"
    err = re.sub(r"\s+", " ", err)[:140]
    return f" : {err}" if err else " : en attente d'une réponse"


def lire_taches() -> list[dict]:
    env = dict(os.environ, USERDOMAIN=os.environ.get("COMPUTERNAME", ""))
    r = subprocess.run([str(o.HERMES), "kanban", "list", "--json"], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    debut = r.stdout.find("[")
    return json.loads(r.stdout[debut:]) if debut >= 0 else []


async def compte_rendu(journal: list[tuple[str, str]], debut: float, cartes: list[str], demandes: list[tuple[str, str]],
                      aparte: dict | None = None):
    date = datetime.datetime.fromtimestamp(debut)
    quoi = "de l'aparté" if aparte else "de la réunion vocale"
    lignes = [f"{'Fondateur' if q == 'fondateur' else AGENTS[q]['nom']} : {t}" for q, t in journal]
    dossier = BUREAU / "reunions"
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / f"{date:%Y-%m-%d-%H%M}{'-aparte' if aparte else ''}.md"
    entete = (f"# Aparté du {date:%d/%m/%Y à %H:%M}\n\nDemandé par {AGENTS[aparte['de']]['nom']} : {aparte['sujet']}\n\n"
              if aparte else f"# Réunion vocale du {date:%d/%m/%Y à %H:%M}\n\n")
    fichier.write_text(entete + "\n\n".join(lignes) + "\n", encoding="utf-8")
    consigne = CR_CONSIGNE if not aparte else CR_APARTE.replace("{sujet}", aparte["sujet"])
    try:
        brut = await penser([{"role": "system", "content": lire_ame("redacteur")},
                             {"role": "user", "content": consigne + "\n".join(lignes)}], num_predict=900)
    except Exception:
        log.exception("Compte rendu")
        return
    cr = re.sub(r"<think>.*?</think>", "", brut, flags=re.S)
    cr = re.sub(r"[⺀-鿿가-힯぀-ヿ＀-￯]+", "", cr).strip()
    actions = bool(re.search(r"ACTIONS\s*:\s*oui", cr, re.IGNORECASE))
    cr = re.sub(r"^.*ACTIONS\s*:\s*(oui|non).*$\n?", "", cr, flags=re.IGNORECASE | re.MULTILINE).strip()
    titre = (f"🗣️ **Aparté du {date:%d/%m à %H:%M}** ({', '.join(AGENTS[p]['nom'] for p in ORDRE if any(q == p for q, _ in journal))}) : "
             f"{aparte['sujet']}" if aparte else f"📝 **Compte rendu de la réunion vocale du {date:%d/%m à %H:%M}**")
    message = f"{titre}\n\n{cr}"
    if cartes:
        message += "\n\n**Déjà lancé pendant la réunion** (cartes en cours, ne pas les refaire)\n" + \
                   "\n".join(f"- {c}" for c in cartes)
    if demandes:
        message += "\n\n**📌 À faire par le fondateur**\n" + \
                   "\n".join(f"- {t} _({AGENTS[p]['nom']})_" for p, t in demandes)
    message += f"\n\n_Transcription complète : `reunions\\{fichier.name}` dans le bureau._"
    if actions and not aparte:
        message += (f"\n\n<@{BOTS['default']}> à toi : transforme les actions décidées par le fondateur en tâches"
                    + (", sauf celles déjà lancées pendant la réunion." if cartes else "."))
    morceaux, courant = [], ""
    for paragraphe in message.split("\n\n"):
        if len(courant) + len(paragraphe) + 2 > 1900:
            morceaux.append(courant)
            courant = ""
        courant += ("\n\n" if courant else "") + paragraphe[:1900]
    morceaux.append(courant)
    for m in morceaux:
        await asyncio.to_thread(o.poster, o.token("redacteur"), SALON_REUNION, m)
    log.info("Compte rendu %s posté dans #réunion (actions : %s)", quoi, actions)


CARNET_CONSIGNE = """La réunion vocale ci-dessous est finie. Écris une note dans ton carnet, à la première personne, avec ta façon de parler : trois phrases au plus (quatre-vingts mots au plus) sur ce que tu retiens, ce que tu en penses vraiment (y compris de tes collègues), et ce que tu as envie de pousser ensuite. N'invente aucun fait : seulement ce qui a été dit.
Réponds directement par la note elle-même : pas de plan, pas de brouillon, pas de liste, pas de titre, et ne parle ni de cette consigne ni du fichier.

Transcription :
"""

BROUILLON = re.compile(r"(trois phrases|quatre-vingts mots|premi[eè]re personne|note de r[ée]union|points notables|\br[ée]dige\b"
                       r"|j'[ée]cris (la|une|ma) note|carnets?\\|\.md\b|voil[aà],? c'est bon|ma fa[cç]on de parler|consigne"
                       r"|^\s*[-*•] )", re.I | re.M)


async def note_de_carnet(profil: str, lignes: str, pensees: list[str] | None = None) -> str:
    """La note d'un agent sur une réunion ; vide si le modèle ne rend qu'un brouillon."""
    demande = CARNET_CONSIGNE + lignes
    if pensees:
        demande += ("\n\nCe que tu as pensé pendant la réunion sans le dire (à toi seul) :\n"
                    + "\n".join(f"- {t}" for t in pensees[-8:]))
    for essai in range(2):
        brut = await penser([{"role": "system", "content": lire_ame(profil)}, {"role": "user", "content": demande}],
                            num_predict=260, reglages=VIVANT)
        note = re.sub(r"<think>.*?</think>", "", brut, flags=re.S)
        note = re.sub(r"[⺀-鿿가-힯぀-ヿ＀-￯]+", "", note)
        note = re.sub(r"\w*[Ѐ-ӿ]\w*", _latin, note)
        note = re.sub(r"\s+", " ", note).strip()
        if note and not re.search(r"[.!?…»]$", note):            # coupée en pleine phrase : on s'arrête à la dernière
            fins = [m.end() for m in re.finditer(r"[.!?…»](?=\s|$)", note)]
            note = note[:fins[-1]] if fins else ""
        if note and not BROUILLON.search(note):
            return note
        log.info("Carnet de %s : brouillon au lieu d'une note (« %s »)", AGENTS[profil]["nom"], note[:60])
        demande += "\n\n(Écris directement la note finale, comme dans un vrai carnet : rien d'autre.)"
    return ""


def ajouter_au_carnet(profil: str, titre: str, note: str):
    """Ajoute une note (ou remplace celle qui porte le même titre) ; garde les 12 dernières."""
    dossier = BUREAU / "carnets"
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / f"{profil}.md"
    ancien = fichier.read_text(encoding="utf-8") if fichier.exists() else f"# Carnet : {AGENTS[profil]['nom']}\n"
    entrees = re.split(r"(?=^## )", ancien, flags=re.M)
    tete = entrees[0]
    notes = [e for e in entrees[1:] if not e.startswith(f"## {titre}\n")][-11:]
    notes.append(f"## {titre}\n\n{note}\n\n")
    fichier.write_text(tete.rstrip() + "\n\n" + "".join(notes), encoding="utf-8")


async def ecrire_carnets(journal: list[tuple[str, str]], debut: float, pensees: dict[str, list[str]],
                         aparte: dict | None = None):
    """Chaque agent qui a parlé garde une trace à lui de la réunion : ses pensées, pas un compte rendu."""
    titre = f"{'Aparté' if aparte else 'Réunion'} du {datetime.datetime.fromtimestamp(debut):%d/%m/%Y à %H:%M}"
    lignes = "\n".join(f"{'Fondateur' if q == 'fondateur' else AGENTS[q]['nom']} : {t}" for q, t in journal)
    for profil in [p for p in ORDRE if any(q == p for q, _ in journal)]:
        try:
            note = await note_de_carnet(profil, lignes, pensees.get(profil))
        except Exception:
            log.exception("Carnet de %s", AGENTS[profil]["nom"])
            continue
        if note:
            ajouter_au_carnet(profil, titre, note)
    log.info("Carnets écrits")


async def apres_reunion(journal: list[tuple[str, str]], debut: float, pensees: dict[str, list[str]],
                        cartes: list[str], demandes: list[tuple[str, str]], aparte: dict | None = None):
    await compte_rendu(journal, debut, cartes, demandes, aparte)
    await ecrire_carnets(journal, debut, pensees, aparte)


# ---------------------------------------------------------------- Discord : ce que Nestor guette
salle: Reunion  # créée dans principal()


def salon_vocal_du_fondateur(guild: discord.Guild):
    for salon in list(guild.voice_channels) + list(guild.stage_channels):
        if FONDATEUR in salon.voice_states:
            return salon
    return None


def brancher_evenements(c: discord.Client):
    @c.event
    async def on_ready():
        log.info("Salle de réunion prête (guetteur : %s)", c.user)
        salle.lancer_boucle_apartes()

    @c.event
    async def on_message(m: discord.Message):
        if m.author.id != FONDATEUR or m.guild is None or m.guild.id != GUILD:
            return
        if salle.active and m.channel.id == salle.salon:       # tapé dans le chat du salon vocal
            if m.content.strip():
                await salle.traiter(m.content.strip(), ecrit=True)
            return
        vocal = salon_vocal_du_fondateur(m.guild)
        if vocal is None:
            return                                               # pas en vocal : on reste à l'écrit
        texte = m.content or ""
        if m.mention_everyone:
            profils = list(ORDRE)
        else:
            cibles = [p for p, i in BOTS.items() if i in m.raw_mentions]
            cibles += [p for p in noms_cites(texte) if p not in cibles]
            if not cibles or not R_VOCAL_ECRIT.search(norm(texte)):
                return
            profils = cibles
        try:
            await m.add_reaction("🎙️")
        except Exception:
            pass
        reste = re.sub(r"<@[!&]?\d+>|@everyone|@here", "", texte).strip()
        await salle.convoquer(profils, vocal.id, ecrit=reste if len(reste.split()) >= 4 else None)

    @c.event
    async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if not salle.active:
            accueil = CONF.get("accueil_auto")
            if (accueil and member.id == FONDATEUR and after.channel is not None and ETAT.get("vocal")
                    and after.channel.id == int(ETAT["vocal"]) and (before.channel is None or before.channel.id != after.channel.id)):
                await salle.convoquer([accueil], after.channel.id)
            return
        touche = {getattr(before.channel, "id", None), getattr(after.channel, "id", None)}
        if salle.salon in touche and salle.recepteur is not None:
            salle.recepteur.refresh_credentials("membership change")   # chaque arrivée change la clé de chiffrement
        if member.id == FONDATEUR:
            if after.channel is None:
                salle.programmer_fin()
            elif after.channel.id != salle.salon:
                salle.annuler_fin()
                await salle.demenager(after.channel.id)
            else:
                salle.annuler_fin()
        elif member.id in BOTS.values() and after.channel is None and before.channel is not None:
            await salle.assurer_oreille()                 # un agent a été sorti du vocal


async def principal():
    global salle
    salle = Reunion()
    while True:
        try:
            await salle.membres["default"].connecter()
            await salle.membres["default"].tache          # rend la main si la connexion s'arrête
        except Exception:
            log.exception("Connexion du guetteur")
        ancien = salle.membres["default"].client
        if ancien is not None:
            try:
                await ancien.close()
            except Exception:
                pass
        salle.membres["default"].client = None
        await asyncio.sleep(30)


def instance_unique() -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 47391))
    except OSError:
        sys.exit("La Salle de réunion tourne déjà.")
    return s


if __name__ == "__main__":
    verrou = instance_unique()
    journalisation()
    log.info("Démarrage (modèle %s, ffmpeg %s)", MODELE, FFMPEG)
    asyncio.run(principal())
