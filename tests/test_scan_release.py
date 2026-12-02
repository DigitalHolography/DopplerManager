from __future__ import annotations

import importlib
import runpy
import sys
from threading import Event

import pytest
from streamlit.testing.v1 import AppTest


def test_release_launcher_imports_as_a_script() -> None:
    from doppler_manager import launcher

    namespace = runpy.run_path(launcher.__file__, run_name="packaged_launcher_test")

    assert callable(namespace["main"])


def test_processing_cli_sentinel_dispatches_external_runner(monkeypatch) -> None:
    from doppler_manager import _external_cli_runner, launcher

    calls = []
    monkeypatch.setattr(
        _external_cli_runner,
        "main",
        lambda args: calls.append(args) or 7,
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "DopplerManager.exe",
            launcher.PROCESSING_CLI_SENTINEL,
            "ef",
            "--data",
            "sample.holo",
        ],
    )

    assert launcher._run_processing_cli_from_argv() == 7
    assert calls == [["ef", "--data", "sample.holo"]]


def test_app_entrypoint_imports_processing_modules() -> None:
    for module_name in (
        "doppler_manager.app",
        "doppler_manager.processing",
        "doppler_manager.ui.processing",
    ):
        sys.modules.pop(module_name, None)

    importlib.import_module("doppler_manager.app")

    assert "doppler_manager.processing" in sys.modules
    assert "doppler_manager.ui.processing" in sys.modules


def test_scan_root_drop_helper_is_optional_when_component_is_not_registered(
    monkeypatch,
) -> None:
    from doppler_manager.ui import scan

    def broken_helper(**_kwargs) -> None:
        raise ValueError("Component 'scan_root_drop_helper' is not registered")

    monkeypatch.setattr(scan, "_SCAN_ROOT_DROP_HELPER", broken_helper)

    scan._render_scan_root_drop_helper()


@pytest.mark.parametrize("choose_folder", [True, False])
def test_browse_keeps_folder_selection_across_reruns(tmp_path, monkeypatch, choose_folder) -> None:
    from doppler_manager import app as manager_app
    from doppler_manager.models import ScanResult
    from doppler_manager.ui import scan

    selected_folder = tmp_path / "Selected folder"
    selected_folder.mkdir()
    typed_folder = tmp_path / "Typed folder"
    release_picker = Event()
    opened_picker = Event()
    scan_roots = []

    def pick_folder(initial_dir):
        assert initial_dir == str(tmp_path)
        opened_picker.set()
        assert release_picker.wait(5)
        return str(selected_folder) if choose_folder else ""

    def scan_with_options(root, _options):
        scan_roots.append(root)
        return ScanResult(root, [])

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(scan, "_pick_scan_root", pick_folder)
    monkeypatch.setattr(manager_app, "preload_processing_catalogs", lambda: None)
    monkeypatch.setattr(manager_app, "scan_with_options", scan_with_options)
    app = AppTest.from_string("from doppler_manager.app import main\nmain()").run()
    original_input_id = app.text_input[0].proto.id
    try:
        next(button for button in app.button if button.label == "Browse").click().run()
        assert not app.exception
        assert opened_picker.wait(5)
        assert next(button for button in app.button if button.label == "Browse").proto.disabled
        app.text_input[0].set_value(str(typed_folder)).run()
        assert app.text_input[0].value == str(typed_folder)
        pending = app.session_state[scan.SCAN_ROOT_BROWSE_RESULT_KEY]
    finally:
        release_picker.set()

    pending.result(timeout=5)
    app.run()
    expected_root = selected_folder if choose_folder else typed_folder
    assert not app.exception
    assert app.text_input[0].value == str(expected_root)
    assert (app.text_input[0].proto.id != original_input_id) == choose_folder
    assert not next(button for button in app.button if button.label == "Browse").proto.disabled

    app.button(key="scan_button").click().run()
    assert not app.exception
    assert scan_roots == [str(expected_root)]
