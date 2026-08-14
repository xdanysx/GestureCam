# -*- coding: utf-8 -*-
"""
Launcher: startet GestureCam und/oder Soundboard, jeweils als eigenstaendigen
Prozess mit eigenem Konsolenfenster (siehe gesturecam.py / soundboard.py).
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent


def launch():
    # Jeweils als eigener Prozess mit eigenem Fenster gestartet, nicht als
    # Thread im selben Prozess: GestureCam (MediaPipe) ist rechenlastig und
    # blockiert sich mit dem keyboard-Hook des Soundboards ueber das GIL,
    # ausserdem reisst ein nativer Absturz von GestureCam (kommt vor, siehe
    # pyvirtualcam-Historie) sonst das Soundboard im selben Prozess mit runter.
    while True:
        print("=" * 55)
        print("  GestureCam Launcher")
        print("=" * 55)
        print("\nWas moechtest du starten?")
        print("  1 = GestureCam")
        print("  2 = Soundboard")
        print("  3 = Beides")
        print("  Q = Beenden")
        choice = input("Auswahl [1/2/3/Q]: ").strip().lower()

        if choice == "q":
            return

        started = 0

        if choice in ("1", "3"):
            subprocess.Popen(
                [sys.executable, str(HERE / "gesturecam.py")],
                creationflags=subprocess.CREATE_NEW_CONSOLE)
            started += 1

        if choice in ("2", "3"):
            subprocess.Popen(
                [sys.executable, str(HERE / "soundboard.py")],
                creationflags=subprocess.CREATE_NEW_CONSOLE)
            started += 1

        if started:
            print(f"\n{started} Programm(e) gestartet, jeweils im eigenen Fenster.")
            return

        # Ungueltige Eingabe: Menue einfach nochmal anzeigen.


if __name__ == "__main__":
    launch()
