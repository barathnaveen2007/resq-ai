# RESQ AI data layout

Only add acquired material here when its source, licence, and download date have
been recorded in `dataset_sources.csv`. Keep source files unchanged; derived
files belong under `processed/`. Never treat the bundled `sample_data/` assets
as real incident data or ground truth.

```text
data/
├── annotations/original/   Source-provided labels and masks, unchanged
├── ground_truth/           Independently verified evaluation labels
├── gis/raw/                Original GIS downloads
├── processed/              Generated outputs; never overwrite raw inputs
│   ├── annotations/
│   ├── images/
│   └── video_frames/
├── raw/
│   ├── images/             Original photographs and imagery
│   └── videos/             Original videos
├── telemetry/raw/          Original NMEA, EXIF exports, SRT, JSON, or CSV
├── video_frames/           Extracted frames; record their parent video
└── dataset_sources.csv     Source, licence, acquisition date, and local paths
```

`dataset_sources.csv` leaves `downloaded_at` and `asset_paths` empty for sources
that have not actually been downloaded. Use ISO 8601 UTC timestamps for
acquisitions and paths relative to `data/`.

Run the inventory and integrity check from the repository root:

```powershell
python scripts/validate_datasets.py
```

RESQ AI accepts NMEA 0183 receiver logs (`.nmea`, `.log`, `.txt`) and the
existing JSON/CSV/SRT telemetry formats. Preserve original logs and record the
receiver make/model and firmware in the source manifest. For timestamp-based
alignment with media, provide its capture start in UTC; do not infer NavIC from
generic `GN` sentences. Receiver-specific binary logs require a documented
format and an example before they can be decoded.

## Connecting a receiver and importing logs

RESQ AI imports receiver log files; it does not open a serial/Bluetooth
connection or configure receiver hardware. Use the receiver manufacturer's
documentation and supported logging software to connect it to your computer.
Do not guess a baud rate, proprietary command, or receiver format. If the
receiver can output NMEA 0183, record the original text sentences (preferably
including GGA, RMC, GSA, and GSV) without editing or removing checksums.

1. Confirm the receiver make/model, firmware, connection method, and enabled
   NMEA output using its documentation or status tool.
2. Record a short raw log while the receiver has a fix. Keep the original file
   unchanged in your local archive; RESQ AI parses uploads but does not archive
   the original log. A valid checksum is verified and retained when present;
   checksum-less sentences are accepted but reported as not checksum-verified.
3. Check that the log actually contains a fix and timestamps. Use explicit
   talker IDs or NMEA 4.11 system IDs to identify constellations; `GN` alone
   means combined GNSS and does not confirm NavIC.
4. In RESQ AI, upload the UAV image/video and the log under **Telemetry /
   Metadata**. Multiple telemetry files can be uploaded together. Supply the
   media capture start in ISO 8601 UTC (for example
   `2026-12-01T06:00:00Z`) when its timestamp is not embedded in the media.
   Video timestamps use the source frame number and video frame rate.
5. NMEA altitude is MSL, not UAV AGL. For photogrammetric georeferencing,
   provide a same-epoch AGL altitude or a measured ground elevation plus the
   receiver's MSL altitude. Camera attitude and calibrated intrinsics are also
   required. If a valid fix, UTC match, altitude conversion, or camera pose is
   missing, detections remain ungeoreferenced.
6. Preserve any vendor-specific raw logs separately. To add a device-specific
   decoder, record the exact receiver model/firmware and provide a sanitized
   raw excerpt; register the adapter in `ingest/telemetry.py` without changing
   the NMEA parser.

It reads only `data/`; bundled synthetic demo assets in `sample_data/` are not
counted as acquired datasets.
