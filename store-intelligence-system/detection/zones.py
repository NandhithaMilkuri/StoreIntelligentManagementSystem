"""
Virtual store zone definitions for Brigade Road, Bangalore – Store ST1008.

Each zone has:
  - display_name  : human-readable label
  - capacity      : comfortable maximum occupancy
  - coordinates   : [x1, y1, x2, y2] as fractions of frame size (0.0–1.0)
                    so zones scale with any camera resolution
  - alert_thresholds : occupancy levels that trigger alerts
"""

from dataclasses import dataclass, field
from typing import Tuple

# ── Zone metadata dictionary ───────────────────────────────────────────────────

ZONE_DEFINITIONS: dict[str, dict] = {
    "entrance": {
        "display_name": "Entrance / Reception",
        "capacity": 15,
        "coordinates": [0.0, 0.0, 0.35, 0.5],   # top-left quadrant
        "alert_thresholds": {"warn": 0.7, "critical": 0.9},
        "color": (0, 200, 255),      # cyan – OpenCV BGR
    },
    "billing": {
        "display_name": "Billing Counter",
        "capacity": 8,
        "coordinates": [0.65, 0.5, 1.0, 1.0],  # bottom-right
        "alert_thresholds": {"warn": 0.75, "critical": 0.95},
        "color": (255, 100, 0),      # orange
    },
    "cosmetics": {
        "display_name": "Cosmetics & Makeup",
        "capacity": 20,
        "coordinates": [0.35, 0.0, 0.65, 0.5],  # top-centre
        "alert_thresholds": {"warn": 0.65, "critical": 0.85},
        "color": (255, 0, 200),      # pink
    },
    "skincare": {
        "display_name": "Skin Care",
        "capacity": 18,
        "coordinates": [0.65, 0.0, 1.0, 0.5],   # top-right
        "alert_thresholds": {"warn": 0.7, "critical": 0.9},
        "color": (0, 255, 150),      # green
    },
    "fragrance": {
        "display_name": "Fragrance & Personal Care",
        "capacity": 12,
        "coordinates": [0.0, 0.5, 0.35, 1.0],   # bottom-left
        "alert_thresholds": {"warn": 0.7, "critical": 0.9},
        "color": (150, 0, 255),      # purple
    },
    "general": {
        "display_name": "General Floor",
        "capacity": 30,
        "coordinates": [0.35, 0.5, 0.65, 1.0],  # centre-bottom
        "alert_thresholds": {"warn": 0.8, "critical": 0.95},
        "color": (200, 200, 0),      # yellow
    },
}


# ── Helper functions ───────────────────────────────────────────────────────────

def pixel_coords(zone_name: str, frame_w: int, frame_h: int) -> Tuple[int, int, int, int]:
    """Convert fractional zone coords to absolute pixel coordinates."""
    z = ZONE_DEFINITIONS[zone_name]
    x1f, y1f, x2f, y2f = z["coordinates"]
    return (
        int(x1f * frame_w),
        int(y1f * frame_h),
        int(x2f * frame_w),
        int(y2f * frame_h),
    )


def point_in_zone(cx: float, cy: float, zone_name: str) -> bool:
    """Return True if normalised point (cx, cy) lies within the zone."""
    x1, y1, x2, y2 = ZONE_DEFINITIONS[zone_name]["coordinates"]
    return x1 <= cx <= x2 and y1 <= cy <= y2


def get_zone_for_point(cx: float, cy: float) -> str:
    """Return the name of the zone containing the normalised point, or 'general'."""
    for name in ZONE_DEFINITIONS:
        if name == "general":
            continue
        if point_in_zone(cx, cy, name):
            return name
    return "general"
