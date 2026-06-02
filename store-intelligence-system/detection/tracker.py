"""
Simple IoU-based multi-person tracker.

Assigns stable person_ids across frames without requiring deep-learning
re-ID, making it lightweight enough for a single-machine demo while
producing the tracking IDs needed for zone-dwell analytics.
"""

from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import List, Tuple, Optional


BBox = Tuple[float, float, float, float]   # x1, y1, x2, y2 (pixels)


# ── Track object ──────────────────────────────────────────────────────────────

@dataclass
class Track:
    person_id: int
    bbox: BBox
    confidence: float
    zone: str = "general"
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    frames_since_update: int = 0
    history: List[BBox] = field(default_factory=list)

    @property
    def center(self) -> Tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2, (y1 + y2) / 2)

    @property
    def dwell_seconds(self) -> float:
        return self.last_seen - self.first_seen

    def update(self, bbox: BBox, confidence: float, zone: str) -> None:
        self.history.append(self.bbox)
        if len(self.history) > 30:
            self.history.pop(0)
        self.bbox = bbox
        self.confidence = confidence
        self.zone = zone
        self.last_seen = time.time()
        self.frames_since_update = 0


# ── Tracker ───────────────────────────────────────────────────────────────────

class PersonTracker:
    """
    Maintains a list of active tracks and matches new detections using
    Intersection-over-Union (IoU) similarity.

    Parameters
    ----------
    iou_threshold   : float  – minimum IoU to consider a detection a match
    max_lost_frames : int    – frames without update before a track is dropped
    """

    def __init__(self, iou_threshold: float = 0.3, max_lost_frames: int = 15):
        self.iou_threshold = iou_threshold
        self.max_lost_frames = max_lost_frames
        self._next_id: int = 1
        self.tracks: List[Track] = []

    # ── Public API ────────────────────────────────────────────────────────────

    def update(
        self,
        detections: List[Tuple[BBox, float, str]],  # (bbox, conf, zone)
    ) -> Tuple[List[Track], List[Track], List[Track]]:
        """
        Match detections to existing tracks.

        Returns
        -------
        active_tracks   : all currently visible tracks (updated + new)
        new_tracks      : tracks created this frame
        lost_tracks     : tracks that have just been removed
        """
        # Increment age
        for t in self.tracks:
            t.frames_since_update += 1

        matched, unmatched_dets = self._match(detections)

        new_tracks = []
        for det_idx in unmatched_dets:
            bbox, conf, zone = detections[det_idx]
            t = Track(person_id=self._next_id, bbox=bbox, confidence=conf, zone=zone)
            self._next_id += 1
            self.tracks.append(t)
            new_tracks.append(t)

        # Remove stale tracks
        lost_tracks = [t for t in self.tracks if t.frames_since_update > self.max_lost_frames]
        self.tracks = [t for t in self.tracks if t.frames_since_update <= self.max_lost_frames]

        active_tracks = [t for t in self.tracks if t.frames_since_update == 0]
        return active_tracks, new_tracks, lost_tracks

    def get_zone_occupancy(self) -> dict[str, int]:
        """Count live tracks per zone."""
        counts: dict[str, int] = {}
        for t in self.tracks:
            if t.frames_since_update <= 2:          # visible in last 2 frames
                counts[t.zone] = counts.get(t.zone, 0) + 1
        return counts

    # ── Internals ─────────────────────────────────────────────────────────────

    def _match(
        self, detections: List[Tuple[BBox, float, str]]
    ) -> Tuple[List[Tuple[int, int]], List[int]]:
        """Greedy IoU matching."""
        if not self.tracks or not detections:
            return [], list(range(len(detections)))

        iou_matrix = [
            [_iou(t.bbox, det[0]) for det in detections]
            for t in self.tracks
        ]

        matched: List[Tuple[int, int]] = []          # (track_idx, det_idx)
        matched_det_ids: set[int] = set()
        matched_trk_ids: set[int] = set()

        # Greedy: pick highest IoU pairs
        flat = sorted(
            [(i, j, iou_matrix[i][j]) for i in range(len(self.tracks)) for j in range(len(detections))],
            key=lambda x: -x[2],
        )
        for ti, dj, score in flat:
            if score < self.iou_threshold:
                break
            if ti in matched_trk_ids or dj in matched_det_ids:
                continue
            bbox, conf, zone = detections[dj]
            self.tracks[ti].update(bbox, conf, zone)
            matched.append((ti, dj))
            matched_trk_ids.add(ti)
            matched_det_ids.add(dj)

        unmatched_dets = [j for j in range(len(detections)) if j not in matched_det_ids]
        return matched, unmatched_dets


# ── IoU helper ────────────────────────────────────────────────────────────────

def _iou(boxA: BBox, boxB: BBox) -> float:
    ax1, ay1, ax2, ay2 = boxA
    bx1, by1, bx2, by2 = boxB
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter == 0:
        return 0.0
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return inter / union if union > 0 else 0.0
