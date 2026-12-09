"""
Hand gesture recognizer from MediaPipe hand landmarks (21 points).
Shared by the PC version and the Arduino UNO Q version.

  classify(points) -> {
      "id": "ok", "emoji": "👌", "name_en": "OK", "name_vi": "OK",
      "number": 9 or None, "letter": "F" or None,
      "fingers": [thumb, index, middle, ring, pinky] (True = raised),
      "glyph": what the 8x13 LED matrix shows ("9", "F", "up", "heart"...)
  }

Landmarks: 0 wrist; thumb 1-4; index 5-8; middle 9-12; ring 13-16; pinky 17-20
(each finger: knuckle MCP, PIP, DIP, tip). Image y grows downwards.
Rules use distances relative to the palm size, so they work at any hand size/rotation.
"""
import math

FINGER_TIPS = (4, 8, 12, 16, 20)


def _d(a, b):
    return math.dist(a[:2], b[:2])


def fingers_up(p):
    """[thumb, index, middle, ring, pinky]: True when the finger is raised."""
    palm = max(_d(p[0], p[9]), 1e-6)
    up = [_d(p[4], p[5]) > 0.55 * palm and _d(p[4], p[17]) > _d(p[3], p[17])]
    for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)):
        up.append(_d(p[tip], p[0]) > 1.15 * _d(p[pip], p[0]) and _d(p[tip], p[mcp]) > 0.5 * palm)
    return up


def _touch(p, a, b, palm, k=0.32):
    """True when landmarks a and b touch (e.g. thumb tip and a fingertip)."""
    return _d(p[a], p[b]) < k * palm


def _thumb_direction(p):
    """'up', 'down' or 'side' for an extended thumb (from its base to its tip)."""
    dx, dy = p[4][0] - p[2][0], p[4][1] - p[2][1]
    if abs(dy) > 1.2 * abs(dx):
        return "up" if dy < 0 else "down"
    return "side"


# id: (emoji, English name, Vietnamese name, number, ASL letter, LED glyph)
GESTURES = {
    "fist":     ("✊", "Fist", "Nắm tay", 0, None, "0"),
    "o":        ("👌", "O shape", "Chữ O", 0, "O", "O"),
    "like":     ("👍", "Thumbs up", "Like", None, None, "up"),
    "dislike":  ("👎", "Thumbs down", "Dislike", None, None, "down"),
    "thumb":    ("👉", "Thumb out", "Ngón cái", None, None, "right"),
    "one":      ("☝️", "One", "Số một", 1, None, "1"),
    "pinky":    ("ℹ️", "Pinky up (I)", "Ngón út (I)", None, "I", "I"),
    "v":        ("✌️", "Peace (V)", "Chiến thắng (V)", 2, "V", "V"),
    "u":        ("✌️", "Two fingers together (U)", "Hai ngón khép (U)", 2, "U", "U"),
    "l":        ("👆", "L shape", "Chữ L", None, "L", "L"),
    "three_w":  ("3️⃣", "Three (W)", "Số ba (W)", 3, "W", "3"),
    "three":    ("3️⃣", "Three (thumb out)", "Số ba (có ngón cái)", 3, None, "3"),
    "four":     ("🖖", "Four (B)", "Số bốn (B)", 4, "B", "4"),
    "five":     ("🖐️", "Open palm", "Xoè tay", 5, None, "5"),
    "seven":    ("7️⃣", "Seven (thumb on ring)", "Số bảy (cái chạm áp út)", 7, None, "7"),
    "eight":    ("8️⃣", "Eight (thumb on middle)", "Số tám (cái chạm giữa)", 8, None, "8"),
    "ok":       ("👌", "OK / Nine (F)", "OK / Số chín (F)", 9, "F", "ok"),
    "rock":     ("🤘", "Rock", "Rock (sừng)", None, None, "rock"),
    "ily":      ("🤟", "I love you", "Yêu bạn (I love you)", None, None, "heart"),
    "call":     ("🤙", "Six / Call me (Y)", "Số sáu / Gọi điện (Y)", 6, "Y", "6"),
}
# For the "guide" on the web page, in a teaching-friendly order
GUIDE_ORDER = ["fist", "one", "v", "three_w", "four", "five", "call", "seven", "eight", "ok",
               "like", "dislike", "rock", "ily", "l", "u", "three", "o", "pinky", "thumb"]


def _result(gid, up):
    emoji, en, vi, number, letter, glyph = GESTURES[gid]
    return {"id": gid, "emoji": emoji, "name_en": en, "name_vi": vi, "number": number,
            "letter": letter, "fingers": list(up), "glyph": glyph}


def classify(p):
    """p: 21 points (x, y[, z]) in image coordinates (any scale). Returns a dict (see top)."""
    palm = max(_d(p[0], p[9]), 1e-6)
    up = fingers_up(p)
    t, i, m, r, k = up

    # Thumb touching a fingertip, with the other fingers raised (ASL 6-9 / OK)
    if m and r and k and _touch(p, 4, 8, palm):
        return _result("ok", up)
    if i and m and k and not r and _touch(p, 4, 16, palm):
        return _result("seven", up)
    if i and r and k and not m and _touch(p, 4, 12, palm):
        return _result("eight", up)
    # O: index and middle tips curled onto the thumb tip
    if not (m and r and k) and _touch(p, 4, 8, palm, 0.25) and _touch(p, 4, 12, palm, 0.35) \
            and _d(p[8], p[0]) > 1.0 * palm:
        return _result("o", up)

    key = (t, i, m, r, k)
    if key == (False, False, False, False, False):
        return _result("fist", up)
    if key == (True, False, False, False, False):
        return _result({"up": "like", "down": "dislike"}.get(_thumb_direction(p), "thumb"), up)
    if key == (False, True, False, False, False):
        return _result("one", up)
    if key == (False, False, False, False, True):
        return _result("pinky", up)
    if key == (False, True, True, False, False):
        spread = _d(p[8], p[12]) / palm
        return _result("v" if spread > 0.35 else "u", up)
    if key == (True, True, False, False, False):
        return _result("l", up)
    if key == (False, True, True, True, False):
        return _result("three_w", up)
    if key == (True, True, True, False, False):
        return _result("three", up)
    if key == (False, True, True, True, True):
        return _result("four", up)
    if key == (True, True, True, True, True):
        return _result("five", up)
    if key == (False, True, False, False, True):
        return _result("rock", up)
    if key == (True, True, False, False, True):
        return _result("ily", up)
    if key == (True, False, False, False, True):
        return _result("call", up)
    # anything else: just the number of raised fingers
    n = sum(up)
    gid = {0: "fist", 1: "one", 2: "v", 3: "three", 4: "four", 5: "five"}[n]
    res = _result(gid, up)
    res.update(emoji="✋", name_en=f"{n} finger(s)", name_vi=f"{n} ngón", letter=None, glyph=str(n))
    return res


# --------------------------------------------------------------------------
# LED glyphs for the UNO Q's 8 x 13 matrix (5x7 characters, 8x8 icons), centered
# --------------------------------------------------------------------------
FONT = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
}
ICONS = {
    "up":    ["00011000", "00111100", "01111110", "11011011", "00011000", "00011000", "00011000", "00011000"],
    "down":  ["00011000", "00011000", "00011000", "00011000", "11011011", "01111110", "00111100", "00011000"],
    "right": ["00001000", "00001100", "11111110", "11111111", "11111110", "00001100", "00001000", "00000000"],
    "heart": ["00000000", "01100110", "11111111", "11111111", "11111111", "01111110", "00111100", "00011000"],
    "ok":    ["00000000", "00000001", "00000011", "00000110", "11001100", "01111000", "00110000", "00000000"],
    "rock":  ["10000001", "10000001", "10000001", "11000011", "11111111", "11111111", "01111110", "00111100"],
}


def glyph_matrix(glyph):
    """8 rows x 13 columns of 0/1 for the LED matrix."""
    rows = ICONS.get(glyph) or FONT.get(glyph) or FONT["-"]
    width, height = len(rows[0]), len(rows)
    left, top = (13 - width) // 2, (8 - height) // 2
    m = [[0] * 13 for _ in range(8)]
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == "1":
                m[top + y][left + x] = 1
    return m


# --------------------------------------------------------------------------
# Helpers shared by the PC and UNO Q apps
# --------------------------------------------------------------------------
def guide():
    """List of gestures for the page's guide grid."""
    out = []
    for gid in GUIDE_ORDER:
        emoji, en, vi, number, letter, _glyph = GESTURES[gid]
        out.append({"id": gid, "emoji": emoji, "name_en": en, "name_vi": vi, "number": number, "letter": letter})
    return out


class Smoother:
    """Majority vote over the last N results, so the answer doesn't flicker."""

    def __init__(self, n=7):
        from collections import deque
        self.hist = deque(maxlen=n)
        self.last = {}

    def update(self, points, aspect=1.0):
        """points: 21 MediaPipe points normalized to 0..1; aspect: image width / height
        (normalized x is stretched by it, so it is undone before measuring distances)."""
        if points is not None and aspect != 1.0:
            points = [(q[0] * aspect, q[1]) + tuple(q[2:]) for q in points]
        res = classify(points) if points is not None else None
        key = res["id"] + str(res["number"]) if res else None
        if res:
            self.last[key] = res
        self.hist.append(key)
        best = max(set(self.hist), key=lambda k: (list(self.hist).count(k), k == key))
        return self.last.get(best) if best else None, (res["fingers"] if res else None)
