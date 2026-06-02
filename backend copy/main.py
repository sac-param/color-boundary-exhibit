from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import shutil
import time
import logging
import cv2
import numpy as np
import colorsys

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)

app = FastAPI(title="Color Boundary Exhibit Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

CAPTURE_DIR = Path("captures")
CAPTURE_DIR.mkdir(exist_ok=True)

DEBUG_DIR = Path("debug")
DEBUG_DIR.mkdir(exist_ok=True)


# originalBelong = fixed category from our predefined dice data.
# userChoice = where the user placed the dice, detected from tray position.
# logicHue = fixed artificial green-to-blue scale used later for boundary calculation.
DICE_COLORS = [
    {
        "id": 1,
        "code": "5073",
        "name": "Evening Sky",
        "hex": "#2f8dbc",
        "originalBelong": "blue",
        "logicHue": 206,
    },
    {
        "id": 2,
        "code": "5080",
        "name": "Spring Sky",
        "hex": "#1c94c2",
        "originalBelong": "blue",
        "logicHue": 202,
    },
    {
        "id": 3,
        "code": "8046",
        "name": "Rain Blue",
        "hex": "#6d98c4",
        "originalBelong": "blue",
        "logicHue": 198,
    },
    {
        "id": 4,
        "code": "5082",
        "name": "Nirvana Blue",
        "hex": "#69b1c7",
        "originalBelong": "blue",
        "logicHue": 194,
    },
    {
        "id": 5,
        "code": "5083",
        "name": "Cloud Cyan",
        "hex": "#54bac6",
        "originalBelong": "blue",
        "logicHue": 190,
    },
    {
        "id": 6,
        "code": "0411",
        "name": "Sky Blue",
        "hex": "#58b9c2",
        "originalBelong": "blue",
        "logicHue": 186,
    },
    {
        "id": 7,
        "code": "5079",
        "name": "Pure Cyan",
        "hex": "#77c5d2",
        "originalBelong": "blue",
        "logicHue": 182,
    },
    {
        "id": 8,
        "code": "0328",
        "name": "Satin Blue",
        "hex": "#75bdc9",
        "originalBelong": "blue",
        "logicHue": 178,
    },
    {
        "id": 9,
        "code": "8052",
        "name": "Glacier Water",
        "hex": "#61c1c7",
        "originalBelong": "blue",
        "logicHue": 174,
    },
    {
        "id": 10,
        "code": "5084",
        "name": "Cadmium Green",
        "hex": "#329295",
        "originalBelong": "green",
        "logicHue": 170,
    },
    {
        "id": 11,
        "code": "0475",
        "name": "Whispering View",
        "hex": "#249c9b",
        "originalBelong": "green",
        "logicHue": 166,
    },
    {
        "id": 12,
        "code": "5087",
        "name": "Dull Green",
        "hex": "#25a5a1",
        "originalBelong": "green",
        "logicHue": 162,
    },
    {
        "id": 13,
        "code": "8067",
        "name": "Forest Tales",
        "hex": "#25aaa0",
        "originalBelong": "green",
        "logicHue": 158,
    },
    {
        "id": 14,
        "code": "0391",
        "name": "Pastel",
        "hex": "#1aa991",
        "originalBelong": "green",
        "logicHue": 154,
    },
    {
        "id": 15,
        "code": "5091",
        "name": "Andaman Green",
        "hex": "#13b8a9",
        "originalBelong": "green",
        "logicHue": 150,
    },
]


def hex_to_rgb(hex_color: str):
    hex_color = hex_color.replace("#", "")
    return np.array(
        [
            int(hex_color[0:2], 16),
            int(hex_color[2:4], 16),
            int(hex_color[4:6], 16),
        ],
        dtype=np.uint8,
    )


def rgb_to_hue(rgb):
    rgb = np.array(rgb, dtype=np.float32)
    r, g, b = [float(v) for v in (rgb / 255.0)]
    h, _l, _s = colorsys.rgb_to_hls(r, g, b)
    return float(round(h * 360, 2))


def rgb_to_lab(rgb):
    rgb_patch = np.uint8([[rgb]])
    lab_patch = cv2.cvtColor(rgb_patch, cv2.COLOR_RGB2LAB)
    return lab_patch[0][0].astype(np.float32)


KNOWN_DICE = []
for dice in DICE_COLORS:
    rgb = hex_to_rgb(dice["hex"])
    KNOWN_DICE.append(
        {
            **dice,
            "rgb": rgb,
            "lab": rgb_to_lab(rgb),
            "hue": rgb_to_hue(rgb.astype(np.float32)),
        }
    )


def nearest_unused_dice(rgb, used_ids):
    lab = rgb_to_lab(rgb)
    best = None
    best_distance = float("inf")

    for dice in KNOWN_DICE:
        if dice["id"] in used_ids:
            continue

        distance = float(np.linalg.norm(lab - dice["lab"]))

        if distance < best_distance:
            best_distance = distance
            best = dice

    return best, best_distance


def detect_dice_from_image(image_path: Path):
    logger.info("Starting OpenCV detection for image: %s", image_path)

    image = cv2.imread(str(image_path))

    if image is None:
        raise ValueError(f"Could not read image: {image_path}")

    height, width = image.shape[:2]
    logger.info("Image size: width=%s height=%s", width, height)

    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

    # Detect saturated colored dice, ignoring white background and black text/borders.
    lower = np.array([0, 35, 40], dtype=np.uint8)
    upper = np.array([179, 255, 255], dtype=np.uint8)
    mask = cv2.inRange(hsv, lower, upper)

    # Clean mask.
    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _hierarchy = cv2.findContours(
        mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    logger.info("Raw contours found: %s", len(contours))

    candidates = []

    for contour in contours:
        area = cv2.contourArea(contour)
        x, y, w, h = cv2.boundingRect(contour)

        if area < 800:
            continue

        if w < 25 or h < 25:
            continue

        if w > width * 0.15 or h > height * 0.25:
            continue

        aspect = w / float(h)
        if aspect < 0.55 or aspect > 1.8:
            continue

        cx = x + w / 2
        cy = y + h / 2

        candidates.append(
            {
                "contour": contour,
                "area": area,
                "bbox": (x, y, w, h),
                "center": (cx, cy),
            }
        )

    logger.info("Filtered dice candidates: %s", len(candidates))

    # Sort top-to-bottom, left-to-right for stable logs.
    candidates.sort(key=lambda item: (item["center"][1], item["center"][0]))

    detected = []
    used_ids = set()

    debug_image = image.copy()

    for candidate in candidates:
        x, y, w, h = candidate["bbox"]
        cx, cy = candidate["center"]

        # Sample inner area to avoid dark border.
        pad_x = int(w * 0.25)
        pad_y = int(h * 0.25)

        x1 = max(x + pad_x, 0)
        y1 = max(y + pad_y, 0)
        x2 = min(x + w - pad_x, width)
        y2 = min(y + h - pad_y, height)

        roi = image[y1:y2, x1:x2]
        roi_hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)

        # Ignore white number text and black edges inside ROI.
        color_mask = cv2.inRange(
            roi_hsv,
            np.array([0, 40, 50], dtype=np.uint8),
            np.array([179, 255, 255], dtype=np.uint8),
        )

        pixels_bgr = roi[color_mask > 0]

        if len(pixels_bgr) < 20:
            logger.warning("Skipping candidate due to low color pixels")
            continue

        median_bgr = np.median(pixels_bgr, axis=0).astype(np.uint8)
        median_rgb = median_bgr[::-1]

        matched_dice, distance = nearest_unused_dice(median_rgb, used_ids)

        if matched_dice is None:
            logger.warning("No unused dice left to match")
            continue

        used_ids.add(matched_dice["id"])

        # This is the visitor's choice based on placement, not the dice's original category.
        user_choice = "green" if cx < width / 2 else "blue"

        # This is the fixed category from our predefined data.
        original_belong = str(matched_dice["originalBelong"])

        # Did the visitor place the dice in the same category as our predefined data?
        is_matched = original_belong == user_choice

        item = {
            "id": int(matched_dice["id"]),
            "code": str(matched_dice["code"]),
            "name": str(matched_dice["name"]),
            "hex": str(matched_dice["hex"]),

            # Fixed dice identity from predefined data.
            "originalBelong": original_belong,
            "logicHue": float(matched_dice["logicHue"]),
            "hue": float(matched_dice["hue"]),

            # Detected visitor action from image position.
            "userChoice": str(user_choice),
            "isMatched": bool(is_matched),

            "center": {
                "x": float(round(float(cx), 2)),
                "y": float(round(float(cy), 2)),
            },
            "bbox": {
                "x": int(x),
                "y": int(y),
                "w": int(w),
                "h": int(h),
            },
            "detectedRgb": [
                int(median_rgb[0]),
                int(median_rgb[1]),
                int(median_rgb[2]),
            ],
            "matchDistance": float(round(float(distance), 2)),
        }

        detected.append(item)

        # Debug drawing.
        original_short = "G" if original_belong == "green" else "B"
        choice_short = "G" if user_choice == "green" else "B"
        match_mark = "OK" if is_matched else "X"
        label = f'{item["id"]}:{original_short}->{choice_short} {match_mark}'

        cv2.rectangle(debug_image, (x, y), (x + w, y + h), (0, 0, 255), 3)
        cv2.putText(
            debug_image,
            label,
            (x, max(y - 8, 20)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 0, 255),
            2,
        )

    debug_path = DEBUG_DIR / f"debug_{image_path.name}"
    cv2.imwrite(str(debug_path), debug_image)

    logger.info("Final detected dice count: %s", len(detected))
    logger.info("Debug image saved: %s", debug_path)

    return detected, debug_path


@app.get("/")
def health_check():
    logger.info("GET / health check called")
    return {"status": "backend running", "api": "Color Boundary Exhibit Backend"}


@app.post("/analyze")
async def analyze_image(file: UploadFile = File(...)):
    request_start = time.time()
    logger.info("POST /analyze called")
    logger.info("Received file: filename=%s content_type=%s", file.filename, file.content_type)

    if not file.content_type or not file.content_type.startswith("image/"):
        logger.error("Invalid file type: %s", file.content_type)
        raise HTTPException(status_code=400, detail="Uploaded file must be an image")

    timestamp = int(time.time() * 1000)
    save_path = CAPTURE_DIR / f"capture_{timestamp}.png"

    try:
        with save_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        file_size = save_path.stat().st_size

        logger.info("Image saved successfully")
        logger.info("Saved path: %s", save_path)
        logger.info("File size: %s bytes", file_size)

        detected_dice, debug_path = detect_dice_from_image(save_path)

        green_choice_count = len([d for d in detected_dice if d["userChoice"] == "green"])
        blue_choice_count = len([d for d in detected_dice if d["userChoice"] == "blue"])
        matched_count = len([d for d in detected_dice if d["isMatched"]])
        mismatched_count = len([d for d in detected_dice if not d["isMatched"]])

        elapsed_ms = round((time.time() - request_start) * 1000, 2)

        logger.info("Green choice count: %s", green_choice_count)
        logger.info("Blue choice count: %s", blue_choice_count)
        logger.info("Matched count: %s", matched_count)
        logger.info("Mismatched count: %s", mismatched_count)
        logger.info("Request completed in %s ms", elapsed_ms)

        return {
            "success": True,
            "message": "Image analyzed",
            "filename": str(save_path),
            "debugImage": str(debug_path),
            "fileSizeBytes": file_size,
            "elapsedMs": elapsed_ms,
            "detectedCount": len(detected_dice),

            # Visitor placement counts.
            "greenChoiceCount": green_choice_count,
            "blueChoiceCount": blue_choice_count,

            # Kept for existing frontend compatibility.
            "greenCount": green_choice_count,
            "blueCount": blue_choice_count,

            # Predefined-category comparison.
            "matchedCount": matched_count,
            "mismatchedCount": mismatched_count,

            "detectedDice": detected_dice,
        }

    except Exception as exc:
        logger.exception("Analyze failed")
        raise HTTPException(status_code=500, detail=str(exc))