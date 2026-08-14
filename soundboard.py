# -*- coding: utf-8 -*-
"""
Twitch Soundboard - Hotkeys spielen MP3-Dateien ab.

Nutzung:
  1. MP3-Dateien in den Ordner "sounds/" legen.
  2. F9 druecken -> fuer jeden noch nicht zugewiesenen Sound wird nach
     einer Hotkey-Kombination gefragt (z.B. "ctrl+alt+1" druecken).
  3. Zuweisungen landen in soundboard_config.json und werden beim naechsten
     Start automatisch wieder geladen.
  4. F10 druecken, um die Master-Lautstaerke anzupassen (0-100%, gilt fuer alle Sounds).
  5. Strg+C im Fenster, um zu beenden.

Hinweis: Hotkeys werden systemweit abgefangen (auch wenn das Spiel/OBS im
Vordergrund ist). Laeuft das Spiel mit Administratorrechten, muss dieses
Skript ebenfalls als Administrator gestartet werden, sonst werden die
Tastendruecke vom Spiel "geschluckt", bevor sie hier ankommen.
"""

import json
import random
import threading
import time
from pathlib import Path

import keyboard
import pygame

SOUNDS_FOLDER    = "sounds"
CONFIG_FILE      = "soundboard_config.json"
ASSIGN_KEY       = "f9"    # neue Sounds aus sounds/ zuweisen
VOLUME_KEY       = "f10"   # Master-Lautstaerke anpassen (F11 kollidiert mit Vollbild)
RESERVED_KEYS    = (ASSIGN_KEY, VOLUME_KEY)
SUPPORTED        = {".mp3", ".wav", ".ogg"}
DEFAULT_VOLUME   = 1.0     # 0.0 - 1.0


def load_config():
    p = Path(CONFIG_FILE)
    if not p.exists():
        return {"hotkeys": {}, "master_volume": DEFAULT_VOLUME}
    raw = json.loads(p.read_text(encoding="utf-8"))
    if "hotkeys" in raw:
        hotkeys = raw["hotkeys"]
        master_volume = raw.get("master_volume", DEFAULT_VOLUME)
    else:
        # Aeltere Configs speichern direkt {hotkey: [dateien]} ohne
        # Lautstaerke - beim Laden auf das neue Format migrieren.
        hotkeys = raw
        master_volume = DEFAULT_VOLUME
    # Aeltere Configs speichern pro Hotkey einen einzelnen Dateinamen statt
    # einer Liste - beim Laden auf das neue Listenformat migrieren.
    hotkeys = {hotkey: (files if isinstance(files, list) else [files])
               for hotkey, files in hotkeys.items()}
    return {"hotkeys": hotkeys, "master_volume": master_volume}


def bound_filenames(config):
    return {f for files in config["hotkeys"].values() for f in files}


def save_config(config):
    Path(CONFIG_FILE).write_text(
        json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")


def list_sounds():
    path = Path(SOUNDS_FOLDER)
    path.mkdir(parents=True, exist_ok=True)
    return sorted(f.name for f in path.iterdir() if f.suffix.lower() in SUPPORTED)


def play_sound(filenames, config):
    filename = random.choice(filenames)
    volume = config["master_volume"]
    print(f"  [Hotkey] -> {filename} ({int(volume * 100)}%)")
    try:
        sound = pygame.mixer.Sound(str(Path(SOUNDS_FOLDER) / filename))
        sound.set_volume(volume)
        sound.play()
    except Exception as e:
        print(f"  [!] Konnte '{filename}' nicht abspielen: {e}")


def adjust_volume(config):
    # Gleicher Grund wie bei assign_new_sounds: input() nicht direkt im
    # Hotkey-Callback aufrufen, sondern in einem eigenen Thread, damit
    # andere Hotkeys waehrend der Eingabe weiter reagieren.
    threading.Thread(target=_adjust_volume_worker, args=(config,), daemon=True).start()


def _adjust_volume_worker(config):
    print(f"\n  Aktuelle Lautstaerke: {int(config['master_volume'] * 100)}%")
    vol_input = input("  Neue Lautstaerke in % (0-100, leer = abbrechen): ").strip()
    if not vol_input:
        return
    try:
        volume = max(0, min(100, int(vol_input))) / 100
    except ValueError:
        print("  [!] Ungueltige Lautstaerke.")
        return

    config["master_volume"] = volume
    save_config(config)
    print(f"  -> Lautstaerke auf {int(volume * 100)}% gesetzt.")


def assign_new_sounds(config):
    # keyboard fuehrt Hotkey-Callbacks (auch diesen hier) synchron auf seinem
    # einzigen internen Verarbeitungs-Thread aus. keyboard.read_hotkey()
    # (weiter unten) wartet aber auf genau diesen Thread, um das naechste
    # Tastenevent zugestellt zu bekommen - direkt hier aufgerufen waere das
    # ein Deadlock (Thread wartet auf sich selbst). Deshalb in einen eigenen
    # Thread auslagern.
    threading.Thread(target=_assign_new_sounds_worker, args=(config,), daemon=True).start()


def _assign_new_sounds_worker(config):
    unbound = [s for s in list_sounds() if s not in bound_filenames(config)]
    if not unbound:
        print("  Keine neuen Sounds in 'sounds/' gefunden.")
        return

    print(f"\n  {len(unbound)} neue(r) Sound(s) gefunden:")
    for filename in unbound:
        print(f"\n  Sound: {filename}")
        print("  Druecke die gewuenschte Hotkey-Kombination "
              "(bestehende Kombi = Sound wird ergaenzt, zufaellige Auswahl beim Abspielen)...")
        # Kurze Pause: sonst faengt read_hotkey() manchmal noch das Loslassen
        # der Taste ab, die assign_new_sounds ueberhaupt erst ausgeloest hat
        # (z.B. F9), und liefert diese faelschlich als "neue" Kombination.
        time.sleep(0.4)
        combo = keyboard.read_hotkey(suppress=False)
        if combo in RESERVED_KEYS:
            print(f"  [!] '{combo}' ist eine reservierte Taste - uebersprungen, bitte erneut versuchen.")
            continue
        hotkeys = config["hotkeys"]
        if combo in hotkeys:
            hotkeys[combo].append(filename)
            print(f"  -> '{combo}' spielt jetzt zufaellig eines von: {', '.join(hotkeys[combo])}")
        else:
            hotkeys[combo] = [filename]
            print(f"  -> '{combo}' spielt jetzt '{filename}'")

    save_config(config)
    register_hotkeys(config)


def register_hotkeys(config):
    keyboard.unhook_all()
    for hotkey, filenames in config["hotkeys"].items():
        keyboard.add_hotkey(hotkey, play_sound, args=(filenames, config))
    keyboard.add_hotkey(ASSIGN_KEY, assign_new_sounds, args=(config,))
    keyboard.add_hotkey(VOLUME_KEY, adjust_volume, args=(config,))

    print(f"\n  {len(config['hotkeys'])} Hotkey(s) aktiv:")
    for hotkey, filenames in config["hotkeys"].items():
        print(f"    {hotkey:20s} -> {', '.join(filenames)}")
    print(f"\n  {ASSIGN_KEY.upper()} = neue Sounds zuweisen"
          f"  |  {VOLUME_KEY.upper()} = Lautstaerke anpassen"
          f"  |  Strg+C = beenden\n")


def main():
    print("=" * 55)
    print("  Twitch Soundboard")
    print("=" * 55)

    pygame.mixer.init()
    config = load_config()
    list_sounds()  # legt sounds/ an, falls es fehlt

    register_hotkeys(config)

    try:
        while True:
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        keyboard.unhook_all()
        pygame.mixer.quit()
        print("\nSoundboard beendet.")


if __name__ == "__main__":
    main()
