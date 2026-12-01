# RESQ AI Data Requirements Audit

**Audit date:** 2026-12-01
**Scope:** Read-only inspection of the current workspace, local sample assets, data-ingestion/preprocessing code, and the project virtual environment. This audit did not add or replace datasets or modify existing application code.

## Status legend

- **Actual / verified:** A real dataset or annotation with traceable provenance and verified content.
- **Synthetic:** Artificially generated content or values.
- **Sample:** A demonstration/test asset. It is not evidence of a real incident or verified location.
- **Missing:** Not present in the inspected workspace.
- **Partial:** A related code capability exists, but it does not meet the full data/provenance requirement.

## A. Current folder structure

Project files and observed local additions (environment internals and cache contents are summarized below):

```text
.
├── .env.example
├── .github/
│   └── workflows/tests.yml
├── .gitignore
├── .streamlit/config.toml
├── .vscode/settings.json
├── AI_USAGE.md
├── README.md
├── DATA_REQUIREMENTS_REPORT.md             # This audit
├── app.py
├── config.py
├── pytest.ini
├── requirements.txt
├── yolov8n.onnx
├── yolov8n.pt
├── agents/
│   ├── __init__.py
│   ├── groq_client.py
│   ├── orchestrator.py
│   ├── schemas.py
│   └── specialists.py
├── assessment/
│   ├── __init__.py
│   ├── change_detection.py
│   ├── damage_scorer.py
│   └── flood_heuristic.py
├── docs/
│   ├── DEMO_SCRIPT.md
│   └── JUDGE_QA.md
├── exports/
│   ├── __init__.py
│   └── exporters.py
├── geo/
│   ├── __init__.py
│   ├── eval_accuracy.py
│   ├── georef.py
│   └── spatial_analysis.py
├── ingest/
│   ├── __init__.py
│   ├── metadata_parser.py
│   └── validators.py
├── outputs/
│   ├── annotated/                         # Empty at inspection
│   ├── exports/                           # Empty at inspection
│   └── models/resq_detector.onnx
├── sample_data/
│   ├── __init__.py
│   ├── generate_sample_assets.py
│   ├── sample_ground_truth.csv
│   ├── sample_infrastructure.geojson
│   ├── sample_metadata.json
│   ├── sample_post_flood.jpg
│   ├── sample_pre_disaster.jpg
│   ├── sample_scenario.py
│   ├── sample_uav_clip.mp4
│   └── sample_uav_clip.srt
├── tests/
│   ├── __init__.py
│   ├── test_agents.py
│   ├── test_assessment.py
│   ├── test_exports.py
│   ├── test_georef.py
│   ├── test_integration.py
│   ├── test_schemas.py
│   ├── test_ui.py
│   ├── test_validators.py
│   └── test_vision.py
├── ui/
│   ├── __init__.py
│   ├── components.py
│   ├── map_view.py
│   ├── panels.py
│   └── theme.py
└── vision/
    ├── __init__.py
    ├── detector.py
    └── onnx_edge.py
```

`.git`, `.venv`, Python bytecode/cache directories, and pytest cache are also present. The local virtual environment is under `.venv/`. Empty output directories are listed above. The project root has YOLO weight/model artifacts, but they are model files, not image datasets.

**Worktree note:** At initial inspection, `app.py`, `tests/test_agents.py`, `tests/test_ui.py`, `ui/components.py`, `ui/panels.py`, and `ui/theme.py` already had modifications; `.github/` and `tests/test_integration.py` were untracked. The final status check also showed changes in `ingest/validators.py` and `ui/map_view.py`; their origin is unknown. None of these changes were altered during the audit.

## B. Existing datasets and image files

| Asset | Finding | Classification |
|---|---|---|
| `sample_data/sample_pre_disaster.jpg` | 1280×720 JPEG; no EXIF tags. Generator draws a synthetic dry landscape/road/buildings. | **Synthetic sample** |
| `sample_data/sample_post_flood.jpg` | 1280×720 JPEG; no EXIF tags. Generator overlays artificial flood coloring and person/vehicle shapes on the generated pre-image. | **Synthetic sample** |
| Other aerial images | No other image assets were found in the workspace. | **Missing** |
| Original source annotations | No externally sourced image annotations or annotation package was found. | **Missing** |

The two sample images are an artificial before/after pair created from the same generated canvas, not observations of a real location or disaster. They do not satisfy the requested 10–20 real aerial images or verified classes/scenes.

`yolov8n.pt`, root `yolov8n.onnx`, and `outputs/models/resq_detector.onnx` are model artifacts. The code/docs identify the default YOLO model as COCO-trained and explicitly state that it does not provide aerial-building detection. No local training dataset, source annotation set, or model provenance record was found.

## C. Existing video files

| Asset | Finding | Classification |
|---|---|---|
| `sample_data/sample_uav_clip.mp4` | Opens as a 1280×720, 10-frame, 5-fps video. The generator creates each frame from the artificial post-flood sample and adds a synthetic feed overlay. | **Synthetic sample** |
| Other UAV/disaster videos | None found. | **Missing** |

The bundled clip is not real UAV footage and contains no real incident evidence. No freely available real drone video or source/license information is recorded.

## D. Existing telemetry files and parser support

**Bundled telemetry assets:** `sample_data/sample_metadata.json` and `sample_data/sample_uav_clip.srt`. Both are labelled/sample-calibrated demonstration values, not real flight logs. The JPEGs have no EXIF tags. No telemetry CSV file was found.

**Implemented input formats (`ingest/metadata_parser.py`):**

| Format / field | Existing support | Audit detail |
|---|---|---|
| EXIF | **Partial** | Reads GPS latitude/longitude, altitude, `DateTimeOriginal`, and 35-mm-equivalent focal length where present. It does not derive yaw/pitch/roll or GNSS accuracy. |
| DJI-style SRT | **Partial** | Reads latitude/longitude, relative altitude, timestamp, and gimbal yaw/pitch/roll. It does not currently extract the displayed focal-length or accuracy values. |
| JSON | **Partial** | Reads pose/time, camera intrinsics, GNSS fix/constellation/quality fields, and attitude uncertainty when present. |
| CSV | **Partial** | Reads pose/time, camera intrinsics, GNSS fix/constellation/quality fields, and attitude uncertainty when present. |
| NMEA 0183 multi-GNSS | **Parser available; source data missing** | Parses RMC/GGA/GNS/GSA/GSV/GST, checks checksums when supplied, preserves DOP/fix/satellite/uncertainty fields, and identifies only explicit talker/system IDs. No real compatible receiver log was found to verify device-specific output. |
| Receiver-specific binary/vendor formats | **Missing** | No receiver model or proprietary-format sample was found; no device-specific decoder can be verified. |
| Real telemetry sample | **Missing** | No sourced, real UAV flight telemetry was found. |

Although the schemas can store GNSS HDOP and attitude uncertainty, that is not evidence of measured receiver accuracy. The sample JSON/SRT values are illustrative.

## E. Existing GIS files

| Asset | Finding | Classification |
|---|---|---|
| `sample_data/sample_infrastructure.geojson` | FeatureCollection with 12 hand-authored sample features: 7 Points, 3 LineStrings, and 2 Polygons. Properties describe sample hospitals, shelters, a substation, rescue resources, roads, and population zones. | **Synthetic sample** |
| Other GIS datasets | None found. | **Missing** |

The sample features and coordinates have `sample` provenance and no public source, license, collection date, or verification record. They are not verified real facilities, roads, bridges, population data, substations, or rescue assets.

The upload validator accepts GeoJSON FeatureCollections. The analysis code handles facility-like Points and road-like LineStrings, and reads population-zone properties for features marked `population_zone`; it does not constitute a verified public GIS integration. Polygon geometries are not used to calculate population exposure. No distinct bridge layer or real infrastructure source was found.

## F. Existing ground-truth annotations

| Asset | Finding | Classification |
|---|---|---|
| `sample_data/sample_ground_truth.csv` | Has columns `id,class,lat,lon,label` and two labelled checkpoints: one `person`, one `vehicle`. Labels/coordinates explicitly say SAMPLE. | **Synthetic sample; not verified ground truth** |
| Required `data/ground_truth/sample_ground_truth.csv` | Path does not exist. | **Missing** |
| Verified geographic annotations | None found. | **Missing** |
| Required classes | `person` and `vehicle` appear only in the sample file; `building` and `flood` annotations are absent. | **Missing for verified data** |

The existing CSV happens to use the requested column names, but its sample rows must not be represented as verified annotations.

## G. Dataset loading and preprocessing code

- `app.py` provides a single-mission upload flow for one image or video, an optional pre-disaster image, optional metadata, GeoJSON, and ground-truth file. It does not download, register, or batch-manage public datasets.
- `ingest/validators.py` checks image/video decoding, basic GeoJSON FeatureCollection shape, and ground-truth coordinates/rows.
- `ingest/metadata_parser.py` parses EXIF, SRT, JSON, and CSV as summarized above.
- `vision/detector.py` runs Ultralytics YOLO on uploaded media and writes annotated outputs. The default COCO model is not suitable for aerial-building detection; custom weights can be configured.
- `assessment/flood_heuristic.py` estimates water from RGB/HSV thresholds. This is an **estimate**, not a verified flood annotation.
- `assessment/change_detection.py` computes a pixel difference between two supplied images. It does not establish that the images are co-located, temporally valid, or a genuine disaster pair.
- `geo/georef.py` projects detections using available pose/intrinsics; missing required metadata produces unavailable coordinates. `geo/eval_accuracy.py` compares against supplied checkpoints, which are only meaningful when those checkpoints are independently verified.
- `geo/spatial_analysis.py` consumes supplied GeoJSON and can fall back to the bundled **sample** GIS. In the upload flow, missing or invalid GIS causes a warning and sample-layer fallback.
- `sample_data/sample_scenario.py` builds a fixed, labelled demonstration mission report; it is not produced by running inference over real incident data.
- The project has no identified public-data acquisition/provenance manifest, dataset-source citation inventory, batch dataset loader, or mechanism for preserving/associating original source annotations.

## H. Missing requirements checklist

- [ ] 10–20 real aerial images spanning normal, flooded, and damaged scenes.
- [ ] Real imagery covering people, vehicles, buildings, roads, and floods, with original source annotations preserved.
- [ ] Freely available real UAV/drone video, if a suitable source is available, with provenance/license information.
- [ ] Genuine pre/post-disaster imagery pairs for the same verified location, retaining acquisition dates and source details. The current generated pair is not real evidence.
- [ ] Real telemetry examples with source and field provenance; broader EXIF/SRT/CSV accuracy/focal-length coverage and NavIC-compatible receiver data where available.
- [ ] Public, verified GIS layers for hospitals/clinics, shelters, ambulance/rescue resources, roads/bridges, population zones, substations, and other critical infrastructure.
- [ ] Verified ground truth at `data/ground_truth/sample_ground_truth.csv`, covering the required `person`, `vehicle`, `building`, and `flood` classes. No verified annotations currently exist.
- [ ] Public dataset provenance and usage/license records, plus links from each integrated asset/annotation to its source.

## I. Dependencies already installed

The workspace `.venv` uses **Python 3.13.17**. The project dependencies declared in `requirements.txt` are installed there, including Streamlit, Ultralytics, ONNX Runtime/ONNX, OpenCV, NumPy, pandas, GeoPandas, Shapely, pyproj, Folium, Plotly, Pydantic, Groq, pytest, Pillow, ExifRead, python-dotenv, and fpdf2. `pip check` reported **no broken requirements**.

The base `python` outside `.venv` also reports Python 3.13.17, but its installed package list is not the full project environment; use `.venv` for project execution.

## J. Features currently using dummy, synthetic, or estimated data

- **Generated synthetic media:** `sample_data/generate_sample_assets.py` draws both JPEGs and creates the 10-frame MP4. Their corresponding SRT/JSON metadata is illustrative.
- **Hard-coded sample scenario:** `sample_data/sample_scenario.py` contains fixed detections, coordinates, times, severity metrics, facility/resource/road/population records, and response recommendations. These are sample outputs, not field observations.
- **Sample GIS and checkpoints:** `sample_infrastructure.geojson` and `sample_ground_truth.csv` contain hand-authored demo values explicitly marked SAMPLE.
- **Sample fallback in the UI/pipeline:** The app offers “Sample Disaster Scenario”; missing or invalid GIS in the upload flow falls back to sample GIS.
- **Synthetic model benchmark:** `vision/onnx_edge.py::benchmark_onnx_fps` measures inference on a zero-filled dummy tensor. `tests/test_vision.py` also sends a zero-filled image to ONNX inference as a smoke test. These are not disaster imagery or dataset evaluation.
- **Estimated algorithmic outputs:** Flood coverage and pixel-change outputs are heuristic estimates. They should not be treated as ground truth.
- **Not dummy data:** The configured YOLO/ONNX weights are model artifacts, and the rule-based agent fallback is deterministic application logic. Neither supplies real incident imagery, GIS, or ground truth.

## Overall conclusion

The workspace currently contains a functional ingestion/analysis demo and a synthetic sample scenario, but **no verified, publicly sourced disaster dataset or geographic annotation set**. Most requested data requirements remain missing. The existing loaders provide a foundation for integrating sourced assets, with telemetry-format and geometry-handling limitations noted above. No real-data integration was performed in this audit.

## K. Dataset source evaluation and acquisition status (2026-12-01)

The following source details were checked against project/provider pages on the
audit date. One official FloodNet preview image was acquired and verified; the
project `data/` inventory contains **1 image, 0 videos, 0 source annotations,
and 0 ground truth records**. No full dataset was downloaded. Dataset download
sizes were not published by the cited dataset pages, so no size is invented.

| Source | Modalities / relevant content | License and access | Size / MVP fit |
|---|---|---|---|
| [FloodNet](https://github.com/BinaLab/FloodNet-Supervised_v1.0) | 2,343 post-Hurricane Harvey small-UAS images; semantic masks include flooded/non-flooded buildings and roads, water, vehicles, trees, pools, and background. UAV, not satellite. No people class is listed. No matching pre-disaster collection or telemetry is promised by the README. | Dataset page declares CDLA-Permissive-1.0 and links to a Dropbox folder. The public GitHub repository also provides one preview image. | **Best first image/mask candidate.** The 50–100 target is not met: no official subset package or total dataset size is stated. One preview image was downloaded; it has no paired label in the public repository. |
| [RescueNet](https://github.com/BinaLab/RescueNet-A-High-Resolution-Post-Disaster-UAV-Dataset-for-Semantic-Segmentation) | 4,494 high-resolution post-Hurricane Michael UAV images and segmentation masks; damage classes include no/minor/major/total building damage and clear/blocked road, plus water, vehicle, and other classes. | Dataset page specifies **CC BY-NC-ND 4.0** (not the MIT license shown for code in the GitHub repository). Offers Dropbox and Figshare collection. Non-commercial/no-derivatives conditions require care; do not redistribute transformed labels/images without license review. | Useful damage labels, but restrictive terms; total bytes and small official subset are not specified on the dataset page. Not selected for an automatic download. |
| [DisasterView](https://github.com/search?q=%22DisasterView%22+dataset&type=repositories) | The exact requested dataset name could not be tied to a primary dataset/download page during this check. | No authoritative license/access terms verified. | **Unverified; not acquired.** Do not substitute similarly named imagery. |
| [AIFloodSense](https://github.com/costaspanagiotakis/AIFloodSense) | Repository describes a multi-modal aerial/UAV flood dataset; claims broad geographic coverage. | Repository lists README and LICENSE (MIT), but no dataset files, download URL, data-specific license, or registration instructions were visible. Code license is not treated as proof the imagery is MIT-licensed. | Data availability, size, labels, and dataset license remain unverified; **not acquired**. |
| FloodWater | The name is ambiguous; no unique official primary dataset page with a verified license and acquisition link was established in this audit. | Unverified. | **Not acquired.** Source owner/URL needed before use. |
| [xBD / xView2](https://xview2.org/) | Large satellite pre/post disaster image pairs and building damage annotations; relevant to structural change, not UAV people/vehicle detection. | Challenge portal terms and account/access conditions need confirmation at download time. | Large dataset; no small subset size verified. Not suitable as first laptop download; use a small event/AOI subset only if the official portal permits it. |
| [OpenAerialMap](https://map.openaerialmap.org/#/) | Aerial image/mosaic discovery, potentially incident imagery; availability is location-dependent and individual assets may not have original annotations. | The service is an open collection, **but the license belongs to each image/provider**. Check license, attribution, capture time, sensor, and resolution for every selected asset. | Potential targeted image source after choosing an AOI; no global size or one blanket license. |
| [Copernicus Sentinel-2](https://dataspace.copernicus.eu/) | Optical satellite imagery; bands include 10 m resolution. Useful for broad flood change and same-location pre/post dates, not UAV-scale person/vehicle/building detail. | Sentinel data are free/full/open under the Sentinel Data Legal Notice. Copernicus Data Space states that users must register to access EO data downloads. | Query/download by AOI and acquisition dates; full products can be much larger than an MVP subset. Exact bytes depend on product/processing and must be measured after selection. |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Vector roads and mapped bridges, hospitals/clinics, and shelters (where locally tagged). Does not guarantee complete/verified emergency facilities. | ODbL 1.0; give attribution to OpenStreetMap contributors and observe share-alike obligations for adapted databases. The public tile service is not an unrestricted bulk-download API. | A clipped extract or AOI-limited query is small; actual data depend on area and selected features. The user must choose the operational AOI. |
| [WorldPop](https://www.worldpop.org/datacatalog/) | Gridded population distribution/demographics, appropriate for approximate exposure estimates, not individual-level or facility data. | Dataset/product-specific license and terms must be recorded from the selected catalog entry; no blanket license is assumed. | Select country, product, year, and resolution; clip to the AOI where terms/tools allow. File size varies by product. |

### Acquisition recommendation

Continue with a **FloodNet small subset** for real UAV flood/building/road/water
segmentation, after confirming the Dropbox folder allows selective download
and measuring the selected files. Add OSM clipped to the selected response
area for roads and available mapped facilities. Use Sentinel-2 only for a
specific pre/post AOI where dates align; use xBD or RescueNet only if the
additional access/license conditions fit the use. Public source pages do not
provide a verifiable lightweight package size for the requested 50–100 image
target, so a bulk download was not started.

### Exact manual steps when registration or area selection is required

1. FloodNet: open the official README linked above, follow its Dropbox link,
   inspect the folder/file sizes, and download only the chosen image/mask pairs.
   Keep original filenames and labels; record the actual UTC date, exact total
   bytes, and source paths in `data/dataset_sources.csv`.
2. RescueNet: use the official README's Dropbox or Figshare collection. Before
   use, accept/confirm the dataset's CC BY-NC-ND 4.0 conditions and check the
   selected collection's total bytes. Do not mix the GitHub code MIT license
   with the imagery license.
3. Sentinel-2: register at Copernicus Data Space, select the same AOI for both
   dates and appropriate low-cloud products, then download clipped products
   or the smallest available selection. Store product identifiers, dates, and
   measured bytes.
4. OpenAerialMap: use its browser to search the chosen AOI; inspect the
   individual asset's license and metadata before downloading.
5. OSM: choose the AOI, obtain only the required feature extract (roads,
   bridges, health facilities, tagged shelters), preserve attribution, and
   record the extraction query/date and ODbL.
6. WorldPop: choose a country-specific population product and year in its
   catalog; verify that record's license and resolution before downloading.

### Required choices before location-specific acquisition

No incident geography/AOI was supplied. OSM, OpenAerialMap, Sentinel-2,
WorldPop, and pre/post pairing cannot be responsibly narrowed without it.
Tamil Nadu, India, was supplied as the target region, and the download
preference was to keep downloads small. No statewide GIS or imagery download
was started because it could exceed that preference; a smaller district/city
AOI is still needed for a bounded, relevant GIS extract.

## L. Download verification

The official FloodNet repository preview is stored unchanged at
`data/raw/images/FloodNet-Sample.jpg`. It is a 5,988 × 3,521 JPEG, **1,636,163
bytes (1.56 MiB)**, downloaded from
`https://raw.githubusercontent.com/BinaLab/FloodNet-Supervised_v1.0/main/FloodNet-Sample.jpg`
on **2026-12-01T06:31:42Z**. The official dataset README declares
CDLA-Permissive-1.0. SHA-256:
`13bbf1ffb3186c70e9cd47ad7f928d6af7e3ea8b6eaebb7df078bfc557f278d9`.

This is one real source preview, not a 50–100 image collection; no matching
mask/annotation file, video, real telemetry, or pre/post pair was downloaded.
No video, real telemetry, pre/post pair, or location-specific GIS was acquired.
The user supplied Tamil Nadu, India, and requested low-volume downloads; the
specific district/city for a bounded GIS query remains undecided.
