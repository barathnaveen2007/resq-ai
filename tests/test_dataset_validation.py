from pathlib import Path

from scripts.validate_datasets import validate_dataset


def test_validate_dataset_reports_acquired_preview_and_candidate_sources():
    report = validate_dataset()

    assert report["images"]["count"] == 1
    assert report["images"]["bytes"] == 1_636_163
    assert report["images"]["dimensions"] == {"5988x3521": 1}
    assert report["videos"]["count"] == 0
    assert report["videos"]["bytes"] == 0
    assert report["annotations"]["record_count"] == 0
    assert report["ground_truth"]["record_count"] == 0
    assert report["missing_files"] == []
    assert report["readiness"]["real_image_target"]["current"] == 1
    assert report["readiness"]["real_image_target"]["met"] is False
    assert report["readiness"]["real_video_target"]["met"] is False
    assert report["readiness"]["verified_ground_truth_target"]["met"] is False

    sources = {source["dataset_id"]: source for source in report["sources"]}
    assert sources["floodnet"]["status"] == "partial_download"
    assert sources["floodnet"]["license"].startswith("Community Data License Agreement")
    assert sources["floodnet"]["downloaded_at"] == "2026-12-01T06:31:42Z"
    assert sources["floodnet"]["assets_present"] == 1
    assert sources["floodnet"]["asset_bytes"] == 1_636_163
    assert sources["disasterview"]["status"] == "source_unverified"


def test_validate_dataset_reports_missing_registered_asset(tmp_path: Path):
    (tmp_path / "dataset_sources.csv").write_text(
        "dataset_id,dataset_name,source_url,license,location,status,downloaded_at,asset_paths,notes\n",
        encoding="utf-8",
    )
    with (tmp_path / "dataset_sources.csv").open("a", encoding="utf-8") as register:
        register.write(
            'test_missing,Test source,https://example.org,Test license,Test location,'
            'candidate_not_downloaded,,raw/images/not-downloaded.jpg,Test only\n'
        )

    report = validate_dataset(tmp_path)

    assert report["images"]["count"] == 0
    assert report["missing_files"] == ["test_missing: raw/images/not-downloaded.jpg"]
