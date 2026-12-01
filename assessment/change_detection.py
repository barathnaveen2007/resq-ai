"""Multi-temporal before/after change detection."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import cv2
import numpy as np

import config
from agents.schemas import ChangeDetectionResult, DataOrigin


def detect_temporal_change(
    pre_image_path: str | Path | None,
    post_image_path: str | Path | None,
    pre_timestamp: str | None = None,
    post_timestamp: str | None = None,
    output_dir: str | Path | None = None,
) -> ChangeDetectionResult:
    """Compare pre-disaster and post-disaster frames when two timestamps exist."""
    if not pre_image_path or not post_image_path:
        return ChangeDetectionResult(
            available=False,
            summary="Not available (requires two timestamps: pre-disaster and post-disaster).",
        )
    pre = cv2.imread(str(pre_image_path))
    post = cv2.imread(str(post_image_path))
    if pre is None or post is None:
        return ChangeDetectionResult(
            available=False,
            summary="Not available (could not decode one or both temporal images).",
        )

    if pre.shape[:2] != post.shape[:2]:
        pre = cv2.resize(pre, (post.shape[1], post.shape[0]))

    diff = cv2.absdiff(cv2.cvtColor(pre, cv2.COLOR_BGR2GRAY), cv2.cvtColor(post, cv2.COLOR_BGR2GRAY))
    _, mask = cv2.threshold(diff, 28, 255, cv2.THRESH_BINARY)
    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

    changed_pct = round(float(np.count_nonzero(mask)) / float(mask.size) * 100.0, 2)

    out_dir = Path(output_dir) if output_dir else config.ANNOTATED_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    diff_path = out_dir / "temporal_change_diff.png"
    vis = post.copy()
    vis[mask > 0] = (59, 59, 255)  # Critical red highlight in BGR
    cv2.imwrite(str(diff_path), cv2.addWeighted(vis, 0.55, post, 0.45, 0))

    return ChangeDetectionResult(
        available=True,
        pre_timestamp=pre_timestamp or "pre-disaster",
        post_timestamp=post_timestamp or "post-disaster",
        changed_area_pct=changed_pct,
        diff_image_path=str(diff_path),
        summary=f"{changed_pct:.1f}% surface change detected between pre- and post-disaster frames (ESTIMATED).",
        data_origin=DataOrigin.ESTIMATED,
    )
