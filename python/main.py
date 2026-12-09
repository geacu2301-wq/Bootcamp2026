"""
Hand Gesture Symbols (MediaPipe) - Arduino App Lab app for Arduino UNO Q
=========================================================================
Recognizes numbers 0-9, ASL letters (B F I L O U V W Y) and gestures (thumbs up / down, OK,
peace, rock, I love you, call me...) from MediaPipe's 21 hand points, shows them on a web page
(port 7000) and draws the symbol on the UNO Q's LED matrix.

Two ways to get the hand points:
  * "usb"     - USB camera on the board, MediaPipe runs on the board (if the board's CPU can run it).
  * "browser" - laptop webcam; MediaPipe runs in the browser (assets/libs/mediapipe) and the page
                sends only the 21 points (~15 times per second). The board classifies them, sends
                the result back and drives the LED matrix. Works even when MediaPipe can't run
                on the board.
The recognizer (gestures.py) is the same file as in the PC version.
"""
import cv2_compat  # noqa: F401  - must stay first: mediapipe's OpenCV can't load on the board (no libGL)
import base64
import os
import threading
import time

import cv2
import numpy as np

from arduino.app_bricks.web_ui import WebUI
from arduino.app_peripherals.camera import Camera
from arduino.app_utils import App, Bridge, Frame, Logger

from gestures import Smoother, glyph_matrix, guide
from hand_landmarks import HandTracker, download_hand_model, draw_hand

logger = Logger("HandGesture")

FRAME_W = 640
MAX_UI_FPS = 8
SMOOTH_FRAMES = 7
MODELS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models")

ui = WebUI()
state = {"mode": "usb", "camera": "starting", "error": None, "fps": 0.0, "model": "loading", "model_error": None}
camera = None
camera_lock = threading.Lock()
tracker = None
smoother = Smoother(SMOOTH_FRAMES)
smoother_lock = threading.Lock()


# --------------------------------------------------------------------------
# LED matrix (8 x 13): the glyph of the current gesture, through the Bridge
# --------------------------------------------------------------------------
_shown_glyph = "unset"


def show_on_matrix(gesture):
    global _shown_glyph
    glyph = gesture["glyph"] if gesture else "-"
    if glyph == _shown_glyph:
        return
    _shown_glyph = glyph
    arr = np.array(glyph_matrix(glyph), dtype=np.uint8) * 7   # 0..7, the sketch uses 3 grayscale bits

    def _go():
        try:
            Bridge.call("draw", Frame(arr).to_bytes())
        except Exception as e:  # noqa: BLE001
            logger.debug(f"Bridge draw: {e}")
    threading.Thread(target=_go, daemon=True).start()


def publish(gesture, extra=None):
    """Result -> web page (all open pages) + LED matrix."""
    show_on_matrix(gesture)
    ui.send_message("state", {
        "gesture": gesture, "matrix": glyph_matrix(gesture["glyph"]) if gesture else None,
        **state, "fps": round(state["fps"], 1), **(extra or {}),
    })


# --------------------------------------------------------------------------
# Board camera + board MediaPipe ("usb" mode)
# --------------------------------------------------------------------------
def load_tracker():
    """Load MediaPipe on the board. The probe in hand_landmarks.py finds out first, in a child
    process, whether the board's CPU can run it."""
    global tracker
    try:
        tracker = HandTracker(download_hand_model(MODELS_DIR, log=logger.info))
        state.update(model="ready", model_error=None)
        logger.info("MediaPipe hand landmarker ready on the board")
    except Exception as e:  # noqa: BLE001
        state.update(model="error", model_error=f"{type(e).__name__}: {e}")
        logger.warning(f"Board MediaPipe unavailable ({state['model_error']}). "
                       "Use the laptop camera: MediaPipe then runs in the browser.")


def start_usb():
    global camera
    with camera_lock:
        stop_camera_locked()
        state.update(mode="usb", camera="starting", error=None)
        try:
            cam = Camera(resolution=(640, 480), fps=15)
            cam.start()
            camera = cam
            state.update(camera="connected")
            logger.info("USB camera started")
        except Exception as e:  # noqa: BLE001
            state.update(camera="error", error=f"No USB camera on the board ({type(e).__name__}). "
                                               "Plug one in, or use 💻 the laptop camera.")
            logger.info(state["error"])


def stop_camera_locked():
    global camera
    if camera is not None:
        try:
            camera.stop()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Stopping camera: {e}")
        camera = None


def vision_loop():
    last_ui, t_prev = 0.0, time.time()
    while True:
        if state["mode"] != "usb":
            time.sleep(0.1)
            continue
        frame = None
        if camera is not None:
            try:
                frame = camera.capture()
            except Exception as e:  # noqa: BLE001
                logger.debug(f"capture: {e}")
        now = time.time()
        if frame is None:
            if now - last_ui > 0.5:
                last_ui = now
                publish(None)
            time.sleep(0.05)
            continue

        if frame.ndim == 2:
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        elif frame.shape[2] == 4:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        h, w = frame.shape[:2]
        if w != FRAME_W:
            frame = cv2.resize(frame, (FRAME_W, int(h * FRAME_W / w)))
        frame = cv2.flip(frame, 1)  # mirror, feels natural in front of the camera

        points = tracker.detect(frame, now * 1000) if tracker is not None else None
        with smoother_lock:
            gesture, up = smoother.update(points, frame.shape[1] / frame.shape[0])

        state["fps"] = 0.9 * state["fps"] + 0.1 / max(1e-3, now - t_prev)
        t_prev = now
        if now - last_ui < 1.0 / MAX_UI_FPS:
            show_on_matrix(gesture)
            continue
        last_ui = now

        if points is not None:
            draw_hand(frame, points, up)
        ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            ui.send_message("frame", {"img": base64.b64encode(jpg.tobytes()).decode()})
        publish(gesture)


# --------------------------------------------------------------------------
# Laptop webcam, MediaPipe in the browser ("browser" mode): the page sends 21 points
# --------------------------------------------------------------------------
_last_points = {"t": 0.0, "fps_t": time.time(), "n": 0}


def on_landmarks(sid, data):
    if state["mode"] != "browser":
        return
    pts = (data or {}).get("points")
    points = None
    if isinstance(pts, list) and len(pts) == 21:
        try:
            points = [(float(q[0]), float(q[1]), float(q[2]) if len(q) > 2 else 0.0) for q in pts]
        except (TypeError, ValueError, IndexError):
            points = None
    try:
        aspect = min(3.0, max(0.3, float((data or {}).get("aspect") or 1.0)))
    except (TypeError, ValueError):
        aspect = 1.0
    with smoother_lock:
        gesture, _up = smoother.update(points, aspect)
    now = time.time()
    _last_points["t"] = now
    _last_points["n"] += 1
    if now - _last_points["fps_t"] >= 1.0:
        state["fps"] = _last_points["n"] / (now - _last_points["fps_t"])
        _last_points.update(fps_t=now, n=0)
    publish(gesture)


def browser_watchdog():
    """If the page stops sending points (tab closed), clear the result."""
    while True:
        time.sleep(1.0)
        if state["mode"] == "browser" and _last_points["t"] and time.time() - _last_points["t"] > 2.0:
            _last_points["t"] = 0.0
            with smoother_lock:
                smoother.hist.clear()
            state["fps"] = 0.0
            publish(None)


# --------------------------------------------------------------------------
# Messages from the web page
# --------------------------------------------------------------------------
def on_hello(sid, data):
    ui.send_message("info", {"platform": "unoq", "guide": guide(), "mode": state["mode"]}, room=sid)


def on_set_camera(sid, data):
    mode = (data or {}).get("mode", "usb")
    logger.info(f"Camera mode requested: {mode}")
    if mode == "browser":
        with camera_lock:
            stop_camera_locked()             # free the board's CPU and camera
            state.update(mode="browser", camera="browser", error=None, fps=0.0)
        with smoother_lock:
            smoother.hist.clear()
    elif mode == "usb":
        threading.Thread(target=start_usb, daemon=True).start()


ui.on_message("hello", on_hello)
ui.on_message("set_camera", on_set_camera)
ui.on_message("landmarks", on_landmarks)

show_on_matrix(None)
threading.Thread(target=load_tracker, daemon=True).start()
threading.Thread(target=start_usb, daemon=True).start()
threading.Thread(target=vision_loop, daemon=True).start()
threading.Thread(target=browser_watchdog, daemon=True).start()
App.run()
