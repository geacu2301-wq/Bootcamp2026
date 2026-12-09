"""
Finger counting from MediaPipe hand landmarks (same hand tracker as the
"ASL Hand Landmarks" app). Works on any background, no colour tuning.

Landmarks (21 points): 0 wrist; thumb 1-4; index 5-8; middle 9-12; ring 13-16; pinky 17-20
(for each finger: knuckle (MCP), PIP, DIP, tip).
"""
import math
import os
import subprocess
import sys
import urllib.request

HAND_MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
                  "hand_landmarker/float16/1/hand_landmarker.task")
HAND_CONNECTIONS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
                    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
                    (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
TIPS = (4, 8, 12, 16, 20)


def _d(a, b):
    return math.dist(a[:2], b[:2])


def fingers_up(p):
    """p: 21 (x, y[, z]) points. Returns 5 booleans: thumb, index, middle, ring, pinky.
    Uses distances only, so it works whatever the hand's rotation or size."""
    palm = max(_d(p[0], p[9]), 1e-6)                 # wrist -> middle knuckle
    up = []
    # Thumb: tip far from the index knuckle and farther from the pinky knuckle than its IP joint
    up.append(_d(p[4], p[5]) > 0.55 * palm and _d(p[4], p[17]) > _d(p[3], p[17]))
    # Other fingers: tip farther from the wrist than the PIP joint (a folded finger curls back)
    for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)):
        up.append(_d(p[tip], p[0]) > 1.15 * _d(p[pip], p[0]) and _d(p[tip], p[mcp]) > 0.5 * palm)
    return up


NAMED = {
    (False, False, False, False, False): "Fist ✊",
    (True, False, False, False, False): "Thumbs up 👍",
    (False, True, False, False, False): "One ☝️",
    (False, True, True, False, False): "Peace ✌️",
    (False, True, False, False, True): "Rock 🤘",
    (True, True, False, False, True): "I love you 🤟",
    (True, False, False, False, True): "Call me 🤙",
    (True, True, False, False, False): "L shape",
    (True, True, True, True, True): "Open palm 🖐️",
}
COUNT_NAMES = {0: "Zero", 1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}


def gesture_name(up):
    return NAMED.get(tuple(up), COUNT_NAMES[sum(up)])


def download_hand_model(models_dir, log=print):
    path = os.path.join(models_dir, "hand_landmarker.task")
    if not (os.path.exists(path) and os.path.getsize(path) > 0):
        os.makedirs(models_dir, exist_ok=True)
        log(f"Downloading {HAND_MODEL_URL}")
        urllib.request.urlretrieve(HAND_MODEL_URL, path + ".part")
        os.replace(path + ".part", path)
    return path


_PROBE = """
import sys
sys.path.insert(0, sys.argv[2])
import cv2_compat  # noqa: F401  - same OpenCV workaround as main.py
import numpy as np, mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision
opts = vision.HandLandmarkerOptions(base_options=mp_python.BaseOptions(model_asset_path=sys.argv[1]),
                                    running_mode=vision.RunningMode.VIDEO, num_hands=1)
lm = vision.HandLandmarker.create_from_options(opts)
lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((64, 64, 3), np.uint8)), 1)
"""


def check_mediapipe(task_path):
    """Run MediaPipe once in a child process. Its prebuilt wheel can abort the whole
    process on CPUs without some ARMv8.2 features (the UNO Q's Cortex-A53), which no
    try/except can catch - so find out here, where a crash only kills the child."""
    r = subprocess.run([sys.executable, "-c", _PROBE, task_path, os.path.dirname(os.path.abspath(__file__))], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        lines = (r.stderr or r.stdout).strip().splitlines()
        raise RuntimeError(f"MediaPipe cannot run on this board (exit {r.returncode}): "
                           f"{lines[0].strip() if lines else 'no output'}")


class HandTracker:
    """MediaPipe Hand Landmarker in VIDEO mode."""

    def __init__(self, task_path):
        check_mediapipe(task_path)
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        self.mp = mp
        opts = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=task_path),
            running_mode=vision.RunningMode.VIDEO, num_hands=1,
            min_hand_detection_confidence=0.5, min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5)
        self.lm = vision.HandLandmarker.create_from_options(opts)
        self.last_ts = 0

    def detect(self, bgr, ts_ms):
        """Returns 21 (x, y, z) normalized points, or None."""
        import cv2

        ts_ms = max(int(ts_ms), self.last_ts + 1)
        self.last_ts = ts_ms
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        res = self.lm.detect_for_video(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb), ts_ms)
        if not res.hand_landmarks:
            return None
        return [(q.x, q.y, q.z) for q in res.hand_landmarks[0]]


def draw_hand(img, points, up):
    import cv2

    h, w = img.shape[:2]
    xy = [(int(x * w), int(y * h)) for x, y, *_ in points]
    for a, b in HAND_CONNECTIONS:
        cv2.line(img, xy[a], xy[b], (255, 180, 0), 2, cv2.LINE_AA)
    for i, q in enumerate(xy):
        cv2.circle(img, q, 4, (255, 255, 255), -1, cv2.LINE_AA)
    for f, tip in enumerate(TIPS):                   # raised fingertips in green, folded in red
        cv2.circle(img, xy[tip], 9, (0, 220, 0) if up[f] else (0, 0, 230), -1, cv2.LINE_AA)
