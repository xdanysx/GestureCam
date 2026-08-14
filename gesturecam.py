# -*- coding: utf-8 -*-
"""
GestureCam - States:
  Hand gestures : peace, thumbs_up, hi, point, handsup
  Facial expr.  : shocked, eyebrows, smile, smile_teeth, talk, angry, sad
  Head direction: right, left, up, down, center

File naming:  images/peace.jpg  images/hi.png  images/right.jpg
Multiple imgs: peace_1.jpg  peace_2.jpg  etc.
"""

import cv2
import mediapipe as mp
import numpy as np
import time
import traceback
import urllib.request
import threading
from pathlib import Path
import faulthandler
faulthandler.enable()

# ==================================================================
#  CONFIG
# ==================================================================

IMAGES_FOLDER = "images"

# Priority: first match wins
TRIGGERS = [
    # Hand gestures
    "peace",
    "thumbs",
    "hi",
    "point",
    "handsup",
    # Facial expressions
    "shocked",
    "eyebrows",
    "smile",
    "smile_teeth",
    "talk",
    "angry",
    "sad",
    # Head direction (fallback)
    "right",
    "left",
    "up",
    "down",
    "center",
]

# -- Head direction --------------------------------------------------
YAW_THRESHOLD      = 12     # degrees left/right
PITCH_THRESHOLD    = 13     # degrees up/down
DIRECTION_COOLDOWN = 0.3    # seconds between state changes

# -- Facial expression thresholds (0.0 - 1.0) ----------------------
EYEBROW_THRESHOLD  = 0.55   # browInnerUp / browOuterUp
SMILE_THRESHOLD    = 0.45   # mouthSmileLeft/Right
SMILE_TEETH_JAW    = 0.12   # zusaetzlicher jawOpen-Schwellwert fuer Laecheln mit sichtbaren Zaehnen
SHOCKED_BROW       = 0.50   # eyebrows threshold for shocked
SHOCKED_JAW        = 0.30   # jaw threshold for shocked
ANGRY_BROW_THRESHOLD = 0.40 # browDownLeft/Right for angry
SAD_FROWN_THRESHOLD  = 0.30 # mouthFrownLeft/Right for sad

# -- Microphone ------------------------------------------------------
USE_MIC            = True  # TEMP: testweise deaktiviert zur Crash-Isolierung
MIC_THRESHOLD      = 0.005  # RMS volume threshold
TALK_HOLD_SECS     = 0.001   # seconds to hold talk state after sound
TALK_VIA_JAW       = False  # True = Mundbewegung loest "talk" zusaetzlich zum Mikrofon aus
JAW_OPEN_THRESHOLD = 0.35   # jawOpen fuer talk (nur wenn TALK_VIA_JAW=True)

# -- Hand gestures ---------------------------------------------------
HAND_CONFIDENCE    = 0.65

# thumbs_up: thumb tip must be this much higher (lower y) than folded fingertips
THUMB_UP_MARGIN    = 0.06

# hi: wrist must be in upper X% of frame AND enough fingers extended
HI_WRIST_Y         = 0.55   # raised if wrist y < this value
HI_MIN_FINGERS     = 3      # min extended fingers to count as hi

# handsup: both wrists raised above this y value (upper part of frame)
HANDSUP_WRIST_Y    = 0.55

# -- General ---------------------------------------------------------
WEBCAM_INDEX       = 0
USE_VIRTUAL_CAM    = True
SHOW_WINDOWS       = False   # False = keine Vorschau-/Output-Fenster (Virtual Cam laeuft trotzdem fuer OBS)
SHOW_DEBUG_OVERLAY = True
OUTPUT_WIDTH       = 720         # <-- nur das anpassen
OUTPUT_HEIGHT      = OUTPUT_WIDTH * 9 // 16   # automatisch 720 bei 1280, 576 bei 1024 etc.
MIRROR_WEBCAM      = True

FACE_MODEL_PATH = "face_landmarker.task"
FACE_MODEL_URL  = ("https://storage.googleapis.com/mediapipe-models/"
                   "face_landmarker/face_landmarker/float16/1/face_landmarker.task")
HAND_MODEL_PATH = "hand_landmarker.task"
HAND_MODEL_URL  = ("https://storage.googleapis.com/mediapipe-models/"
                   "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task")

# ==================================================================
#  IMAGES
# ==================================================================

SUPPORTED = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

PLACEHOLDERS = {
    "peace":    ("PEACE",    "#7A3280"),
    "thumbs":   ("THUMBS",   "#2A7A6A"),
    "hi":       ("HI",       "#6A5A1A"),
    "point":    ("POINT",    "#4A6A2A"),
    "handsup":  ("HANDS UP", "#2A4A8A"),
    "shocked":  ("SHOCKED",  "#8A2A2A"),
    "eyebrows": ("EYEBROWS", "#7A4A1A"),
    "smile":    ("SMILE",    "#2A6A4A"),
    "smile_teeth": ("SMILE TEETH", "#2A8A5A"),
    "talk":     ("TALK",     "#1A5A7A"),
    "angry":    ("ANGRY",    "#B22222"),
    "sad":      ("SAD",      "#3A4A6A"),
    "right":    ("RIGHT",    "#323280"),
    "left":     ("LEFT",     "#8C3232"),
    "up":       ("UP",       "#328C32"),
    "down":     ("DOWN",     "#8C6428"),
    "center":   ("CENTER",   "#383838"),
}

def hex_bgr(h):
    h = h.lstrip('#')
    return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))

def make_placeholder(trigger, w, h):
    label, color = PLACEHOLDERS.get(trigger, (trigger.upper(), "#404040"))
    img = np.zeros((h, w, 3), dtype=np.uint8)
    img[:] = hex_bgr(color)
    cv2.putText(img, label,
                (w // 2 - len(label) * 28, h // 2 + 15),
                cv2.FONT_HERSHEY_SIMPLEX, 2.5, (255, 255, 255), 5, cv2.LINE_AA)
    cv2.putText(img, "Add image: images/" + trigger + ".jpg",
                (w // 2 - 260, h // 2 + 75),
                cv2.FONT_HERSHEY_SIMPLEX, 0.85, (200, 200, 200), 2, cv2.LINE_AA)
    return img

def load_images(folder):
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=True)
    images = {t: [] for t in TRIGGERS}
    unmatched = []
    # Laengste Trigger-Namen zuerst pruefen, damit z.B. "smile_teeth.jpg"
    # nicht faelschlich als Variante von "smile" erkannt wird.
    triggers_by_length = sorted(TRIGGERS, key=len, reverse=True)
    for f in sorted(path.iterdir()):
        if f.suffix.lower() not in SUPPORTED:
            continue
        stem = f.stem.lower()
        base = next((t for t in triggers_by_length
                     if stem == t or stem.startswith(t + "_")), None)
        if base is not None:
            img = cv2.imread(str(f))
            if img is not None:
                images[base].append(img)
                print(f"  [OK] {f.name:35s} -> {base}")
        else:
            unmatched.append(f.name)
    for t, pool in images.items():
        if not pool:
            print(f"  [EMPTY] No image for '{t}'")
    if unmatched:
        print(f"\n  [?] Not matched: {', '.join(unmatched)}")
    return images

def resize_fit(img, w, h):
    ih, iw = img.shape[:2]
    s = min(w / iw, h / ih)
    nw, nh = int(iw * s), int(ih * s)
    r = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
    canvas = np.zeros((h, w, 3), dtype=np.uint8)
    yo, xo = (h - nh) // 2, (w - nw) // 2
    canvas[yo:yo + nh, xo:xo + nw] = r
    return canvas

# ==================================================================
#  MODELS
# ==================================================================

def ensure_model(path, url):
    p = Path(path)
    if not p.exists():
        print(f"Downloading {p.name}...")
        def prog(c, b, t):
            print(f"\r  {min(100, c * b * 100 // max(t, 1))}%", end="", flush=True)
        urllib.request.urlretrieve(url, str(p), reporthook=prog)
        print(f"\r  OK: {p.name}                   ")
    else:
        print(f"  Model: {p.name}")
    return str(p)

# ==================================================================
#  HAND GESTURE DETECTION
# ==================================================================

def finger_up(lm, tip, pip):
    """True wenn Fingerspitze hoeher als PIP-Gelenk (kleineres y = hoeher)."""
    return lm[tip].y < lm[pip].y

def dist(lm, a, b):
    """2D-Distanz zwischen zwei Landmarks."""
    return np.sqrt((lm[a].x - lm[b].x) ** 2 + (lm[a].y - lm[b].y) ** 2)

def detect_hand(hands):
    """Gibt den erkannten Gesten-State zurueck oder None."""
    if not hands:
        return None

    # -- Handsup: beide Haende erhoben (beide Handgelenke oben im Bild) --
    if len(hands) >= 2:
        if all(h[0].y < HANDSUP_WRIST_Y for h in hands[:2]):
            return "handsup"

    for lm in hands:
        idx  = finger_up(lm, 8,  6)    # Zeigefinger
        mid  = finger_up(lm, 12, 10)   # Mittelfinger
        ring = finger_up(lm, 16, 14)   # Ringfinger
        pink = finger_up(lm, 20, 18)   # Kleiner Finger

        # Anzahl ausgestreckter Finger
        n_ext = sum([idx, mid, ring, pink])

        # -- Peace: Zeige + Mittel gestreckt, Ring + Kleiner eingeklappt ------
        if idx and mid and not ring and not pink:
            return "peace"

        # -- Thumbs up: Daumen deutlich hoeher als alle eingeklappten Finger --
        # Daumen-Spitze (4) muss signifikant hoeher sein als Fingerspitzen
        # Alle 4 Finger muessen eingeklappt sein
        if not idx and not mid and not ring and not pink:
            # Daumen-Spitze y muss kleiner (hoeher) sein als Handgelenk y
            # und deutlich hoeher als die Fingerspitzen
            fingertip_y_avg = (lm[8].y + lm[12].y + lm[16].y + lm[20].y) / 4
            thumb_tip_y = lm[4].y
            # Daumen zeigt nach oben: Spitze deutlich hoeher als Fingerspitzen
            if thumb_tip_y < fingertip_y_avg - THUMB_UP_MARGIN:
                return "thumbs"
            # Zusaetzliche Pruefung: Daumen-Spitze hoeher als Daumen-Basis
            if lm[4].y < lm[2].y and dist(lm, 4, 5) > 0.12:
                return "thumbs"

        # -- Point: nur Zeigefinger gestreckt ---------------------------------
        if idx and not mid and not ring and not pink:
            return "point"

        # -- Hi: Hand hochgehalten (Handgelenk oben im Bild) ------------------
        # Mindestens HI_MIN_FINGERS gestreckt UND Handgelenk im oberen Bereich
        if n_ext >= HI_MIN_FINGERS and lm[0].y < HI_WRIST_Y:
            return "hi"

    return None

# ==================================================================
#  FACIAL EXPRESSION DETECTION
# ==================================================================

def detect_expression(blendshapes_list, mic_talking):
    """Gibt den erkannten Mimik-State zurueck oder None."""
    if not blendshapes_list:
        return None
    bs = {b.category_name: b.score for b in blendshapes_list[0]}

    brow = max(
        bs.get("browInnerUp", 0),
        bs.get("browOuterUpLeft", 0),
        bs.get("browOuterUpRight", 0),
    )
    brow_down = max(bs.get("browDownLeft", 0), bs.get("browDownRight", 0))
    jaw       = bs.get("jawOpen", 0)
    smile     = max(bs.get("mouthSmileLeft", 0), bs.get("mouthSmileRight", 0))
    frown     = max(bs.get("mouthFrownLeft", 0), bs.get("mouthFrownRight", 0))

    # Talk: hoechste Prioritaet - Mikrofon, optional zusaetzlich Mundbewegung
    if mic_talking or (TALK_VIA_JAW and jaw > JAW_OPEN_THRESHOLD):
        return "talk"

    # Shocked: Augenbrauen hoch UND Mund auf (beide benoetigt)
    if brow > SHOCKED_BROW and jaw > SHOCKED_JAW:
        return "shocked"

    # Angry: Augenbrauen zusammengezogen/gesenkt
    if brow_down > ANGRY_BROW_THRESHOLD:
        return "angry"

    # Eyebrows: nur Augenbrauen, Mund zu
    if brow > EYEBROW_THRESHOLD:
        return "eyebrows"

    # Smile mit Zaehnen: Laecheln UND Mund dabei leicht geoeffnet
    if smile > SMILE_THRESHOLD and jaw > SMILE_TEETH_JAW:
        return "smile_teeth"

    # Smile: Laecheln, Mund geschlossen
    if smile > SMILE_THRESHOLD:
        return "smile"

    # Sad: Mundwinkel nach unten
    if frown > SAD_FROWN_THRESHOLD:
        return "sad"

    return None

# ==================================================================
#  HEAD DIRECTION
# ==================================================================

def rot_to_euler(mat):
    R = mat[:3, :3]
    pitch = np.degrees(np.arctan2(R[2, 1], R[2, 2]))
    yaw   = np.degrees(np.arctan2(-R[2, 0], np.sqrt(R[2, 1] ** 2 + R[2, 2] ** 2)))
    return float(yaw), float(pitch)

def head_direction(yaw, pitch):
    if abs(yaw) > abs(pitch):
        if yaw < -YAW_THRESHOLD: return "left"
        if yaw >  YAW_THRESHOLD: return "right"
    else:
        if pitch < -PITCH_THRESHOLD: return "up"
        if pitch >  PITCH_THRESHOLD: return "down"
    return "center"

# ==================================================================
#  MICROPHONE MONITOR
# ==================================================================

class Mic:
    def __init__(self):
        self.talking     = False
        self.level       = 0.0
        self.device_name = None
        self._last       = 0.0
        self._running    = False

    def start(self):
        if not USE_MIC:
            return
        try:
            import sounddevice as sd
            self._sd = sd
            dev = sd.query_devices(kind="input")
            self.device_name = dev["name"]
            self._running = True
            threading.Thread(target=self._loop, daemon=True).start()
            print(f"  Microphone active: {self.device_name}")
        except Exception as e:
            print(f"  [INFO] Microphone: {e}")

    def _loop(self):
        def cb(data, *_):
            self.level = float(np.sqrt(np.mean(data ** 2)))
            if self.level > MIC_THRESHOLD:
                self._last = time.time()
            self.talking = (time.time() - self._last) < TALK_HOLD_SECS
        with self._sd.InputStream(channels=1, samplerate=16000,
                                   blocksize=512, callback=cb):
            while self._running:
                time.sleep(0.05)

    def stop(self):
        self._running = False

# ==================================================================
#  DEBUG OVERLAY
# ==================================================================

STATE_COLORS = {
    "peace":    "#AA44FF",
    "thumbs":"#44DDAA",
    "hi":       "#DDCC22",
    "point":    "#88DD44",
    "handsup":  "#4466DD",
    "shocked":  "#FF4444",
    "eyebrows": "#DD8833",
    "smile":    "#44DD88",
    "smile_teeth": "#22CC66",
    "talk":     "#44AADD",
    "angry":    "#DD2222",
    "sad":      "#5566AA",
    "right":    "#4444DD",
    "left":     "#DD4444",
    "up":       "#44DD44",
    "down":     "#DDAA44",
    "center":   "#888888",
}

def draw_overlay(frame, yaw, pitch, state, hand, expr, face_ok, mic=None):
    ov    = frame.copy()
    color = hex_bgr(STATE_COLORS.get(state, "#888888"))
    label = state.upper() if face_ok else "NO FACE"
    if not face_ok:
        color = (60, 60, 210)
    cv2.putText(ov, label, (10, 36),
                cv2.FONT_HERSHEY_SIMPLEX, 1.1, color, 3, cv2.LINE_AA)
    if face_ok:
        cv2.putText(ov, f"Y:{yaw:+.0f} P:{pitch:+.0f}", (10, 62),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.58, (200, 200, 200), 2)
    parts = []
    if hand: parts.append(f"Hand:{hand}")
    if expr: parts.append(f"Expr:{expr}")
    if parts:
        cv2.putText(ov, "  ".join(parts), (10, 86),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.58, (180, 240, 180), 2)

    if mic is not None and USE_MIC and mic.device_name:
        name = mic.device_name if len(mic.device_name) <= 30 else mic.device_name[:27] + "..."
        cv2.putText(ov, f"Mic: {name}", (10, 108),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 200, 240), 1, cv2.LINE_AA)

        bar_x, bar_y, bar_w, bar_h = 10, 116, 150, 10
        max_level = max(MIC_THRESHOLD * 5, 0.001)
        filled    = int(min(mic.level / max_level, 1.0) * bar_w)
        cv2.rectangle(ov, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (90, 90, 90), 1)
        if filled > 0:
            bar_color = (80, 220, 80) if mic.talking else (140, 140, 140)
            cv2.rectangle(ov, (bar_x, bar_y), (bar_x + filled, bar_y + bar_h), bar_color, -1)
        thresh_x = bar_x + int(min(MIC_THRESHOLD / max_level, 1.0) * bar_w)
        cv2.line(ov, (thresh_x, bar_y - 2), (thresh_x, bar_y + bar_h + 2), (60, 60, 220), 1)
        cv2.putText(ov, f"{mic.level:.4f}", (bar_x + bar_w + 8, bar_y + bar_h),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1, cv2.LINE_AA)

    cv2.putText(ov, "Q=Quit  R=Next image",
                (10, frame.shape[0] - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 100, 100), 1)
    return ov

# ==================================================================
#  MAIN
# ==================================================================

def main():
    print("\n" + "=" * 55)
    print("  GestureCam")
    print("=" * 55)

    face_lm = hand_lm = cap = vcam = mic = None

    try:
        print("\nChecking models...")
        face_m = ensure_model(FACE_MODEL_PATH, FACE_MODEL_URL)
        hand_m = ensure_model(HAND_MODEL_PATH, HAND_MODEL_URL)

        print(f"\nLoading images from '{IMAGES_FOLDER}/'...")
        images = load_images(IMAGES_FOLDER)

        print("\nInitializing MediaPipe...")
        Base = mp.tasks.BaseOptions
        VM   = mp.tasks.vision.RunningMode

        face_lm = mp.tasks.vision.FaceLandmarker.create_from_options(
            mp.tasks.vision.FaceLandmarkerOptions(
                base_options=Base(model_asset_path=face_m),
                running_mode=VM.VIDEO,
                num_faces=1,
                min_face_detection_confidence=0.6,
                min_face_presence_confidence=0.6,
                min_tracking_confidence=0.6,
                output_face_blendshapes=True,
                output_facial_transformation_matrixes=True,
            ))

        hand_lm = mp.tasks.vision.HandLandmarker.create_from_options(
            mp.tasks.vision.HandLandmarkerOptions(
                base_options=Base(model_asset_path=hand_m),
                running_mode=VM.VIDEO,
                num_hands=2,
                min_hand_detection_confidence=HAND_CONFIDENCE,
                min_hand_presence_confidence=HAND_CONFIDENCE,
                min_tracking_confidence=0.5,
            ))

        mic = Mic()
        mic.start()

        print(f"\nOpening webcam #{WEBCAM_INDEX}...")
        # CAP_DSHOW statt Standard-Backend (MSMF): MSMF kann sich in einem
        # Hintergrund-Thread (z.B. wenn GestureCam + Soundboard gleichzeitig
        # laufen) blockierend verhalten und dabei andere Threads/Hooks
        # (z.B. den keyboard-Hook des Soundboards) mit lahmlegen.
        cap = cv2.VideoCapture(WEBCAM_INDEX, cv2.CAP_DSHOW)
        if not cap.isOpened():
            print("ERROR: Webcam not found!")
            return
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  OUTPUT_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, OUTPUT_HEIGHT)

        if USE_VIRTUAL_CAM:
            try:
                import pyvirtualcam
                vcam = pyvirtualcam.Camera(
                    width=OUTPUT_WIDTH, height=OUTPUT_HEIGHT,
                    fps=30, fmt=pyvirtualcam.PixelFormat.BGR)
                print(f"Virtual camera: {vcam.device}")
            except Exception as e:
                print(f"[INFO] Virtual camera: {e}")

        state   = "center"
        last    = "center"
        last_t  = 0.0
        idx     = 0
        t0      = time.time()

        def get_img(s):
            pool = images.get(s, [])
            if pool:
                return resize_fit(pool[idx % len(pool)], OUTPUT_WIDTH, OUTPUT_HEIGHT)
            return make_placeholder(s, OUTPUT_WIDTH, OUTPUT_HEIGHT)

        display = get_img("center")

        print("\n Priority: handsup > peace > thumbs > hi > point")
        print("           > talk > shocked > angry > eyebrows > smile_teeth > smile > sad")
        print("           > right/left/up/down > center")
        if SHOW_WINDOWS:
            print(" Q = Quit  |  R = Next image\n")
        else:
            print(" Windows disabled. Virtual cam is running. Ctrl+C = Quit\n")

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            if MIRROR_WEBCAM:
                frame = cv2.flip(frame, 1)

            ts  = int((time.time() - t0) * 1000)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mpi = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

            fr = face_lm.detect_for_video(mpi, ts)
            hr = hand_lm.detect_for_video(mpi, ts)

            face_ok      = bool(fr.face_landmarks)
            yaw = pitch  = 0.0

            if face_ok and fr.facial_transformation_matrixes:
                mat = np.array(
                    fr.facial_transformation_matrixes[0].data,
                    dtype=np.float32).reshape(4, 4)
                yaw, pitch = rot_to_euler(mat)
                if MIRROR_WEBCAM:
                    yaw = -yaw

            hand = detect_hand(hr.hand_landmarks if hr.hand_landmarks else [])
            expr = detect_expression(
                fr.face_blendshapes if face_ok else [], mic.talking)

            # Prioritaet: Hand > Mimik > Kopfrichtung
            new = hand or expr or head_direction(yaw, pitch)

            now = time.time()
            if new != state and now - last_t > DIRECTION_COOLDOWN:
                state  = new
                last_t = now
                if state != last:
                    idx     = 0
                    display = get_img(state)
                    last    = state
                    print(f"  -> {state.upper()}")

            if SHOW_WINDOWS:
                preview = cv2.resize(frame, (426, 240))
                if SHOW_DEBUG_OVERLAY:
                    preview = draw_overlay(preview, yaw, pitch, state,
                                           hand, expr, face_ok, mic)
                cv2.imshow("Preview (Q=Quit)", preview)
                cv2.imshow("GestureCam Output", display)

            if vcam:
                vcam.send(display)
                vcam.sleep_until_next_frame()

            if SHOW_WINDOWS:
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('r'):
                    pool = images.get(state, [])
                    if len(pool) > 1:
                        idx     = (idx + 1) % len(pool)
                        display = get_img(state)
                        print(f"  -> Image {idx + 1}/{len(pool)} ({state})")

    except KeyboardInterrupt:
        pass
    except Exception:
        print("\n" + "=" * 55)
        print("  CRASH - unerwarteter Fehler:")
        print("=" * 55)
        traceback.print_exc()
    finally:
        if mic:
            mic.stop()
        if cap:
            cap.release()
        cv2.destroyAllWindows()
        if face_lm:
            face_lm.close()
        if hand_lm:
            hand_lm.close()
        if vcam:
            vcam.close()
        print("\nGestureCam closed.")


if __name__ == "__main__":
    main()
