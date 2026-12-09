"""
Make `import cv2` work on the Arduino UNO Q when mediapipe is installed.

`mediapipe` depends on `opencv-contrib-python`, the desktop build of OpenCV.
App Lab installs it into the app's virtual environment (/app/.cache/.venv),
where it hides the board's own OpenCV, and it fails to load because the
container has no libGL:  "ImportError: libGL.so.1: cannot open shared object file".

Import this module BEFORE anything imports cv2. If the virtual-environment
OpenCV cannot load, it loads the board's built-in OpenCV (headless, from the
App Lab image) instead. Everything that imports cv2 afterwards gets that one.
"""
import sys


def _purge_cv2():
    for name in [m for m in list(sys.modules) if m == "cv2" or m.startswith("cv2.")]:
        del sys.modules[name]
    # OpenCV's loader sets this flag and only clears it on success; left over from a
    # failed import, it makes the next import fail with "recursion is detected".
    if hasattr(sys, "OpenCV_LOADER"):
        del sys.OpenCV_LOADER


def load():
    try:
        import cv2  # noqa: F401
        return "venv-or-system"
    except ImportError as first_error:
        venv = sys.prefix
        if sys.prefix == sys.base_prefix:          # not in a virtual environment: nothing else to try
            raise
        _purge_cv2()
        saved = list(sys.path)
        try:
            sys.path[:] = [p for p in saved if not p.startswith(venv)]
            import cv2  # noqa: F401,F811          # the board's own OpenCV
        except ImportError:
            _purge_cv2()
            raise first_error
        finally:
            added = [p for p in sys.path if p not in saved]   # keep paths OpenCV added for itself
            sys.path[:] = saved + added
        print(f"[cv2_compat] venv OpenCV unusable ({first_error}); using the board's OpenCV {cv2.__version__}")
        return "system"


SOURCE = load()
