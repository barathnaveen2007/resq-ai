"""Generate lightweight synthetic SAMPLE disaster imagery and video for offline demo/tests."""

from __future__ import annotations

from pathlib import Path
import cv2
import numpy as np


def generate_all(out_dir: Path | None = None) -> dict[str, Path]:
    target_dir = out_dir or Path(__file__).resolve().parent
    target_dir.mkdir(parents=True, exist_ok=True)

    w, h = 1280, 720

    # 1. Pre-disaster image (dry road, green terrain, buildings)
    pre = np.zeros((h, w, 3), dtype=np.uint8)
    pre[:, :] = (48, 92, 52)  # BGR dry vegetation
    # Horizontal asphalt road across middle
    cv2.rectangle(pre, (0, 290), (w, 430), (75, 75, 80), -1)
    cv2.line(pre, (0, 360), (w, 360), (200, 200, 190), 3)
    # Buildings (rooftops)
    cv2.rectangle(pre, (180, 120), (340, 240), (160, 165, 175), -1)
    cv2.rectangle(pre, (880, 110), (1080, 250), (150, 155, 165), -1)
    cv2.rectangle(pre, (520, 480), (720, 620), (165, 155, 145), -1)
    # Cars on dry road
    cv2.rectangle(pre, (740, 315), (820, 355), (210, 210, 220), -1)
    pre_path = target_dir / "sample_pre_disaster.jpg"
    cv2.imwrite(str(pre_path), pre)

    # 2. Post-flood image (significant muddy/blue-brown standing water covering road & lower zone)
    post = pre.copy()
    # Flood polygon covering central & southern area
    flood_pts = np.array(
        [[120, 260], [1180, 230], [1240, 690], [80, 680]], dtype=np.int32
    )
    overlay = post.copy()
    cv2.fillPoly(overlay, [flood_pts], (125, 105, 65))  # BGR turbid floodwater
    cv2.addWeighted(overlay, 0.78, post, 0.22, 0, post)
    # Stranded person silhouette on rooftop / high patch near center
    cv2.circle(post, (640, 340), 10, (40, 60, 220), -1)
    cv2.rectangle(post, (630, 350), (650, 385), (40, 60, 220), -1)
    # Partially submerged vehicle
    cv2.rectangle(post, (860, 390), (945, 435), (235, 235, 240), -1)
    cv2.rectangle(post, (875, 398), (930, 427), (40, 40, 50), -1)

    post_path = target_dir / "sample_post_flood.jpg"
    cv2.imwrite(str(post_path), post)

    # 3. Short 2-second sample MP4 clip (10 frames @ 5 fps)
    video_path = target_dir / "sample_uav_clip.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, 5.0, (w, h))
    for i in range(10):
        frame = post.copy()
        shift = i * 4
        cv2.putText(
            frame,
            f"SAMPLE UAV FEED | FRAME {i:02d} | ALT 100m | NADIR",
            (24, 38),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (235, 245, 255),
            2,
        )
        # Subtle motion of stranded person waving / rescue marker
        cv2.circle(frame, (640 + shift, 340), 9, (40, 60, 220), -1)
        writer.write(frame)
    writer.release()

    return {
        "pre": pre_path,
        "post": post_path,
        "video": video_path,
    }


if __name__ == "__main__":
    out = generate_all()
    print("Generated sample assets:", {k: str(v) for k, v in out.items()})
