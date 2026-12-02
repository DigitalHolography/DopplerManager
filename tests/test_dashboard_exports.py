from __future__ import annotations

import io
import zipfile
from unittest.mock import Mock

import pandas as pd

from doppler_manager.models import AcquisitionResult, FileRef, STAGE_LABELS, STAGE_ORDER, StageResult
from doppler_manager.ui.dashboard import (
    build_missing_holo_lists_zip,
    missing_holo_paths_by_stage,
    render_overview_table,
    scanned_holo_paths,
    _count_cell,
)


def _acquisition(acquisition_id: str, holo_path: str, statuses: dict[str, str]) -> AcquisitionResult:
    return AcquisitionResult(
        acquisition_id=acquisition_id,
        source_holo=_holo_ref(holo_path),
        stages={
            stage: StageResult(
                code=stage,
                label=STAGE_LABELS[stage],
                status=statuses.get(stage, "complete"),
            )
            for stage in STAGE_ORDER
        },
    )


def _holo_ref(holo_path: str) -> FileRef:
    return FileRef(
        path=holo_path,
        name=holo_path.rsplit("\\", 1)[-1],
        size=1,
        modified_ts=0,
        kind="holo",
    )


def test_missing_holo_paths_by_stage_uses_filtered_non_complete_stages() -> None:
    acquisitions = [
        _acquisition(
            "a",
            r"C:\data\a.holo",
            {"hd": "complete", "dv": "partial", "ef": "warning", "ae": "not_started"},
        ),
        _acquisition(
            "b",
            r"C:\data\b.holo",
            {"hd": "error", "dv": "complete", "ef": "complete", "ae": "complete"},
        ),
    ]
    filtered = pd.DataFrame([{"acquisition": "a"}])

    lists = missing_holo_paths_by_stage(acquisitions, filtered)

    assert lists == {
        "hd": [],
        "dv": [r"C:\data\a.holo"],
        "ef": [r"C:\data\a.holo"],
        "ae": [r"C:\data\a.holo"],
    }


def test_build_missing_holo_lists_zip_contains_one_text_file_per_stage() -> None:
    acquisitions = [
        _acquisition(
            "a",
            r"C:\data\a.holo",
            {"hd": "complete", "dv": "partial", "ef": "complete", "ae": "complete"},
        ),
        _acquisition(
            "b",
            r"C:\data\b.holo",
            {"hd": "complete", "dv": "complete", "ef": "complete", "ae": "complete"},
        ),
    ]
    filtered = pd.DataFrame([{"acquisition": "a"}])

    payload = build_missing_holo_lists_zip(
        acquisitions,
        filtered,
        [
            _holo_ref(r"C:\data\a.holo"),
            _holo_ref(r"C:\data\b.holo"),
            _holo_ref(r"C:\data\c.holo"),
        ],
    )

    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        assert sorted(archive.namelist()) == [
            "all_scan_paths.txt",
            "missing_AE.txt",
            "missing_DV.txt",
            "missing_EF.txt",
            "missing_HD.txt",
        ]
        assert archive.read("missing_HD.txt").decode("utf-8") == ""
        assert archive.read("missing_DV.txt").decode("utf-8") == "C:\\data\\a.holo\n"
        assert (
            archive.read("all_scan_paths.txt").decode("utf-8")
            == "C:\\data\\a.holo\nC:\\data\\b.holo\nC:\\data\\c.holo\n"
        )


def test_scanned_holo_paths_can_use_unfiltered_scan_file_list() -> None:
    acquisitions = [
        _acquisition("a", r"C:\data\a.holo", {}),
        _acquisition("b", r"C:\data\b.holo", {}),
    ]

    assert scanned_holo_paths(
        acquisitions,
        [_holo_ref(r"C:\data\a.holo"), _holo_ref(r"C:\data\c.holo")],
    ) == [r"C:\data\a.holo", r"C:\data\c.holo"]


def test_warning_count_hover_escapes_warning_text() -> None:
    html = _count_cell(1, ['Missing "raw" file <check>'])

    assert "dm-count-tooltip" in html
    assert "- Missing &quot;raw&quot; file &lt;check&gt;" in html
    assert "dm-warning-details-row" not in html


def test_overview_table_shows_each_complete_stages_output_version(monkeypatch) -> None:
    acquisition = _acquisition("a", r"C:\data\a.holo", {})
    versions = {"hd": "py0.2.0", "dv": "1.7.2", "ef": "0.11.3", "ae": "1.2.0<dev>"}
    metadata = {f"{stage.upper()}_version": version for stage, version in versions.items()}
    for stage, result in acquisition.stages.items():
        output = FileRef("output.h5", "output.h5", 1, 0, "h5")
        result.h5_files = [output, FileRef("other.h5", "other.h5", 1, 1, "h5")]
        result.app_versions = {
            "other.h5": {f"{stage.upper()}_version": "other-version"},
            output.name: metadata,
        }

    incomplete = _acquisition("b", r"C:\data\b.holo", {"dv": "warning"})
    incomplete.stages["dv"].h5_files = acquisition.stages["dv"].h5_files
    incomplete.stages["dv"].app_versions = acquisition.stages["dv"].app_versions
    markdown = Mock()
    monkeypatch.setattr("doppler_manager.ui.dashboard.st.markdown", markdown)

    render_overview_table(pd.DataFrame([acquisition.to_row(), incomplete.to_row()]))

    table = markdown.call_args.args[0]
    for version in ("py0.2.0", "1.7.2", "0.11.3", "1.2.0&lt;dev&gt;"):
        assert table.count(f'dm-status-complete">Complete with {version}</span>') == 1
    assert 'dm-status-complete">Complete</span>' in table
    assert 'dm-status-warning">Needs review</span>' in table
    assert "other-version" not in table
