import os
from pathlib import Path
from threading import Event
from types import SimpleNamespace

from streamlit.testing.v1 import AppTest

from doppler_manager.processing.core.models import JobResult, ProcessingJob
from doppler_manager.processing.execution import session
from doppler_manager.processing.execution.session import ProcessingRun
from doppler_manager.ui import processing, processing_queue
from doppler_manager.ui.processing import (
    _aggregate_processing_status,
    _processing_cell_statuses,
)


def test_log_table_selection_and_order():
    app = AppTest.from_string('''
from doppler_manager.ui.processing import _render_processing_log_view
entries = [
    {"line": "a-ef", "files": ("a",), "app": "EyeFlow"},
    {"line": "b-hd", "files": ("b",), "app": "Holodoppler"},
    {"line": "a-hd", "files": ("a",), "app": "Holodoppler"},
    {"line": "b-ef", "files": ("b",), "app": "EyeFlow"},
]
_render_processing_log_view(["b", "a"], ["hd", "ef"], entries=entries)
''').run()
    assert not app.exception
    assert not app.selectbox
    assert [b.label for b in app.button[:5]] == ["All", "HD", "DV", "EF", "AE"]
    text = app.code[0].value
    assert text.index("b-hd") < text.index("b-ef") < text.index("a-hd") < text.index("a-ef")

    # Individual cell, entire file, and entire app column.
    for key, expected in [
        ("processing_log_cell_2_1", ["a-hd"]),
        ("processing_log_cell_2_0", ["a-hd", "a-ef"]),
        ("processing_log_cell_0_3", ["b-ef", "a-ef"]),
        ("processing_log_cell_0_0", ["b-hd", "b-ef", "a-hd", "a-ef"]),
    ]:
        app.button(key=key).click().run()
        assert not app.exception
        lines = [line for line in app.code[0].value.splitlines() if line and not line.startswith("===")]
        assert lines == expected
    app.button(key="processing_log_cell_1_2").click().run()
    assert not app.code
    assert "No log entries" in app.caption[0].value


def test_processing_tabs_launch_runs_and_enable_export_when_output_arrives(tmp_path, monkeypatch):
    logged = Event()
    release = Event()
    job = ProcessingJob("a", "dv", (), tmp_path, "DopplerView")
    download_payloads = []
    job_requests = []
    download_button = processing.st.download_button
    original_config = Path(os.environ["APPDATA"]) / "DopplerView" / "1.8.1" / "default_DV_params.json"
    original_config.parent.mkdir(parents=True)
    original_config.write_text('{"original": true}', encoding="utf-8")
    other_configs = {"h5_schema.json": "{}", "models.yaml": "model: default", "output_config.json": "{}"}
    for name, text in other_configs.items():
        original_config.with_name(name).write_text(text, encoding="utf-8")

    def execute(jobs, emit, *, on_job, on_job_finished):
        on_job(job)
        emit("sample log")
        logged.set()
        assert release.wait(5)
        on_job_finished(job, "complete")
        return [JobResult(job, 0)]

    def capture_download(label, *, data, **kwargs):
        download_payloads.append(data)
        return download_button(label, data=data, **kwargs)

    def build_jobs(*args, **kwargs):
        job_requests.append(kwargs)
        return [job]

    monkeypatch.setattr(session, "run_processing_jobs", execute)
    monkeypatch.setattr(processing, "missing_default_processing_tools", lambda stages: [])
    monkeypatch.setattr(processing, "build_processing_jobs", build_jobs)
    monkeypatch.setattr(processing.st, "download_button", capture_download)
    monkeypatch.setattr(processing_queue, "_QUEUE_COMPONENT", None)
    app = AppTest.from_string(r'''
import pandas as pd
from doppler_manager.models import AcquisitionResult, FileRef, ScanResult
from doppler_manager.scan import ScanOptions
from doppler_manager.ui.processing import render_processing_tab

source = FileRef(r"\\server\DopplerHolography\a.holo", "a.holo", None, None, "holo")
scan = ScanResult(".", [AcquisitionResult("a", source_holo=source)])
render_processing_tab(scan, pd.DataFrame(scan.rows()), ".", ScanOptions(), lambda *_: scan)
''').run()

    assert not app.exception
    assert [tab.label for tab in app.tabs] == [
        "Launch config", "Holodoppler", "DopplerView", "EyeFlow", "AngioEye", "Logs"
    ]
    assert app.button(key="run_processing_button").label == "Run"
    assert app.button(key="run_processing_button").proto.disabled
    assert not app.multiselect
    assert any(item.value == "**Acquisitions**" for item in app.markdown)
    app.button(key="processing_choose_acquisitions").click().run()
    assert app.multiselect(key="processing_acquisition_picker").value == ["a"]
    assert app.button(key="processing_apply_acquisitions").label == "Apply"
    app.run()
    assert not app.multiselect
    assert not app.tabs[0].get("download_button")
    assert not app.tabs[-1].get("download_button")
    export_button, = app.get("download_button")
    assert export_button.proto.label == "Export logs"
    assert export_button.proto.disabled
    assert app.slider(key="processing_queue_width").value == 380
    app.slider(key="processing_queue_width").set_value(460).run()
    assert any("--dm-processing-rail-width:460px" in item.value for item in app.markdown)
    acquisition_row = app.button(key="processing_queue_file_0")
    assert acquisition_row.help == r"\\server\DopplerHolography\a.holo"
    acquisition_row.click().run()
    assert app.session_state["processing_log_file_filter"] == "a"
    assert app.session_state["processing_view"] == "Launch config"

    assert app.button(key="processing_execution_dv").label == "DV"
    assert app.button(key="processing_execution_dv").help == "DopplerView · Skip"
    for mode in ("Run", "If needed", "Skip", "Run"):
        app.button(key="processing_execution_dv").click().run()
        assert app.button(key="processing_execution_dv").label == "DV"
        assert app.button(key="processing_execution_dv").help == f"DopplerView · {mode}"
    assert not app.button(key="run_processing_button").proto.disabled
    assert [code.value for code in app.tabs[2].code] == ['{"original": true}']
    picker = app.tabs[2].pills[0]
    assert len(picker.options) == 4
    assert all("✓" in option for option in picker.options)
    app.tabs[2].toggle[0].set_value(True).run()
    app.tabs[2].text_area[0].set_value("broken JSON").run()
    assert app.button(key="run_processing_button").proto.disabled
    app.tabs[2].pills[0].set_value("models.yaml").run()
    assert [code.value for code in app.tabs[2].code] == ["model: default"]
    assert app.button(key="run_processing_button").proto.disabled
    app.tabs[2].toggle[0].set_value(True).run()
    app.tabs[2].text_area[0].set_value("model: edited").run()
    app.tabs[2].pills[0].set_value(original_config.name).run()
    if not app.tabs[2].text_area:
        app.tabs[2].toggle[0].set_value(True).run()
    app.tabs[2].text_area[0].set_value('{"original": false}').run()
    app.tabs[2].toggle[0].set_value(False).run()
    assert app.tabs[2].code[0].value == '{"original": false}'

    try:
        app.button(key="run_processing_button").click().run()
        assert not app.exception
        assert logged.wait(5)
        app.run()
        assert not app.exception
        assert app.session_state["processing_view"] == "Logs"
        assert app.button(key="run_processing_button").proto.disabled
        assert not app.get("download_button")[0].proto.disabled
        assert "sample log" in app.tabs[-1].code[0].value
        assert download_payloads[-1] == "[DopplerView] [a] sample log\n"
        assert job_requests[0]["config_files"]["dv"] == {
            **other_configs,
            original_config.name: '{"original": false}',
            "models.yaml": "model: edited",
        }
        assert original_config.read_text(encoding="utf-8") == '{"original": true}'
        assert original_config.with_name("models.yaml").read_text(encoding="utf-8") == "model: default"
    finally:
        release.set()
        run = app.session_state["processing_run"]
        run._thread.join(5)

    app.run()
    assert not app.exception
    assert app.tabs[-1].success[0].value == "Processing finished successfully."
    assert not app.button(key="run_processing_button").proto.disabled
    assert not app.get("download_button")[0].proto.disabled


def test_angioeye_requires_a_valid_cohort_upload_before_run(monkeypatch):
    upload = None
    requests = []
    postprocess_pipeline_choices = []
    file_uploader = processing.st.file_uploader
    settings = Path(os.environ["APPDATA"]) / "AngioEye" / "settings.json"
    settings.parent.mkdir(parents=True)
    original_config = '{"pipeline_visibility": {"analysis": true}}'
    edited_config = '{"pipeline_visibility": {"analysis": false, "summary": true}}'
    settings.write_text(original_config, encoding="utf-8")

    def pick_file(*args, **kwargs):
        if kwargs.get("key") == "angioeye_cohort_file":
            return upload
        return file_uploader(*args, **kwargs)

    def build_jobs(*args, **kwargs):
        requests.append(kwargs)
        return []

    def propose_postprocesses(*args, selected_pipelines):
        postprocess_pipeline_choices.append(selected_pipelines)
        return ()

    monkeypatch.setattr(processing.st, "file_uploader", pick_file)
    monkeypatch.setattr(processing, "missing_default_processing_tools", lambda stages: [])
    monkeypatch.setattr(processing, "_cached_angioeye_postprocesses", lambda: ())
    monkeypatch.setattr(processing, "_cached_processing_pipelines", lambda stage: ())
    monkeypatch.setattr(processing, "proposed_angioeye_postprocesses", propose_postprocesses)
    monkeypatch.setattr(processing, "build_processing_jobs", build_jobs)
    app = AppTest.from_string('''
import pandas as pd
from doppler_manager.models import AcquisitionResult, ScanResult
from doppler_manager.scan import ScanOptions
from doppler_manager.ui.processing import render_processing_tab

scan = ScanResult(".", [AcquisitionResult("case001")])
render_processing_tab(scan, pd.DataFrame(scan.rows()), ".", ScanOptions(), lambda *_: scan)
''').run()

    app.button(key="processing_execution_ef").click().run()
    app.button(key="processing_execution_ae").click().run()
    assert not app.tabs[3].multiselect
    assert not app.tabs[4].multiselect
    assert postprocess_pipeline_choices[-1] == ("analysis",)
    app.tabs[4].toggle[0].set_value(True).run()
    app.tabs[4].text_area[0].set_value(edited_config).run()
    assert postprocess_pipeline_choices[-1] == ("summary",)
    assert app.button(key="processing_execution_ae").label == "AE"
    assert app.button(key="processing_execution_ae").help == "AngioEye · Cohort list required"
    assert not app.button(key="run_processing_button").proto.disabled
    app.button(key="run_processing_button").click().run()
    assert not app.exception
    assert any(processing.COHORT_REQUIRED in item.value for item in app.markdown)
    assert not requests

    upload = SimpleNamespace(getvalue=lambda: b"[Controls]\ndifferent\n")
    app.run()
    assert app.button(key="processing_execution_ae").help == "AngioEye · Cohort list required"
    assert any("missing assignments for case001" in alert.value for alert in app.error)

    upload = SimpleNamespace(getvalue=lambda: b"[Controls]\ncase001\n")
    app.run()
    assert app.button(key="processing_execution_ae").help == "AngioEye · Run"
    app.button(key="run_processing_button").click().run()
    assert not app.exception
    request, = requests
    assert request["angioeye_cohorts"] == {"case001": "Controls"}
    assert request["config_files"]["ae"] == {"settings.json": edited_config}
    assert "eyeflow_pipelines" not in request
    assert "angioeye_pipelines" not in request
    assert settings.read_text(encoding="utf-8") == original_config

    upload = None
    app.run()
    assert app.button(key="processing_execution_ae").help == "AngioEye · Cohort list required"
    app.button(key="processing_options_info_button").click().run()
    assert not app.exception
    assert app.selectbox(key="processing_info_category").options == [
        "EyeFlow pipelines", "AngioEye pipelines", "AngioEye postprocesses",
    ]


def test_run_status_survives_log_eviction_and_includes_skips(tmp_path, monkeypatch):
    import doppler_manager.processing.execution.runner as runner

    entered = Event()
    release = Event()
    jobs = [
        ProcessingJob("file", stage, ("unused",), tmp_path, stage)
        for stage in ("hd", "dv", "ef")
    ]

    def execute(job, emit):
        if job.stage == "dv":
            entered.set()
            assert release.wait(5)
            return JobResult(job, 1)
        return JobResult(job, 0)

    monkeypatch.setattr(runner, "prepare_processing_output", lambda *args: None)
    monkeypatch.setattr(runner, "run_single_job", execute)
    run = ProcessingRun(jobs, selected_file_ids=["file"], allowed_apps=[], log_limit=1)
    assert run.snapshot().job_statuses == ("pending", "pending", "pending")
    run.start()
    try:
        assert entered.wait(5)
        snapshot = run.snapshot()
        assert snapshot.job_statuses == ("complete", "running", "pending")
        cells = _processing_cell_statuses(run, snapshot.job_statuses)
        assert cells[("file", "Holodoppler")] == ["complete"]
        assert _aggregate_processing_status(snapshot.job_statuses) == "running"
    finally:
        release.set()
        run._thread.join(5)
    assert run.snapshot().job_statuses == ("complete", "failed", "skipped")
    assert _aggregate_processing_status(run.snapshot().job_statuses) == "failed"
    assert len(run.snapshot().log_entries) == 1


def test_postprocess_and_pipeline_share_angioeye_status():
    jobs = [
        ProcessingJob(file, stage, (), Path("."), stage)
        for file, stage in [("a", "ae"), ("__angioeye_postprocess__", "ae_postprocess")]
    ]
    run = ProcessingRun(jobs, selected_file_ids=["a", "b"], allowed_apps=["AngioEye"])
    cells = _processing_cell_statuses(run, ["complete", "pending"])
    assert _aggregate_processing_status(cells[("a", "AngioEye")]) == "pending"
    assert cells[("b", "AngioEye")] == ["pending"]
    assert _aggregate_processing_status(["complete", "complete"]) == "complete"
    assert _aggregate_processing_status([]) == "pending"
