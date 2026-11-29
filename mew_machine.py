#!/usr/bin/env python3
"""
Mew Machine - a small kiosk program that adds a Mew to a Game Boy save
(Pokemon Red/Blue/Yellow and Gold/Silver/Crystal, English versions).

How it works
  1. Reads the save from the cartridge using YOUR reader's command line tool
  2. Backs up the original save (save_backups folder)
  3. Adds Mew to the party and fixes the save checksum
  4. Writes the save back to the cartridge and reads it again to verify
     (if verification fails it automatically puts the original save back)

Run modes
  python mew_machine.py                 -> kiosk window (GUI)
  python mew_machine.py --dryrun        -> read the cartridge + run checks, write nothing
  python mew_machine.py --nogui         -> same job, in the terminal
  python mew_machine.py --file my.sav   -> edit a save FILE only (no hardware)
  python mew_machine.py --selftest      -> run built-in checks

Screen controls
  START (or Enter)   run the job
  F11 / Esc          toggle / leave full screen

Background art: put your picture next to this program and name it
background.png (or background.gif). Install Pillow (pip install pillow) to also
use background.jpg and get an exact fit to any screen size.

Music: an original chiptune loops while the window is open. To use your own,
put a WAV file next to this program and name it music.wav. Set music = false
under [kiosk] in mew_machine.ini to turn sound off.

Only the standard library is required. Turn it into an exe with:
  pip install pyinstaller pillow
  pyinstaller --onefile --windowed mew_machine.py
To build your art into the exe, add:  --add-data "background.png:."
For your own music, also add:         --add-data "music.wav:."
"""
import argparse
import array
import base64
import configparser
import io
import math
import queue
import random
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from datetime import datetime
from pathlib import Path

APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "mew_machine.ini"
BACKUP_DIR = APP_DIR / "save_backups"
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))  # files built into the exe
BACKGROUND_NAMES = ("background.png", "background.jpg", "background.jpeg", "background.gif")
TOOL_PAUSE = 2        # seconds to let the reader settle after each command
NO_DEVICE_TRIES = 4   # how many times to try when the reader says "no device found"
NO_DEVICE_WAIT = 3    # seconds between those tries
VERIFY_DELAY = 4      # seconds to let the reader come back before the final check
RESET_AFTER = 15      # seconds the result stays up before the start screen returns
SRAM = 0x8000  # size of the real save data; readers may append extra clock bytes after this

DEFAULT_INI = """\
[device]
; Commands this program runs to talk to your cartridge reader. {sav} is
; replaced by a file path. These defaults drive FlashGBX, which supports
; GBxCart RW, GBFlash, Joey Jr and Game Bub readers. Install it with:
;   pip install FlashGBX
; Leave BOTH commands empty for manual mode (you pick a save file you already
; dumped, and a new edited file is created).
read_command = python -m FlashGBX --cli --mode dmg --action backup-save {sav}
write_command = python -m FlashGBX --cli --mode dmg --action restore-save {sav}
; Text typed into the write command if it stops to ask a question (for example: y).
; Leave empty if it doesn't ask anything.
write_input =

[pokemon]
; Original trainer name (letters/numbers, max 10) and ID number (0-65535).
; Defaults match the Gen 1 Virtual Console event Mew (OT GF, ID 22796), the
; one PKHeX and Pokemon Bank/Transporter recognize. Older cartridge-era event
; Mews had other OT/IDs and fixed DVs that PKHeX doesn't have on file.
; Set ot_id = random to give every Mew a different ID (PKHeX won't recognize those).
ot_name = GF
ot_id = 22796

[kiosk]
start_fullscreen = true
music = true
"""

# ----------------------------------------------------------------------------
# The Pokemon to hand out: modeled on the Generation I Virtual Console event Mew
# (Level 5, knows only Pound, all DVs 15, OT GF / ID 22796). In Gen 2 a Gen 1 Mew carries a
# Bitter Berry (catch rate 45 turns into one on trade), so Gen 2 saves get that too.
# ----------------------------------------------------------------------------
MOVES = {  # name: (move id, base PP) - ids are the same in Gen 1 and Gen 2
    "POUND": (1, 35),
    "MEGA PUNCH": (5, 20),
    "PSYCHIC": (94, 10),
    "METRONOME": (118, 10),
    "TRANSFORM": (144, 10),
}

MEW = {
    "name": "MEW",
    "dex": 151,
    "gen1_index": 0x15,   # Gen 1 uses its own internal species numbers
    "gen2_index": 151,
    "base": {"hp": 100, "atk": 100, "def": 100, "spd": 100, "spa": 100, "spdef": 100},
    "type_id": 0x18,      # Psychic (Gen 1 type numbering)
    "catch_rate": 45,
    "level": 5,
    "moves": ["POUND"],
    "friendship": 70,
    "gen2_held_item": 0x53,  # Bitter Berry
}


class KioskError(Exception):
    """An error whose message is safe to show on the kiosk screen."""


class ReaderNotFound(KioskError):
    """The reader program couldn't see the cartridge reader."""


# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------
def encode_text(text, length=11):
    """Game Boy Pokemon text encoding (A-Z, 0-9, space), padded to `length`."""
    out = []
    for ch in text.upper()[: length - 1]:
        if "A" <= ch <= "Z":
            out.append(0x80 + ord(ch) - 65)
        elif "0" <= ch <= "9":
            out.append(0xF6 + ord(ch) - 48)
        else:
            out.append(0x7F)
    out.append(0x50)  # terminator
    return bytes(out + [0x00] * (length - len(out)))


def exp_medium_slow(level):
    return max(0, (6 * level ** 3) // 5 - 15 * level ** 2 + 100 * level - 140)


def calc_stat(base, level, is_hp, dv=15):
    """Stat with the given DV and zero stat experience (same formula in Gen 1 and 2)."""
    v = ((base + dv) * 2) * level // 100
    return v + level + 10 if is_hp else v + 5


def be16(n):
    return int(n).to_bytes(2, "big")


# ----------------------------------------------------------------------------
# Building the Pokemon data
# ----------------------------------------------------------------------------
def build_gen1(ev, ot_id):
    lvl, b = ev["level"], ev["base"]
    hp = calc_stat(b["hp"], lvl, True)
    m = bytearray(44)
    m[0] = ev["gen1_index"]
    m[1:3] = be16(hp)
    m[3] = lvl
    m[5] = m[6] = ev["type_id"]
    m[7] = ev["catch_rate"]
    for i, mv in enumerate(ev["moves"][:4]):
        m[8 + i] = MOVES[mv][0]
        m[29 + i] = MOVES[mv][1]
    m[12:14] = be16(ot_id)
    m[14:17] = exp_medium_slow(lvl).to_bytes(3, "big")
    m[27] = m[28] = 0xFF  # perfect DVs
    m[33] = lvl
    m[34:36] = be16(hp)
    m[36:38] = be16(calc_stat(b["atk"], lvl, False))
    m[38:40] = be16(calc_stat(b["def"], lvl, False))
    m[40:42] = be16(calc_stat(b["spd"], lvl, False))
    m[42:44] = be16(calc_stat(b["spa"], lvl, False))  # Gen 1 has one "Special"
    return bytes(m)


def build_gen2(ev, ot_id):
    lvl, b = ev["level"], ev["base"]
    hp = calc_stat(b["hp"], lvl, True)
    m = bytearray(48)
    m[0] = ev["gen2_index"]
    m[1] = ev.get("gen2_held_item", 0)
    for i, mv in enumerate(ev["moves"][:4]):
        m[2 + i] = MOVES[mv][0]
        m[23 + i] = MOVES[mv][1]
    m[6:8] = be16(ot_id)
    m[8:11] = exp_medium_slow(lvl).to_bytes(3, "big")
    m[21] = m[22] = 0xFF  # perfect DVs
    m[27] = ev["friendship"]
    m[31] = lvl
    m[34:36] = be16(hp)
    m[36:38] = be16(hp)
    m[38:40] = be16(calc_stat(b["atk"], lvl, False))
    m[40:42] = be16(calc_stat(b["def"], lvl, False))
    m[42:44] = be16(calc_stat(b["spd"], lvl, False))
    m[44:46] = be16(calc_stat(b["spa"], lvl, False))
    m[46:48] = be16(calc_stat(b["spdef"], lvl, False))
    return bytes(m)


# ----------------------------------------------------------------------------
# Save layouts and checksums
# ----------------------------------------------------------------------------
G1_PARTY = 0x2F2C
G1_CHK = 0x3523
G2 = {
    "Gold/Silver": {"start": 0x2009, "end": 0x2D68, "chk": 0x2D69, "party": 0x288A},
    "Crystal": {"start": 0x2009, "end": 0x2B82, "chk": 0x2D0D, "party": 0x2865},
}


def g1_checksum(d):
    return (~sum(d[0x2598:G1_CHK])) & 0xFF


def g2_checksum(d, layout):
    return sum(d[layout["start"]: layout["end"] + 1]) & 0xFFFF


def party_offset(kind):
    return G1_PARTY if kind == "Red/Blue/Yellow" else G2[kind]["party"]


def party_ok(d, off):
    n = d[off]
    return n <= 6 and d[off + 1 + n] == 0xFF


def detect(d):
    """Return 'Red/Blue/Yellow', 'Gold/Silver' or 'Crystal'. Refuses if unsure."""
    if len(d) < SRAM or len(d) > SRAM + 0x100:
        raise KioskError("This doesn't look like a Game Boy save file (unexpected size).")
    found = []
    if d[G1_CHK] == g1_checksum(d) and party_ok(d, G1_PARTY):
        found.append("Red/Blue/Yellow")
    for name, L in G2.items():
        stored = int.from_bytes(d[L["chk"]: L["chk"] + 2], "little")
        if stored == g2_checksum(d, L) and party_ok(d, L["party"]):
            found.append(name)
    if len(found) != 1:
        raise KioskError(
            "I couldn't recognize this save, so I haven't changed anything.\n"
            "(Supported: English Red/Blue/Yellow and Gold/Silver/Crystal with a valid save.)"
        )
    return found[0]


def inject(d, ev, ot_name, ot_id):
    """Add the Pokemon to the party of save `d` (bytearray, edited in place)."""
    kind = detect(d)
    if kind == "Red/Blue/Yellow":
        p, size, mon = G1_PARTY, 44, build_gen1(ev, ot_id)
        structs, names = p + 8, p + 8 + 6 * 44
        species = ev["gen1_index"]
    else:
        p, size, mon = G2[kind]["party"], 48, build_gen2(ev, ot_id)
        structs, names = p + 8, p + 8 + 6 * 48
        species = ev["gen2_index"]
    nicks = names + 66

    n = d[p]
    if n >= 6:
        raise KioskError("Your party is full! Deposit a Pokémon in the PC, then try again.")
    d[p] = n + 1
    d[p + 1 + n] = species
    d[p + 2 + n] = 0xFF
    d[structs + n * size: structs + (n + 1) * size] = mon
    d[names + n * 11: names + (n + 1) * 11] = encode_text(ot_name)
    d[nicks + n * 11: nicks + (n + 1) * 11] = encode_text(ev["name"])

    if kind == "Red/Blue/Yellow":
        i, bit = (ev["dex"] - 1) // 8, (ev["dex"] - 1) % 8
        d[0x25A3 + i] |= 1 << bit  # Pokedex: owned
        d[0x25B6 + i] |= 1 << bit  # Pokedex: seen
        d[G1_CHK] = g1_checksum(d)
    else:
        L = G2[kind]
        d[L["chk"]: L["chk"] + 2] = g2_checksum(d, L).to_bytes(2, "little")
    return kind


# ----------------------------------------------------------------------------
# Talking to the cartridge reader + the full job
# ----------------------------------------------------------------------------
def run_tool(template, sav_path, log, answer=""):
    parts = [p.replace("{sav}", str(sav_path)) for p in shlex.split(template)]
    log("Running: " + " ".join(parts))
    # Never leave the tool waiting on a keyboard that nobody is using.
    stdin_args = {"input": answer + "\n"} if answer else {"stdin": subprocess.DEVNULL}
    for attempt in range(1, NO_DEVICE_TRIES + 1):
        try:
            r = subprocess.run(parts, capture_output=True, text=True, timeout=300,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **stdin_args)
        except FileNotFoundError:
            raise KioskError("I couldn't start the reader program. Check the commands in mew_machine.ini.")
        except subprocess.TimeoutExpired:
            raise KioskError("The cartridge reader took too long. Is the cartridge inserted properly?")
        text = ((r.stdout or "") + (r.stderr or "")).lower()
        no_device = r.returncode != 0 and "no device found" in text
        if no_device and attempt < NO_DEVICE_TRIES:
            # Nothing was done to the cartridge yet, so waiting and retrying is safe. The reader
            # often needs a moment to reappear after the previous command.
            log("Reader not found yet - waiting a moment and trying again...")
            time.sleep(NO_DEVICE_WAIT)
            continue
        break
    if r.returncode != 0:
        if no_device:
            raise ReaderNotFound("I can't find the cartridge reader. Check the USB cable, make sure the cartridge "
                             "is in, and close any other program using the reader (like the FlashGBX window).")
        tail = (r.stderr or r.stdout or "").strip()[-300:]
        raise KioskError("The cartridge reader reported a problem.\n" + tail)
    time.sleep(TOOL_PAUSE)  # let the reader settle before the next command


def read_config():
    cfg = configparser.ConfigParser()
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(DEFAULT_INI, encoding="utf-8")
    cfg.read(CONFIG_PATH, encoding="utf-8")
    return cfg


def parse_ot_id(text):
    """A number 0-65535, or None meaning 'pick a random one for each Mew'."""
    text = text.strip().lower()
    return None if text == "random" else int(text) & 0xFFFF


def resolve_ot_id(st):
    return st["ot_id"] if st["ot_id"] is not None else random.randrange(65536)


def settings(cfg):
    return {
        "read": cfg.get("device", "read_command", fallback="").strip(),
        "write": cfg.get("device", "write_command", fallback="").strip(),
        "write_input": cfg.get("device", "write_input", fallback="").strip(),
        "ot_name": cfg.get("pokemon", "ot_name", fallback="KIOSK"),
        "ot_id": parse_ot_id(cfg.get("pokemon", "ot_id", fallback="22796")),
        # A new key name, so older ini files (fullscreen = false) still open full screen.
        "fullscreen": cfg.getboolean("kiosk", "start_fullscreen", fallback=True),
        "music": cfg.getboolean("kiosk", "music", fallback=True),
    }


def backup_original(raw, kind):
    BACKUP_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = BACKUP_DIR / f"{stamp}-{kind.replace('/', '_')}.sav"
    path.write_bytes(raw)
    return path


def kiosk_job(st, log, dry_run=False):
    """Automatic job: read -> backup -> inject -> write -> verify.
    With dry_run=True it stops after the read and the checks: nothing is written."""
    if not st["read"] or not st["write"]:
        raise KioskError("Reader commands aren't set up yet. Fill in mew_machine.ini (see the comments in it).")
    tmp = Path(tempfile.mkdtemp(prefix="mew_"))
    try:
        orig = tmp / "original.sav"
        log("Reading save from cartridge...")
        run_tool(st["read"], orig, log)
        if not orig.exists():
            raise KioskError("The reader didn't produce a save file.")
        raw = orig.read_bytes()

        new = bytearray(raw)
        kind = inject(new, MEW, st["ot_name"], resolve_ot_id(st))  # raises if unsupported/party full
        slot = raw[party_offset(kind)]  # party slot (0-5) Mew will land in
        backup = backup_original(raw, kind)
        log(f"Detected {kind}. Original save backed up to {backup.name}")
        if dry_run:
            return (f"Dry run OK: found a {kind} save with {slot} Pokémon in the party. "
                    "Mew would be added. Nothing was written to the cartridge."), None

        out = tmp / "edited.sav"
        out.write_bytes(bytes(new))
        log("Writing to cartridge - don't remove it!")
        run_tool(st["write"], out, log, st["write_input"])

        log("Verifying...")
        time.sleep(VERIFY_DELAY)
        check = tmp / "verify.sav"
        try:
            run_tool(st["read"], check, log)
        except ReaderNotFound:
            # The write itself reported success; only the double-check couldn't run.
            log("Couldn't re-read the cartridge for the final check.")
            return (f"Mew was added to your {kind} save! (I couldn't re-check the cartridge afterward, "
                    "so open the game to confirm.)"), slot
        if check.read_bytes()[:SRAM] != bytes(new)[:SRAM]:
            log("Verification failed - restoring the original save.")
            run_tool(st["write"], orig, log, st["write_input"])
            raise KioskError(f"The cartridge didn't save correctly. I tried to put the original back.\nBackup: {backup}")
        return f"Mew was added to your {kind} save.", slot
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def file_job(path, st, log):
    """No hardware: edit a save file and write '<name>_with_mew.sav' beside it."""
    path = Path(path)
    raw = path.read_bytes()
    new = bytearray(raw)
    kind = inject(new, MEW, st["ot_name"], resolve_ot_id(st))
    backup_original(raw, kind)
    out = path.with_name(path.stem + "_with_mew.sav")
    out.write_bytes(bytes(new))
    log(f"Detected {kind}. Wrote {out}")
    return f"Mew was added. New file: {out.name}", raw[party_offset(kind)]


# ----------------------------------------------------------------------------
# GUI: everything is drawn on one canvas in a 1280x720 space, then scaled to
# whatever size the window is, so it fills any screen.
# ----------------------------------------------------------------------------
VIEW_W, VIEW_H = 1280, 720
BG_COLOR, PANEL, PINK = "#1d1b3a", "#12112a", "#ff9ee5"
LCD_DARK, LCD_SHADE, LCD_MID, LCD_GREEN = "#0f380f", "#306230", "#8bac0f", "#9bbc0f"

HAND_W, HAND_H, HAND_TOP = 300, 478, 92
SEND_X, RECV_X = 170, 810                   # left edge of each handheld
SCREEN_DX, SCREEN_DY = 40, 52               # screen position inside a handheld
SCREEN_W, SCREEN_H = 220, 198
PORT_Y = HAND_TOP + 150
SEND_PORT = (SEND_X + HAND_W, PORT_Y)
RECV_PORT = (RECV_X, PORT_Y)

# Trade timeline: the time (seconds) at which each stage begins
T_SHRINK, T_OUT, T_CABLE, T_DROP, T_WOBBLE, T_BURST, T_ARRIVE, T_PARTY, T_END = (
    1.8, 2.4, 2.9, 5.1, 5.9, 6.9, 7.7, 10.2, 11.4)


def screen_center(left):
    return left + SCREEN_DX + SCREEN_W / 2, HAND_TOP + SCREEN_DY + SCREEN_H / 2


def slot_top(slot):
    return HAND_TOP + SCREEN_DY + 30 + slot * 27


def cable_point(t):
    """Point on the sagging link cable, t from 0 (sender) to 1 (receiver)."""
    (x0, y0), (x1, y1) = SEND_PORT, RECV_PORT
    cx, cy = (x0 + x1) / 2, PORT_Y + 240
    u = 1 - t
    return (u * u * x0 + 2 * u * t * cx + t * t * x1,
            u * u * y0 + 2 * u * t * cy + t * t * y1)


def capsule_at(t):
    """(x, y, radius) of the travelling capsule at time t, or None if hidden."""
    sx, sy = screen_center(SEND_X)
    rx, ry = screen_center(RECV_X)
    sy -= 22
    ry -= 22
    if T_SHRINK <= t < T_OUT:
        k = (t - T_SHRINK) / (T_OUT - T_SHRINK)
        return sx, sy, 34 - 18 * k
    if T_OUT <= t < T_CABLE:
        k = (t - T_OUT) / (T_CABLE - T_OUT)
        return sx + (SEND_PORT[0] - sx) * k, sy + (SEND_PORT[1] - sy) * k, 16
    if T_CABLE <= t < T_DROP:
        k = (t - T_CABLE) / (T_DROP - T_CABLE)
        k = k * k * (3 - 2 * k)  # ease in and out
        x, y = cable_point(k)
        return x, y, 16
    if T_DROP <= t < T_WOBBLE:
        k = (t - T_DROP) / (T_WOBBLE - T_DROP)
        high = HAND_TOP + SCREEN_DY + 20
        if k < 0.65:  # fall
            return rx, high + (ry - high) * (k / 0.65) ** 2, 16
        return rx, ry - 26 * math.sin(math.pi * (k - 0.65) / 0.35), 16  # bounce
    if T_WOBBLE <= t < T_BURST:
        k = (t - T_WOBBLE) / (T_BURST - T_WOBBLE)
        return rx + 12 * math.sin(k * 4 * math.pi), ry, 16
    return None


class Painter:
    """Draws on the canvas using 1280x720 coordinates, scaled and centred."""

    def __init__(self, canvas, width, height):
        self.c = canvas
        self.s = min(width / VIEW_W, height / VIEW_H)
        self.ox = (width - VIEW_W * self.s) / 2
        self.oy = (height - VIEW_H * self.s) / 2

    def pts(self, coords):
        return [v * self.s + (self.ox if i % 2 == 0 else self.oy) for i, v in enumerate(coords)]

    def w(self, width):
        return max(1, round(width * self.s))

    def _tags(self, tag):
        return ("scene", tag) if tag else ("scene",)

    def rect(self, x0, y0, x1, y1, fill="", outline="", width=1, tag=None):
        self.c.create_rectangle(*self.pts((x0, y0, x1, y1)), fill=fill, outline=outline,
                                width=self.w(width), tags=self._tags(tag))

    def oval(self, x0, y0, x1, y1, fill="", outline="", width=1, tag=None):
        self.c.create_oval(*self.pts((x0, y0, x1, y1)), fill=fill, outline=outline,
                           width=self.w(width), tags=self._tags(tag))

    def poly(self, coords, fill="", outline="", width=1, tag=None):
        self.c.create_polygon(*self.pts(coords), fill=fill, outline=outline,
                              width=self.w(width), tags=self._tags(tag))

    def line(self, coords, fill, width=1):
        self.c.create_line(*self.pts(coords), fill=fill, width=self.w(width),
                           capstyle="round", joinstyle="round", tags=("scene",))

    def round_rect(self, x0, y0, x1, y1, r, fill="", outline="", width=1, tag=None):
        pts = []
        for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                           (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            for step in range(7):
                a = math.radians(a0 + step * 15)
                pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
        self.poly(pts, fill=fill, outline=outline, width=width, tag=tag)

    def text(self, x, y, text, size, fill, anchor="center", font="Courier", wrap=0, tag=None):
        # A negative font size means "pixels", which keeps text in step with the drawing.
        self.c.create_text(*self.pts((x, y)), text=text, fill=fill, anchor=anchor,
                           font=(font, -max(1, round(size * self.s)), "bold"), justify="center",
                           width=round(wrap * self.s), tags=self._tags(tag))


def draw_star(p, x, y, r, fill, outline=""):
    pts = []
    for i in range(8):
        a = math.pi * i / 4 - math.pi / 2
        d = r if i % 2 == 0 else r * 0.3
        pts += [x + d * math.cos(a), y + d * math.sin(a)]
    p.poly(pts, fill=fill, outline=outline, width=2)


def draw_capsule(p, x, y, r):
    p.oval(x - r - 5, y - r - 5, x + r + 5, y + r + 5, outline="white", width=2)
    p.oval(x - r, y - r, x + r, y + r, fill=PINK, outline="#5d2742", width=3)
    draw_star(p, x, y, r * 0.75, "white")


def draw_handheld(p, x, name, shell, edge):
    """A classic upright handheld: screen on top, d-pad, two round buttons, speaker."""
    y = HAND_TOP
    p.round_rect(x + 7, y + 9, x + HAND_W + 7, y + HAND_H + 9, 26, fill="#0b0a1c")  # shadow
    p.round_rect(x, y, x + HAND_W, y + HAND_H, 26, fill=shell, outline=edge, width=3)
    p.line((x + 12, y + 20, x + HAND_W - 12, y + 20), edge, 2)
    p.round_rect(x + 18, y + 32, x + HAND_W - 18, y + 276, 16, fill="#5b5d6b", outline="#41424d", width=2)
    p.oval(x + 25, y + 106, x + 33, y + 114, fill="#ff4d4d")  # power light
    sx, sy = x + SCREEN_DX, y + SCREEN_DY
    p.rect(sx - 3, sy - 3, sx + SCREEN_W + 3, sy + SCREEN_H + 3, fill=LCD_DARK)
    p.rect(sx, sy, sx + SCREEN_W, sy + SCREEN_H, fill=LCD_GREEN)
    p.text(x + HAND_W / 2, y + 263, name, 13, "#e6e6ee", font="Helvetica")
    # d-pad
    dx, dy = x + 78, y + 346
    p.poly((dx - 14, dy - 44, dx + 14, dy - 44, dx + 14, dy - 14, dx + 44, dy - 14,
            dx + 44, dy + 14, dx + 14, dy + 14, dx + 14, dy + 44, dx - 14, dy + 44,
            dx - 14, dy + 14, dx - 44, dy + 14, dx - 44, dy - 14, dx - 14, dy - 14),
           fill="#26262c", outline="#111115", width=2)
    p.oval(dx - 8, dy - 8, dx + 8, dy + 8, fill="#34343c")
    # A and B
    for bx, by, label in ((x + 250, y + 328, "A"), (x + 195, y + 354, "B")):
        p.oval(bx - 23, by - 23, bx + 23, by + 23, fill="#8a2f5f", outline="#551d3b", width=3)
        p.text(bx, by + 36, label, 15, "#34365a", font="Helvetica")
    # select and start
    for bx, label in ((x + 105, "SELECT"), (x + 175, "START")):
        p.round_rect(bx - 22, y + 416, bx + 22, y + 429, 6, fill="#6d6f78", outline="#45464e", width=2)
        p.text(bx, y + 443, label, 11, "#34365a", font="Helvetica")
    # speaker
    for row in range(4):
        for col in range(5):
            hx, hy = x + 222 + col * 12, y + 410 + row * 12
            p.oval(hx, hy, hx + 5, hy + 5, fill=edge)


def screen_message(p, left, text):
    """A bordered text box along the bottom of a screen."""
    x0, y0 = left + SCREEN_DX + 6, HAND_TOP + SCREEN_DY + 128
    x1, y1 = x0 + SCREEN_W - 12, y0 + 64
    p.rect(x0, y0, x1, y1, fill=LCD_GREEN, outline=LCD_DARK, width=3)
    p.rect(x0 + 5, y0 + 5, x1 - 5, y1 - 5, outline=LCD_SHADE, width=1)
    p.text((x0 + x1) / 2, (y0 + y1) / 2, text, 15, LCD_DARK, wrap=SCREEN_W - 24)


def typed(text, since, speed=24):
    """Text appearing one letter at a time."""
    return text[: max(0, int(since * speed))]


def draw_party(p, filled, mew_slot=None, flash=None):
    left = RECV_X + SCREEN_DX
    p.text(left + SCREEN_W / 2, HAND_TOP + SCREEN_DY + 15, "PARTY", 17, LCD_DARK)
    for i in range(6):
        top = slot_top(i)
        box = (left + 10, top, left + SCREEN_W - 10, top + 23)
        if i == mew_slot:
            fill = flash or LCD_DARK
            p.rect(*box, fill=fill, outline=LCD_DARK, width=2)
            p.text(left + 20, top + 12, f"MEW      Lv{MEW['level']}", 15,
                   LCD_DARK if flash else LCD_GREEN, anchor="w")
        elif i < filled:
            p.rect(*box, fill=LCD_MID, outline=LCD_DARK, width=2)
            p.text(left + 20, top + 12, f"POKéMON {i + 1}", 14, LCD_DARK, anchor="w")
        else:
            p.rect(*box, outline=LCD_SHADE, width=1)
            p.text(left + SCREEN_W / 2, top + 12, "- - -", 13, LCD_SHADE)


def draw_scene(p, slot=None, t=None, working=False, now=0.0):
    """Both handhelds and the link cable.
    slot/t None = waiting. With a slot, t is the number of seconds into the trade."""
    cable = [v for i in range(41) for v in cable_point(i / 40)]
    p.line(cable, "#15151b", 13)
    p.line(cable, "#7a7e96", 6)
    draw_handheld(p, SEND_X, "MEW MACHINE", "#e7b4d9", "#a9769d")
    draw_handheld(p, RECV_X, "YOUR GAME", "#c7c5bd", "#8d8b83")
    for px, side in ((SEND_PORT[0], 1), (RECV_PORT[0], -1)):  # cable plugs
        p.rect(min(px, px + 16 * side), PORT_Y - 12, max(px, px + 16 * side), PORT_Y + 12,
               fill="#3a3b45", outline="#15151b", width=2)

    sx, sy = screen_center(SEND_X)
    rx, ry = screen_center(RECV_X)
    trading = slot is not None and t is not None

    # sender screen
    if not trading:
        dots = "." * (int(now * 3) % 4)
        draw_star(p, sx, sy - 24, 36 + (5 * math.sin(now * 6) if working else 0), LCD_MID, LCD_DARK)
        screen_message(p, SEND_X, f"Linking{dots}" if working else "MEW is ready!")
    elif t < T_OUT:
        if t < T_SHRINK:
            bob = 6 * math.sin(t * 5)
            draw_star(p, sx, sy - 34 + bob, 40, LCD_MID, LCD_DARK)
            p.text(sx, sy + 16, "MEW", 20, LCD_DARK)
        screen_message(p, SEND_X, typed("MEW is heading out!", t))
    else:
        screen_message(p, SEND_X, typed("Bye bye, MEW!", t - T_OUT))

    # receiver screen
    if not trading:
        draw_party(p, 0)
        if working:
            screen_message(p, RECV_X, "Keep the cartridge in!")
    elif t < T_DROP:
        draw_party(p, slot)
    elif t < T_BURST:
        screen_message(p, RECV_X, "Something is arriving...")
    elif t < T_ARRIVE:
        k = (t - T_BURST) / (T_ARRIVE - T_BURST)
        if int(k * 8) % 2 == 0:  # screen flash
            p.rect(RECV_X + SCREEN_DX, HAND_TOP + SCREEN_DY, RECV_X + SCREEN_DX + SCREEN_W,
                   HAND_TOP + SCREEN_DY + SCREEN_H, fill="#e8f8c0")
        for i in range(8):
            a = math.pi * i / 4
            draw_star(p, rx + 85 * k * math.cos(a), ry - 22 + 75 * k * math.sin(a), 13, LCD_DARK)
        draw_star(p, rx, ry - 22, 12 + 40 * k, "white", LCD_DARK)
    elif t < T_PARTY:
        bob = 5 * math.sin((t - T_ARRIVE) * 5)
        draw_star(p, rx, ry - 34 + bob, 40, LCD_MID, LCD_DARK)
        p.text(rx, ry + 16, "MEW", 20, LCD_DARK)
        first = t < T_ARRIVE + 1.3
        screen_message(p, RECV_X, typed("MEW arrived!", t - T_ARRIVE) if first
                       else typed("Take good care of MEW.", t - T_ARRIVE - 1.3))
    else:
        n = int((t - T_PARTY) / 0.15)
        flash = ("white" if n % 2 == 0 else PINK) if n < 6 else None
        draw_party(p, slot, mew_slot=slot, flash=flash)

    if trading:
        ball = capsule_at(t)
        if ball:
            draw_capsule(p, *ball)


def draw_button(p, box, label, tag, size, enabled=True):
    x0, y0, x1, y1 = box
    p.round_rect(x0, y0, x1, y1, 12, fill=PINK if enabled else "#6b6890",
                 outline="white" if enabled else "#8d8ab0", width=2, tag=tag)
    p.text((x0 + x1) / 2, (y0 + y1) / 2, label, size, BG_COLOR, font="Helvetica", tag=tag)


def load_background(tk, path, width, height):
    """Return a PhotoImage of the art, scaled to cover a width x height screen."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        Image = None

    if Image is not None:  # best quality, many formats
        with Image.open(path) as source:
            art = ImageOps.exif_transpose(source).convert("RGBA")
        base = Image.new("RGBA", art.size, BG_COLOR)
        art = ImageOps.fit(Image.alpha_composite(base, art).convert("RGB"), (width, height))
        buf = io.BytesIO()
        art.save(buf, "PNG", compress_level=1)
        return tk.PhotoImage(data=base64.b64encode(buf.getvalue()).decode("ascii"))

    if Path(path).suffix.lower() not in (".png", ".gif", ".ppm", ".pgm"):
        raise KioskError("Please use a PNG or GIF picture (or install Pillow for JPG and others).")
    art = tk.PhotoImage(file=str(path))
    w, h = art.width(), art.height()
    need = max(width / w, height / h)
    # Without Pillow only whole-number zoom/shrink exists: pick the closest pair that still covers.
    choices = [(z / s, z, s) for z in range(1, 9) for s in range(1, 9)
               if z / s >= need and (z == 1 or w * h * z * z <= 40_000_000)]
    if choices:
        _, zoom, shrink = min(choices)
    else:  # tiny picture: enlarge as far as is sensible
        zoom, shrink = max(1, min(math.ceil(need), int((40_000_000 / (w * h)) ** 0.5))), 1
    if zoom > 1:
        art = art.zoom(zoom)
    if shrink > 1:
        art = art.subsample(shrink)
    return art


def find_file(names):
    """Your art or music: a file next to the program wins over one built into the exe."""
    for folder in (APP_DIR, BUNDLE_DIR):
        for name in names:
            if (folder / name).is_file():
                return folder / name
    return None


# ----------------------------------------------------------------------------
# Music: an original loop synthesised here, or your own music.wav
# ----------------------------------------------------------------------------
RATE = 22050
BEAT = 0.5  # seconds (120 beats per minute)
# One bar per line: bass note, backing chord, melody as (note, beats).
# Notes are MIDI numbers (60 = middle C); 0 is a rest.
TUNE = [
    (50, (62, 66, 69), ((78, 1.5), (76, .5), (74, 1), (69, 1))),
    (47, (62, 66, 71), ((71, .5), (74, .5), (78, 1), (0, .5), (76, .5), (74, 1))),
    (43, (62, 67, 71), ((79, 1), (74, .5), (71, .5), (74, 1.5), (76, .5))),
    (45, (61, 64, 69), ((73, 2), (0, 1), (69, .5), (71, .5))),
    (50, (62, 66, 69), ((74, .5), (0, .5), (81, 1), (78, .5), (76, .5), (78, 1))),
    (42, (61, 66, 69), ((73, 1.5), (78, .5), (81, 1), (85, 1))),
    (43, (62, 67, 71), ((83, 1), (79, 1), (76, .5), (74, .5), (71, 1))),
    (45, (61, 64, 69), ((73, .5), (76, .5), (81, 1), (74, 2))),
]


def add_note(mix, start, length, note, volume, shape):
    """Mix one note into the sample list; shape is 'pulse' or 'triangle'."""
    if not note:
        return
    freq = 440 * 2 ** ((note - 69) / 12)
    first, count = int(start * RATE), int(length * RATE)
    for i in range(min(count, len(mix) - first)):
        phase = (i * freq / RATE) % 1.0
        if shape == "pulse":
            value = 1.0 if phase < 0.25 else -0.33
        else:
            value = 4 * abs(phase - 0.5) - 1
        fade = min(1.0, i / 120, (count - i) / 500)  # no clicks at either end
        mix[first + i] += value * volume * fade * (1.0 - 0.35 * i / count)


def write_tune(path):
    mix = [0.0] * int(len(TUNE) * 4 * BEAT * RATE)
    for bar, (bass, chord, melody) in enumerate(TUNE):
        start = bar * 4 * BEAT
        for beat in range(4):  # walking between the root and the fifth
            add_note(mix, start + beat * BEAT, BEAT * 0.8, bass + (7 if beat % 2 else 0), 0.20, "triangle")
        for step in range(8):  # soft rolling backing
            add_note(mix, start + step * BEAT / 2, BEAT * 0.4, chord[(0, 1, 2, 1)[step % 4]], 0.05, "pulse")
        at = start
        for note, beats in melody:
            add_note(mix, at, beats * BEAT * 0.92, note, 0.13, "pulse")
            at += beats * BEAT
    samples = array.array("h", (int(max(-1.0, min(1.0, v)) * 32767) for v in mix))
    if sys.byteorder == "big":
        samples.byteswap()
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(samples.tobytes())


class Music:
    """Loops a WAV file in the background. Sound problems never stop the kiosk."""

    def __init__(self):
        self.path = self.process = self.command = self.folder = None
        self.started = 0.0
        self.problem = ""

    def start(self):
        try:
            own = find_file(("music.wav",))
            if own:
                try:
                    with wave.open(str(own), "rb"):
                        self.path = own
                except (OSError, EOFError, wave.Error):
                    self.problem = "I couldn't play music.wav (it needs to be a standard WAV file)."
            if not self.path:
                self.folder = Path(tempfile.mkdtemp(prefix="mew_music_"))
                self.path = self.folder / "tune.wav"
                write_tune(self.path)
            if sys.platform == "win32":
                import winsound
                winsound.PlaySound(str(self.path), winsound.SND_FILENAME | winsound.SND_ASYNC
                                   | winsound.SND_LOOP | winsound.SND_NODEFAULT)
            else:
                self.command = next((c for c in ("afplay", "paplay", "aplay") if shutil.which(c)), None)
                self._play()
        except (OSError, RuntimeError) as e:
            self.problem = f"Music couldn't start: {e}"

    def _play(self):
        if self.command:
            self.started = time.monotonic()
            self.process = subprocess.Popen([self.command, str(self.path)], stdin=subprocess.DEVNULL,
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def keep_playing(self):
        """Mac/Linux players stop at the end of the file, so start it again."""
        if self.process is None or self.process.poll() is None:
            return
        if self.process.returncode != 0 and time.monotonic() - self.started < 1:
            self.process = None  # the player can't use this sound device; stop trying
            return
        try:
            self._play()
        except OSError:
            self.process = None

    def stop(self):
        try:
            if sys.platform == "win32":
                import winsound
                winsound.PlaySound(None, 0)
            elif self.process and self.process.poll() is None:
                self.process.terminate()
                self.process.wait(timeout=2)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            pass
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)


def run_gui(st):
    import tkinter as tk
    from tkinter import filedialog

    if sys.platform == "win32":  # stay sharp on screens that use display scaling
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass

    root = tk.Tk()
    root.title("Mew Machine")
    root.configure(bg=BG_COLOR)
    root.geometry("1280x720")
    root.attributes("-fullscreen", st["fullscreen"])
    root.bind("<Escape>", lambda e: root.attributes("-fullscreen", False))
    root.bind("<F11>", lambda e: root.attributes("-fullscreen", not root.attributes("-fullscreen")))
    canvas = tk.Canvas(root, bg=BG_COLOR, highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    manual = not (st["read"] and st["write"])
    idle_msg = ("Manual mode: choose a save file you dumped from your cartridge."
                if manual else "Put your cartridge in the reader, then press START.")
    ui = {"status": idle_msg, "color": "white", "error": None, "busy": False, "button": "START",
          "slot": None, "began": None, "finish": "", "log": [], "dirty": True,
          "art_path": find_file(BACKGROUND_NAMES), "art": None, "resize_job": None, "reset_job": None}
    q = queue.Queue()

    def log(msg):
        q.put(("log", msg))

    def size():
        w, h = canvas.winfo_width(), canvas.winfo_height()
        return (w, h) if w > 1 and h > 1 else (VIEW_W, VIEW_H)

    def cancel_reset():
        if ui["reset_job"] is not None:
            root.after_cancel(ui["reset_job"])
            ui["reset_job"] = None

    def reset_screen():
        """Back to the original screen, ready for the next visitor."""
        ui.update(status=idle_msg, color="white", error=None, busy=False, button="START",
                  slot=None, began=None, finish="", log=[], dirty=True, reset_job=None)

    def schedule_reset():
        cancel_reset()
        ui["reset_job"] = root.after(RESET_AFTER * 1000, reset_screen)

    def show_error(text):
        ui.update(error=text, status="", busy=False, button="AGAIN", slot=None, began=None, dirty=True)
        schedule_reset()

    def apply_background():
        ui["resize_job"] = None
        canvas.delete("bg")
        ui["art"] = None
        if ui["art_path"]:
            w, h = size()
            try:
                ui["art"] = load_background(tk, ui["art_path"], w, h)  # keep a reference
                canvas.create_image(w // 2, h // 2, image=ui["art"], anchor="center", tags="bg")
                canvas.tag_lower("bg")
            except Exception as e:  # a bad picture must never stop the kiosk
                ui["art_path"] = None
                ui.update(status=f"Couldn't load the background art.\n{e}", color="#ff8d8d")
        ui["dirty"] = True

    def render():
        w, h = size()
        p = Painter(canvas, w, h)
        canvas.delete("scene")
        p.round_rect(390, 12, 890, 76, 18, fill=PANEL, outline=PINK, width=3)
        p.text(640, 44, "MEW MACHINE", 40, PINK, font="Helvetica")
        now = time.monotonic()
        t = None if ui["began"] is None else min(now - ui["began"], T_END)
        draw_scene(p, slot=ui["slot"], t=t, working=ui["busy"] and t is None, now=now)
        if ui["status"]:
            p.round_rect(240, 580, 1040, 640, 14, fill=PANEL)
            p.text(640, 610, ui["status"], 20, ui["color"], font="Helvetica", wrap=770)
        draw_button(p, (530, 648, 750, 708), ui["button"], "start", 30, enabled=not ui["busy"])
        if ui["log"]:
            p.round_rect(12, 646, 512, 712, 8, fill=PANEL)
            for i, line in enumerate(ui["log"][-4:]):
                p.text(20, 656 + i * 15, line[:68], 11, "#9aa0c8", anchor="w")
        if ui["error"]:
            p.round_rect(240, 200, 1040, 480, 18, fill=PANEL, outline="#ff8d8d", width=4)
            p.text(640, 340, ui["error"], 20, "#ff8d8d", font="Helvetica", wrap=740)

    def work(path):
        try:
            msg, slot = file_job(path, st, log) if manual else kiosk_job(st, log)
            q.put(("done", msg + ("\nYou can remove your cartridge now." if not manual else ""), slot))
        except KioskError as e:
            q.put(("error", str(e)))
        except Exception as e:  # unexpected - show it instead of crashing the kiosk
            q.put(("error", f"Something went wrong: {e}"))

    def start(event=None):
        if ui["busy"]:
            return
        path = None
        if manual:
            path = filedialog.askopenfilename(parent=root, title="Choose a .sav file",
                                              filetypes=[("Save files", "*.sav"), ("All", "*.*")])
            if not path:
                return
        cancel_reset()  # a new run must not be interrupted by the old timer
        ui.update(busy=True, error=None, slot=None, began=None, dirty=True,
                  status="Working... please don't remove the cartridge!", color="white")
        threading.Thread(target=work, args=(path,), daemon=True).start()

    def finish():
        ui.update(status=ui["finish"], color="#8dffb0", busy=False, button="AGAIN", dirty=True)
        schedule_reset()

    def poll():
        try:
            while True:
                kind, msg, *rest = q.get_nowait()
                if kind == "log":
                    ui["log"] = (ui["log"] + msg.splitlines())[-4:]
                    ui["dirty"] = True
                elif kind == "done":
                    ui.update(finish=msg, dirty=True)
                    if rest and rest[0] is not None:
                        ui.update(status="Sending Mew to your party...", color="white",
                                  slot=rest[0], began=time.monotonic())
                    else:
                        finish()
                else:
                    show_error(msg)
        except queue.Empty:
            pass
        root.after(100, poll)

    def tick():
        """About 30 frames a second while something is moving."""
        trading = ui["began"] is not None and ui["busy"]
        if trading and time.monotonic() - ui["began"] >= T_END:
            finish()
        music.keep_playing()
        if ui["dirty"] or ui["busy"]:
            ui["dirty"] = False
            render()
        root.after(33, tick)

    def resized(event):
        ui["dirty"] = True
        if ui["resize_job"] is not None:
            root.after_cancel(ui["resize_job"])
        ui["resize_job"] = root.after(150, apply_background)  # wait until resizing settles

    canvas.bind("<Configure>", resized)
    canvas.tag_bind("start", "<Button-1>", start)
    root.bind("<Return>", start)
    music = Music()
    if st["music"]:
        music.start()
        if music.problem:
            ui["log"] = [music.problem]
    try:
        poll()
        tick()
        root.mainloop()
    finally:
        music.stop()


# ----------------------------------------------------------------------------
# Self test (no hardware needed)
# ----------------------------------------------------------------------------
def selftest():
    def blank(kind):
        d = bytearray(SRAM)
        if kind == "Red/Blue/Yellow":
            d[G1_PARTY + 1] = 0xFF
            d[G1_CHK] = g1_checksum(d)
        else:
            L = G2[kind]
            d[L["party"] + 1] = 0xFF
            d[L["chk"]: L["chk"] + 2] = g2_checksum(d, L).to_bytes(2, "little")
        return d

    for kind in ("Red/Blue/Yellow", "Gold/Silver", "Crystal"):
        d = blank(kind) + bytearray(range(48))  # extra bytes like a reader's clock data
        tail = bytes(d[SRAM:])
        assert detect(d) == kind, kind
        for i in range(6):
            assert inject(d, MEW, "KIOSK", 12345) == kind
            assert detect(d) == kind  # checksum still valid after editing
        p = G1_PARTY if kind == "Red/Blue/Yellow" else G2[kind]["party"]
        assert d[p] == 6 and d[p + 6] == (0x15 if kind == "Red/Blue/Yellow" else 151)
        try:
            inject(d, MEW, "KIOSK", 12345)
            raise AssertionError("7th Pokemon should be refused")
        except KioskError:
            pass
        assert bytes(d[SRAM:]) == tail, "extra bytes must be preserved"
        if kind == "Red/Blue/Yellow":
            s = G1_PARTY + 8
            assert d[s + 8] == 1 and d[s + 9] == 0 and d[s + 3] == 5  # Pound only, level 5
        else:
            s = G2[kind]["party"] + 8
            assert d[s + 1] == 0x53 and d[s + 2] == 1 and d[s + 3] == 0  # Bitter Berry, Pound only
        print("ok:", kind)

    try:
        detect(bytearray(SRAM))
        raise AssertionError("garbage save should be refused")
    except KioskError:
        print("ok: garbage save refused")
    assert parse_ot_id("random") is None and parse_ot_id("45515") == 45515
    for i in range(int(T_END * 30) + 1):  # the capsule stays on screen for the whole trade
        ball = capsule_at(i / 30)
        assert ball is None or (0 <= ball[0] <= VIEW_W and 0 <= ball[1] <= VIEW_H)
    assert all(slot_top(i) + 23 <= HAND_TOP + SCREEN_DY + SCREEN_H for i in range(6))
    with tempfile.TemporaryDirectory() as folder:
        write_tune(Path(folder) / "tune.wav")
        with wave.open(str(Path(folder) / "tune.wav"), "rb") as tune:
            assert tune.getnframes() == int(len(TUNE) * 4 * BEAT * RATE)
    assert all(sum(beats for _, beats in bar[2]) == 4 for bar in TUNE)
    print("ok: music")
    print("level", MEW["level"], "HP stat", calc_stat(100, MEW["level"], True),
          "exp", exp_medium_slow(MEW["level"]))
    print("All self tests passed.")


def main():
    ap = argparse.ArgumentParser(description="Mew Machine kiosk")
    ap.add_argument("--file", help="edit a .sav file instead of using hardware")
    ap.add_argument("--nogui", action="store_true", help="run one automatic job in the terminal")
    ap.add_argument("--dryrun", action="store_true",
                    help="read the cartridge and run all checks, but write NOTHING (safe first hardware test)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        selftest()
        return
    st = settings(read_config())
    try:
        if args.file:
            print(file_job(args.file, st, print)[0])
        elif args.dryrun:
            print(kiosk_job(st, print, dry_run=True)[0])
        elif args.nogui:
            print(kiosk_job(st, print)[0])
        else:
            run_gui(st)
    except KioskError as e:
        print("ERROR:", e)
        sys.exit(1)


if __name__ == "__main__":
    main()