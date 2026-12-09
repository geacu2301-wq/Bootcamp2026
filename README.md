# ✋ Hand Gesture Symbols (MediaPipe) for Arduino UNO Q

Numbers, ASL letters and hand gestures (👍 👎 👌 ✌️ 🤘 🤟 🤙 …) from MediaPipe's 21 hand points.
The web page (port 7000) shows the video, a big symbol, the number and letter, which fingers are up,
a gesture guide, and the same picture that the **UNO Q's LED matrix** draws.

## What it recognizes

One hand, palm facing the camera. Every gesture shows its **symbol**, its **number** and/or **ASL
letter**, and a picture on the LED matrix.

| Gesture | How to make it | Number | Letter | LED matrix |
|---|---|---|---|---|
| ✊ Fist | all fingers folded | **0** | | 0 |
| ☝️ One | index up | **1** | | 1 |
| ✌️ Peace | index + middle up, apart | **2** | **V** | V |
| ✌️ Fingers together | index + middle up, touching | **2** | **U** | U |
| 3️⃣ Three | index + middle + ring up (thumb holds the pinky) | **3** | **W** | 3 |
| 3️⃣ Three (thumb out) | thumb + index + middle up | **3** | | 3 |
| 🖖 Four | four fingers up, thumb folded | **4** | **B** | 4 |
| 🖐️ Open palm | all five up | **5** | | 5 |
| 🤙 Six / Call me | thumb + pinky out | **6** | **Y** | 6 |
| 7️⃣ Seven | thumb touches the **ring** tip, other three up | **7** | | 7 |
| 8️⃣ Eight | thumb touches the **middle** tip, other three up | **8** | | 8 |
| 👌 OK / Nine | thumb touches the **index** tip, other three up | **9** | **F** | OK icon |
| 👍 Like | fist, thumb pointing **up** | | | arrow up |
| 👎 Dislike | fist, thumb pointing **down** | | | arrow down |
| 👉 Thumb out | fist, thumb sideways | | | arrow |
| 🤘 Rock | index + pinky up | | | horns |
| 🤟 I love you | thumb + index + pinky up | | | heart |
| 👆 L shape | thumb + index out | | **L** | L |
| 👌 O shape | all fingertips curled onto the thumb | **0** | **O** | O |
| ℹ️ Pinky | pinky up only | | **I** | I |

7, 8 and 9 follow ASL counting. The ASL handshape for 6 is the same as W, so this app uses 🤙 for 6.
Other finger combinations show the number of raised fingers. The result is smoothed over 7 frames,
so hold a gesture for about half a second. **All the rules are in `gestures.py`** (about 200 lines,
easy to edit for a hackathon; the PC version uses the same file: add a gesture = one line in `GESTURES` + one `if` in `classify`).

## Two camera modes (buttons under the video)

| Button | Camera | Who runs MediaPipe | Notes |
|---|---|---|---|
| **🔌 USB camera (board processes)** | USB webcam on the UNO Q | the board (Python) | Used at start. Needs MediaPipe to run on the board's CPU. |
| **💻 Laptop camera (browser processes)** | laptop webcam | the browser (MediaPipe JS) | The page sends only the 21 hand points (~15/s) to the board. The board recognizes the gesture, sends the result back and draws it on the LED matrix. **Works even if MediaPipe can't run on the board.** |

- **Board can't run MediaPipe:** the page says so in red and suggests the laptop camera. The board's
  MediaPipe wheel can crash on the Cortex-A53, so `hand_landmarks.py` first tests it in a child process.
- **Offline:** the browser files are in `assets/libs/mediapipe` (about 23 MB: bundle, wasm, model), so
  laptop mode needs no internet. If they are missing, the page loads them from the jsDelivr CDN.
- **Browser setting for the laptop camera (once):** browsers only allow the camera on `https` or
  `localhost`. In Chrome/Edge/Brave, open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`,
  add the page address (e.g. `http://uno-q.local:7000`), set it to **Enabled** and **Relaunch**. The
  page shows this hint if it is needed.

## Run
1. Copy the folder into `~/ArduinoApps` on the board (or import it in App Lab).
2. Press **Run** in App Lab. The first run installs `mediapipe` from `python/requirements.txt` (a few
   minutes, needs internet).
3. Open `http://<board-name>.local:7000` on the laptop.
4. **Presentation mode:** the **🎬** button or the **P** key. **VI / EN** switches the language.

## Files
| Path | What it does |
|---|---|
| `python/gestures.py` | **Recognizer**: gesture table, rules, LED pictures (same file as the PC version) |
| `python/main.py` | Camera modes, board MediaPipe loop, receives hand points from the browser, LED matrix, web messages |
| `python/hand_landmarks.py` | MediaPipe hand tracker for the board (with the crash-safe check) + drawing |
| `python/cv2_compat.py` | Must stay the **first import** in `main.py`: makes mediapipe use the board's OpenCV (avoids `libGL.so.1`) |
| `assets/index.html` | Web page (guide, LED preview, presentation mode, laptop camera + MediaPipe JS) |
| `assets/libs/mediapipe/` | MediaPipe Tasks Vision for the browser (Apache 2.0) + `hand_landmarker.task` |
| `sketch/sketch.ino` | Receives a 104-pixel frame over the Bridge (`draw`) and shows it on the LED matrix |
| `models/hand_landmarker.task` | Hand model for the board's MediaPipe |

## Messages (Socket.IO through the WebUI brick)
| Direction | Name | Content |
|---|---|---|
| page → board | `hello` | ask for `info` (platform, gesture guide) |
| page → board | `set_camera` | `{mode: "usb" \| "browser"}` |
| page → board | `landmarks` | `{points: 21 × [x, y, z] (0..1, mirrored), aspect: width/height}` or `{points: null}` |
| board → page | `frame` | `{img: base64 JPEG}` (USB mode only) |
| board → page | `state` | `{gesture: {id, emoji, name_en, name_vi, number, letter, fingers, glyph}, matrix: 8×13, camera, model, fps, ...}` |

## Troubleshooting
| Symptom | Fix |
|---|---|
| "No USB camera on the board" | Plug in a UVC webcam, or use 💻 the laptop camera. |
| Red note "MediaPipe can't run on the board" | Use 💻 the laptop camera. Everything else (recognition on the board, LED matrix) still works. |
| Laptop camera: yellow note about the browser setting | Do the one-time `chrome://flags` setting above. |
| "Camera blocked" | Allow the camera in the address bar (in Brave also turn off Shields for the page). |
| Wrong gesture | Palm toward the camera, whole hand in the picture, good light; hold it ~0.5 s. For 7/8/9 make the thumb clearly touch the fingertip. |
| LED matrix does nothing | Check that the sketch compiled and uploaded (App Lab console). |
