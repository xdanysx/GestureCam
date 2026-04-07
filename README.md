# GestureCam 👁️

Erkennt deine Kopfrichtung per Webcam und zeigt das passende Bild an –
wahlweise als **virtuelle Kamera** nutzbar in OBS, Discord, Teams, etc.

---

## 📁 Ordnerstruktur

```
gesture_cam/
├── main.py
├── requirements.txt
├── README.md
└── images/
    ├── center/    ← Bilder für geradeaus
    ├── left/      ← Bilder für links
    ├── right/     ← Bilder für rechts
    ├── up/        ← Bilder für oben
    └── down/      ← Bilder für unten
```

Einfach eigene Bilder (`.jpg`, `.png`, `.webp`, ...) in die passenden Ordner kopieren.
**Pro Ordner können mehrere Bilder liegen** – mit `R` im laufenden Programm durchschalten.

---

## ⚙️ Installation

### 1. Python-Abhängigkeiten installieren
```bash
pip install -r requirements.txt
```

### 2. Virtuelle Kamera (optional, für OBS/Discord/Teams)
1. [OBS Studio](https://obsproject.com/) installieren
2. In OBS: **Werkzeuge → VirtualCam → Starten**
3. In Discord/Teams als Kamera auswählen: **"OBS Virtual Camera"**

> Ohne OBS läuft das Programm trotzdem – dann nur als Anzeigefenster.

---

## ▶️ Starten

```bash
python main.py
```

---

## 🎮 Steuerung

| Taste | Funktion |
|-------|----------|
| `Q`   | Programm beenden |
| `R`   | Nächstes Bild in der aktuellen Kategorie |

---

## ⚙️ Konfiguration (oben in `main.py`)

| Variable | Standard | Beschreibung |
|----------|----------|--------------|
| `YAW_THRESHOLD` | `12` | Grad ab dem links/rechts erkannt wird |
| `PITCH_THRESHOLD` | `10` | Grad ab dem oben/unten erkannt wird |
| `DIRECTION_COOLDOWN` | `0.4` | Sekunden Pause zwischen Richtungswechseln |
| `WEBCAM_INDEX` | `0` | Welche Kamera benutzt wird (0 = Standard) |
| `USE_VIRTUAL_CAM` | `True` | Virtuelle Kamera an/aus |
| `SHOW_DEBUG_OVERLAY` | `True` | Winkel und Richtung einblenden |
| `OUTPUT_WIDTH/HEIGHT` | `1280×720` | Ausgabeauflösung |

---

## 🐛 Troubleshooting

**„Kein Gesicht erkannt"**
→ Bessere Beleuchtung, Kamera weiter entfernen, `min_detection_confidence` in `main.py` senken.

**„Virtuelle Kamera nicht verfügbar"**
→ OBS Studio installieren und VirtualCam in OBS starten, dann Programm neu starten.

**Falsche Kamera**
→ `WEBCAM_INDEX` in der Konfiguration ändern (0, 1, 2, …)

**Links/Rechts zu empfindlich**
→ `YAW_THRESHOLD` erhöhen (z.B. auf 20).
