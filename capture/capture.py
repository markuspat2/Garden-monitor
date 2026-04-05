"""
Garden Monitor — Webcam Capture Script (Component 1)
Designed to run via Windows Task Scheduler.

Usage:
    python capture.py                  # use defaults
    python capture.py --camera 1       # use camera index 1
    python capture.py --no-archive     # skip timestamped archive
    python capture.py --output C:\garden\latest.jpg
"""

import cv2
import os
import sys
import argparse
import logging
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuration defaults — override via CLI args or environment variables
# ---------------------------------------------------------------------------
DEFAULT_OUTPUT = os.environ.get("GARDEN_LATEST", r"C:\garden\latest.jpg")
DEFAULT_ARCHIVE_DIR = os.environ.get("GARDEN_ARCHIVE", r"C:\garden\archive")
DEFAULT_CAMERA_INDEX = int(os.environ.get("GARDEN_CAMERA", "0"))
JPEG_QUALITY = 92          # 0–100
WARMUP_FRAMES = 5          # discard frames while camera auto-adjusts
LOG_FILE = os.path.join(os.path.dirname(__file__), "capture.log")

# ---------------------------------------------------------------------------
# Logging — writes to both console and a rotating log file beside the script
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
    ],
)
log = logging.getLogger("garden-capture")


def parse_args():
    p = argparse.ArgumentParser(description="Capture a single frame from a USB webcam.")
    p.add_argument("--camera", type=int, default=DEFAULT_CAMERA_INDEX,
                   help="OpenCV camera index (default: %(default)s)")
    p.add_argument("--output", default=DEFAULT_OUTPUT,
                   help="Path for latest.jpg (default: %(default)s)")
    p.add_argument("--archive-dir", default=DEFAULT_ARCHIVE_DIR,
                   help="Directory for timestamped archive images (default: %(default)s)")
    p.add_argument("--no-archive", action="store_true",
                   help="Skip saving a timestamped archive copy")
    p.add_argument("--quality", type=int, default=JPEG_QUALITY,
                   help="JPEG quality 0-100 (default: %(default)s)")
    p.add_argument("--warmup", type=int, default=WARMUP_FRAMES,
                   help="Warmup frames to discard (default: %(default)s)")
    return p.parse_args()


def ensure_dir(path: str):
    """Create directory (and parents) if it does not exist."""
    Path(path).mkdir(parents=True, exist_ok=True)


def open_camera(index: int) -> cv2.VideoCapture:
    """Open camera; raises RuntimeError if it cannot be opened."""
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)   # CAP_DSHOW = faster init on Windows
    if not cap.isOpened():
        # Fallback: try without backend flag (works on Linux / WSL too)
        cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        raise RuntimeError(f"Camera index {index} could not be opened. "
                           "Check USB connection and camera index.")
    return cap


def capture_frame(cap: cv2.VideoCapture, warmup: int) -> any:
    """Discard warmup frames then return a single good frame."""
    for i in range(warmup):
        ok, _ = cap.read()
        if not ok:
            raise RuntimeError(f"Camera stopped responding during warmup (frame {i}).")
    ok, frame = cap.read()
    if not ok or frame is None:
        raise RuntimeError("Camera returned an empty frame.")
    return frame


def save_image(frame, path: str, quality: int):
    """Write frame to *path* as JPEG with given quality."""
    ensure_dir(str(Path(path).parent))
    encode_params = [cv2.IMWRITE_JPEG_QUALITY, quality]
    ok, buf = cv2.imencode(".jpg", frame, encode_params)
    if not ok:
        raise RuntimeError("cv2.imencode failed — frame could not be encoded.")
    tmp_path = path + ".tmp"
    with open(tmp_path, "wb") as f:
        f.write(buf.tobytes())
    # Atomic-ish replace so the web app never reads a half-written file
    if os.path.exists(path):
        os.replace(tmp_path, path)
    else:
        os.rename(tmp_path, path)


def main():
    args = parse_args()

    log.info("=== Garden capture starting ===")
    log.info("Camera index : %d", args.camera)
    log.info("Output path  : %s", args.output)

    cap = None
    exit_code = 0

    try:
        # --- Open camera ---
        log.info("Opening camera …")
        cap = open_camera(args.camera)
        log.info("Camera opened.")

        # --- Capture ---
        log.info("Capturing frame (warmup=%d) …", args.warmup)
        frame = capture_frame(cap, args.warmup)
        h, w = frame.shape[:2]
        log.info("Frame captured: %dx%d pixels.", w, h)

        # --- Save latest.jpg ---
        save_image(frame, args.output, args.quality)
        log.info("Saved latest image: %s", args.output)

        # --- Save timestamped archive ---
        if not args.no_archive:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            archive_path = os.path.join(args.archive_dir, f"garden_{ts}.jpg")
            save_image(frame, archive_path, args.quality)
            log.info("Saved archive image: %s", archive_path)

    except RuntimeError as exc:
        log.error("Capture failed: %s", exc)
        exit_code = 1
    except PermissionError as exc:
        log.error("Permission denied writing image: %s", exc)
        exit_code = 2
    except Exception as exc:
        log.exception("Unexpected error: %s", exc)
        exit_code = 3
    finally:
        if cap is not None:
            cap.release()
            log.info("Camera released.")

    log.info("=== Garden capture finished (exit %d) ===", exit_code)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
