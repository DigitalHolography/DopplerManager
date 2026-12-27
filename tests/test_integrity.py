"""Regression cases for acquisition isolation, reuse and interrupted publication."""
import json
from pathlib import Path

import h5py
import pytest

from doppler_manager.integrity import expected_h5_name, transaction_path, validate_h5
from doppler_manager.processing import ProcessingJob, build_processing_jobs, needed_processing_stages
from doppler_manager.processing.core.models import JobResult
from doppler_manager.processing.core.paths import require_stage_h5, stage_needs_processing
from doppler_manager.processing.execution import runner
from doppler_manager.scan import ScanOptions, scan_root
from h5_fixtures import write_product


def _stage(root, stage):
    return root / "sample" / f"sample_{stage.upper()}"


def _file(root, stage):
    return _stage(root, stage) / "h5" / expected_h5_name("sample", stage)


@pytest.mark.parametrize("listed", [False, True])
def test_same_stem_in_two_sites_is_quarantined_even_for_run_all(tmp_path, listed):
    sources = []
    for site, stages in (("A", ("hd", "dv")), ("B", ("ef",))):
        root = tmp_path / site
        for stage in stages:
            write_product(_file(root, stage))
        source = root / "sample.holo"
        source.touch()
        sources.append(str(source))
    options = ScanOptions(holo_filter_entries=tuple(sources) if listed else None)
    scan = scan_root(tmp_path, options)
    assert len(scan.all_holo_files) == 2
    assert len(scan.acquisitions) == 1
    row = scan.acquisitions[0]
    assert row.ambiguous and row.status == "error" and scan.errors
    assert row.source_holo is row.acquisition_dir is None
    assert not any(stage.h5_files for stage in row.stages.values())
    assert needed_processing_stages([row], ["hd", "dv"]) == []
    for skip in (False, True):
        with pytest.raises(ValueError, match="Ambiguous"):
            build_processing_jobs([row], ["sample"], ["hd"], only_incomplete=skip,
                                  hd_settings_path=None, cache_dir=tmp_path)
    one = scan_root(tmp_path, ScanOptions(holo_filter_entries=(sources[0], sources[0])))
    assert not one.acquisitions[0].ambiguous
    assert one.acquisitions[0].stages["hd"].status == "complete"
    assert one.acquisitions[0].stages["ef"].status == "not_started"


def test_orphan_stages_cannot_join_a_sibling_site(tmp_path):
    (tmp_path / "sample.holo").touch()
    write_product(_file(tmp_path / "different", "dv"))
    assert scan_root(tmp_path).acquisitions[0].ambiguous


@pytest.mark.parametrize("stage", ["hd", "dv", "ef"])
def test_corrupt_file_never_counts_as_complete_even_after_cached_scan(tmp_path, stage):
    (tmp_path / "sample.holo").touch()
    path = _file(tmp_path, stage)
    write_product(path)
    options = ScanOptions(read_versions=False)
    cached = scan_root(tmp_path, options).acquisitions[0]
    assert not stage_needs_processing(cached, stage)
    path.write_bytes(b"!")
    assert stage_needs_processing(cached, stage)
    with pytest.raises(ValueError, match="Invalid"):
        require_stage_h5(cached, stage)
    assert scan_root(tmp_path, options).acquisitions[0].stages[stage].status == "error"
    with h5py.File(path, "w") as f:
        f["app_versions"] = "{}"
        f.attrs["run_status"] = "complete"
    with pytest.raises(ValueError):
        validate_h5(path, stage)


def test_hd_counts_and_volume_consistency_with_legacy_aliases(tmp_path):
    path = _file(tmp_path, "hd")
    write_product(path)
    with h5py.File(path, "a") as f:
        for i in range(3):
            f.move(f"moment{i}", f"M{i}")
    validate_h5(path, "hd")
    with h5py.File(path, "a") as f:
        f.attrs.update(run_status="complete", expected_batches=1, written_batches=1)
    validate_h5(path, "hd")
    for key in ("expected_batches", "written_batches"):
        with h5py.File(path, "a") as f:
            f.attrs[key] = 2
        with pytest.raises(ValueError, match=key):
            validate_h5(path, "hd")
        with h5py.File(path, "a") as f:
            f.attrs[key] = 1
    with h5py.File(path, "a") as f:
        del f["M1"]
        f["M1"] = [[[1.0, 2.0]]]
    with pytest.raises(ValueError, match="inconsistent"):
        validate_h5(path, "hd")


@pytest.mark.parametrize("index", range(3))
def test_boolean_moment_is_not_a_valid_hd_video(tmp_path, index):
    path = _file(tmp_path, "hd")
    write_product(path)
    with h5py.File(path, "a") as f:
        key = f"moment{index}"
        shape = f[key].shape
        del f[key]
        f.create_dataset(key, shape=shape, dtype=bool)
    with pytest.raises(ValueError, match=key):
        validate_h5(path, "hd")


def test_dv_report_cannot_be_overridden_by_success_attribute(tmp_path):
    path = _file(tmp_path, "dv")
    write_product(path)
    with h5py.File(path, "a") as f:
        f.attrs["run_status"] = "success"
        f["metadata/run_report"] = json.dumps({"status": "partial"})
    with pytest.raises(ValueError, match="report"):
        validate_h5(path, "dv")
    with h5py.File(path, "a") as f:
        f["metadata/run_report"][()] = json.dumps({
            "status": "success", "targets": ["mask"], "steps": {"mask": {"status": "cached"}}
        })
    validate_h5(path, "dv")


@pytest.mark.parametrize("stage", ["hd", "dv", "ef"])
@pytest.mark.parametrize("failure", ["cancel", "exit", "partial", "ok"])
def test_output_transaction(tmp_path, stage, failure, monkeypatch):
    destination = _stage(tmp_path, stage)
    product = _file(tmp_path, stage)
    write_product(product)
    old = product.read_bytes()
    marker = destination / "previous.txt"
    marker.write_text("keep")
    temporary = tmp_path / ".doppler_cache" / "new"
    staged = stage == "ef"
    config = {f"{stage}_temp_root": temporary, f"{stage}_destination": destination} if staged else {}
    job = ProcessingJob("sample", stage, ("mock",), tmp_path, "synthetic",
                        stage_destination=destination, **config)

    def simulate(job, on_log):
        new = _file(temporary, stage) if staged else product
        if staged:
            assert marker.is_file()
        else:
            assert not marker.exists()
            assert (transaction_path(destination) / "previous" / marker.name).is_file()
            assert scan_root(tmp_path).acquisitions[0].stages[stage].status == "error"
        write_product(new)
        with h5py.File(new, "a") as f:
            f.attrs["new"] = 1
            if failure == "partial":
                if stage == "ef":
                    f.attrs["execution_variant_failures"] = '{"moments":"failed"}'
                else:
                    f.attrs["run_status"] = "partial"
        if failure == "cancel":
            raise KeyboardInterrupt
        return JobResult(job, 17 if failure == "exit" else 0)

    monkeypatch.setattr(runner, "run_single_job", simulate)
    (tmp_path / "sample.holo").touch()
    if failure == "cancel":
        with pytest.raises(KeyboardInterrupt):
            runner.run_processing_jobs([job], lambda _: None)
    else:
        result, = runner.run_processing_jobs([job], lambda _: None)
        assert result.succeeded == (failure == "ok")
        if failure == "exit":
            assert result.returncode == 17
    assert not transaction_path(destination).exists()
    if failure == "ok":
        with h5py.File(product) as f:
            assert f.attrs["new"] == 1
        assert not marker.exists()
    else:
        assert product.read_bytes() == old
        assert marker.read_text() == "keep"


def test_unfinished_reservation_is_never_cleared_or_reused(tmp_path):
    (tmp_path / "sample.holo").touch()
    destination = _stage(tmp_path, "hd")
    write_product(_file(tmp_path, "hd"))
    pending = transaction_path(destination)
    pending.mkdir()
    destination.rename(pending / "previous")
    write_product(_file(tmp_path, "hd"))
    row = scan_root(tmp_path).acquisitions[0]
    assert row.stages["hd"].status == "error"
    job = ProcessingJob("sample", "hd", ("mock",), tmp_path, "test",
                        stage_destination=destination)
    result, = runner.run_processing_jobs([job], lambda _: None)
    assert not result.succeeded
    assert (pending / "previous").is_dir()


def test_failed_staged_swap_restores_previous_output(tmp_path, monkeypatch):
    destination = _stage(tmp_path, "ef")
    temporary = tmp_path / "temp"
    write_product(_file(tmp_path, "ef"))
    marker = destination / "previous.txt"
    marker.touch()
    write_product(_file(temporary, "ef"))
    job = ProcessingJob("sample", "ef", ("mock",), tmp_path, "test",
                        ef_destination=destination, ef_temp_root=temporary)
    original = Path.rename

    def fail_install(self, target):
        if self.name == "candidate":
            raise OSError("simulated failure")
        return original(self, target)

    monkeypatch.setattr(Path, "rename", fail_install)
    with pytest.raises(OSError, match="simulated failure"):
        runner.install_eyeflow_output(job, lambda _: None)
    assert marker.is_file()
    assert not transaction_path(destination).exists()


def test_dv_local_settings_available_during_rerun(tmp_path, monkeypatch):
    destination = _stage(tmp_path, "dv")
    local = destination / "json" / "DV_params.json"
    local.parent.mkdir(parents=True)
    local.write_text('{"custom": true}')
    job = ProcessingJob("sample", "dv", ("mock",), tmp_path, "test",
                        stage_destination=destination)

    def simulate(job, on_log):
        assert json.loads(local.read_text()) == {"custom": True}
        write_product(_file(tmp_path, "dv"))
        return JobResult(job, 0)

    monkeypatch.setattr(runner, "run_single_job", simulate)
    result, = runner.run_processing_jobs([job], lambda _: None)
    assert result.succeeded
    assert local.is_file()


def test_missing_executable_preserves_result_and_skips_downstream(tmp_path):
    product = _file(tmp_path, "hd")
    write_product(product)
    old = product.read_bytes()
    jobs = [
        ProcessingJob("sample", stage, (str(tmp_path / "does-not-exist"),), tmp_path,
                      "test", stage_destination=_stage(tmp_path, stage))
        for stage in ("hd", "dv")
    ]
    logs = []
    result, = runner.run_processing_jobs(jobs, logs.append)
    assert result.returncode == 127
    assert product.read_bytes() == old
    assert any(line.startswith("[SKIP]") for line in logs)


def test_queued_input_is_checked_again_before_launch(tmp_path, monkeypatch):
    (tmp_path / "sample.holo").touch()
    write_product(_file(tmp_path, "hd"))
    write_product(_file(tmp_path, "dv"))
    old = _file(tmp_path, "dv").read_bytes()
    monkeypatch.setenv("DM_DOPPLERVIEW_COMMAND", "dv-command")
    jobs = build_processing_jobs(scan_root(tmp_path).acquisitions, ["sample"], ["dv"],
                                 hd_settings_path=None, cache_dir=tmp_path)
    _file(tmp_path, "hd").write_bytes(b"!")
    monkeypatch.setattr(runner, "run_single_job", lambda *_: pytest.fail("invalid inputs"))
    result, = runner.run_processing_jobs(jobs, lambda _: None)
    assert not result.succeeded
    assert _file(tmp_path, "dv").read_bytes() == old


def test_rebuild_selected_descendants_when_cached_render_breaks(tmp_path, monkeypatch):
    site = tmp_path / "study"
    for stage in ("hd", "dv", "ef"):
        write_product(_file(site, stage))
    (site / "sample.holo").touch()
    row, = scan_root(site).acquisitions
    selected = ["hd", "dv", "ef"]
    assert needed_processing_stages([row], selected, only_incomplete=True) == []
    _file(site, "hd").write_bytes(b"partial")
    assert needed_processing_stages([row], selected, only_incomplete=True) == selected
    assert needed_processing_stages([row], ["hd"], only_incomplete=True) == ["hd"]
    monkeypatch.chdir(tmp_path)
    settings = Path("settings.json")
    settings.write_text("{}")
    monkeypatch.setenv("DM_HOLODOPPLER_COMMAND", "hd")
    jobs = build_processing_jobs([row], ["sample"], ["hd"], only_incomplete=True,
                                 hd_settings_path=settings, cache_dir=tmp_path / "cache")
    assert jobs[0].command[-1] == str(settings.resolve())


def test_archived_render_is_never_an_active_or_conflicting_source(tmp_path):
    (tmp_path / "sample.holo").touch()
    archived = _stage(tmp_path, "hd").parent / "archive" / "sample_HD"
    write_product(archived / "h5" / "sample_HD_output.h5")
    row, = scan_root(tmp_path).acquisitions
    assert row.stages["hd"].status == "not_started"
    current = _file(tmp_path, "hd")
    write_product(current)
    row, = scan_root(tmp_path).acquisitions
    assert not row.ambiguous
    assert row.stages["hd"].status == "complete"
    assert row.stages["hd"].h5_files[0].path == str(current)


@pytest.mark.parametrize("outcome", ["succeeded", "failed", "skipped"])
def test_ef_outcomes_are_checked_even_when_numeric_products_exist(tmp_path, outcome):
    path = _file(tmp_path, "ef")
    write_product(path)
    with h5py.File(path, "a") as h5:
        h5.attrs["pipeline_status"] = json.dumps({
            "shared": {"source": "succeeded"},
            "variants": {"moments": {"waveform_shape_metrics": outcome}},
        })
    if outcome == "succeeded":
        validate_h5(path, "ef")
    else:
        with pytest.raises(ValueError, match="pipelines"):
            validate_h5(path, "ef")
