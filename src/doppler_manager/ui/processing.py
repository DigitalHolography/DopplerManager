from __future__ import annotations

import copy
import json
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from doppler_manager.logs import log_manager
from doppler_manager.models import AcquisitionResult, ScanResult
from doppler_manager.processing import (
    PROCESSING_STAGES,
    build_processing_jobs,
    discover_angioeye_postprocesses,
    discover_processing_pipelines,
    proposed_angioeye_postprocesses,
    missing_default_processing_tools,
    needed_processing_stages,
)
from doppler_manager.processing.apps.angioeye import resolve_angioeye_cohorts
from doppler_manager.processing.execution.session import ProcessingRun, ProcessingRunSnapshot
from doppler_manager.scan import ScanOptions
from doppler_manager.ui.processing_config import render_holodoppler_config, render_roaming_config
from doppler_manager.ui.processing_queue import (
    DEFAULT_QUEUE_WIDTH,
    QUEUE_WIDTH_KEY,
    ProcessingQueueRow,
    render_processing_queue,
    render_processing_queue_header,
)


STAGE_OPTIONS = {
    "hd": "Holodoppler",
    "dv": "DopplerView",
    "ef": "EyeFlow",
    "ae": "AngioEye",
}

LOG_LIMIT = 700
PROCESSING_ACQUISITIONS_KEY = "processing_acquisitions"
PROCESSING_ACQUISITION_PICKER_KEY = "processing_acquisition_picker"
PROCESSING_STAGE_MODES_KEY = "processing_stage_modes"
STAGE_MODES = {"skip": "Skip", "run": "Run", "needed": "If needed"}
COHORT_REQUIRED = "Upload an AngioEye cohort list in Application configuration → AngioEye."
PROCESSING_LOG_ENTRIES_KEY = "processing_log_entries"
PROCESSING_RUN_KEY = "processing_run"
PROCESSING_RUN_CONTEXT_KEY = "processing_run_context"
PROCESSING_RUN_FINALIZED_KEY = "processing_run_finalized"
PROCESSING_CURRENT_SCAN_CONTEXT_KEY = "processing_current_scan_context"
PROCESSING_LOG_ALL_FILES = "All files"
PROCESSING_LOG_ALL_APPS = "All apps"
PROCESSING_LOG_FILE_FILTER_KEY = "processing_log_file_filter"
PROCESSING_LOG_MANAGER_APP = "DopplerManager"
PROCESSING_VIEW_KEY = "processing_view"
PROCESSING_OPEN_LOGS_KEY = "processing_open_logs"
PROCESSING_INFO_OPTIONS = {
    "EyeFlow pipelines": "ef",
    "AngioEye pipelines": "ae",
    "AngioEye postprocesses": "postprocesses",
}
INPUT_METHOD_LABELS = {
    "single_file": "single file",
    "file_batch": "file batch",
    "cohort_batch": "cohort batch",
    "zip_batch": "ZIP batch",
}


@st.cache_resource(show_spinner=False)
def _cached_angioeye_postprocesses() -> tuple[Any, ...]:
    """Keep decorator discovery cached across Streamlit reruns."""

    return discover_angioeye_postprocesses()


@st.cache_resource(show_spinner=False)
def _cached_processing_pipelines(stage: str) -> tuple[Any, ...]:
    """Keep decorator discovery cached across Streamlit reruns."""

    return discover_processing_pipelines(stage)


def _render_processing_run_contents(run: ProcessingRun, queue_paths: dict[str, str]) -> None:
    snapshot = run.snapshot()
    _render_processing_run_logs(run, snapshot, queue_paths)

    if snapshot.status in {"pending", "running"}:
        st.info(
            "Processing is running. Changes in Launch config apply to the next run."
        )
        return

    if _finalize_processing_run(run):
        st.rerun()


_render_processing_run_fragment = (
    st.fragment(run_every="1s")(_render_processing_run_contents)
    if hasattr(st, "fragment")
    else _render_processing_run_contents
)


def _render_processing_queue_rows(
    paths: dict[str, str], run: ProcessingRun | None,
) -> None:
    file_statuses: dict[str, list[str]] = {}
    if run is not None:
        cells = _processing_cell_statuses(run, run.snapshot().job_statuses)
        for (file_id, _app), statuses in cells.items():
            if file_id in paths and _matches_run_path(run, file_id, paths):
                file_statuses.setdefault(file_id, []).extend(statuses)
    rows = [
        ProcessingQueueRow(file_id, path, _aggregate_processing_status(file_statuses.get(file_id, [])))
        for file_id, path in paths.items()
    ]
    render_processing_queue(
        rows,
        st.session_state.get(PROCESSING_LOG_FILE_FILTER_KEY, PROCESSING_LOG_ALL_FILES),
        _select_processing_logs,
    )


_render_processing_queue_fragment = st.fragment(run_every="1s")(_render_processing_queue_rows)


def render_processing_tab(
    scan_result: ScanResult,
    filtered: pd.DataFrame,
    root_input: str,
    scan_options: ScanOptions,
    refresh_scan,
) -> None:
    st.session_state[PROCESSING_CURRENT_SCAN_CONTEXT_KEY] = _scan_context_key(
        root_input,
        scan_options,
    )
    stored_run = st.session_state.get(PROCESSING_RUN_KEY)
    processing_run = stored_run if isinstance(stored_run, ProcessingRun) else None
    run_is_active = (
        processing_run is not None
        and not st.session_state.get(PROCESSING_RUN_FINALIZED_KEY, False)
    )

    with st.container(horizontal=True, gap="small"):
        run_action = st.container(width="content")
        with st.container(width="content"):
            if run_is_active:
                _render_processing_log_export_fragment()
            else:
                _render_processing_log_export()
    filtered_ids = filtered["acquisition"].tolist()
    selected_ids = _selected_processing_acquisitions(filtered_ids)
    acquisitions_by_id = {item.acquisition_id: item for item in scan_result.acquisitions}
    selected_acquisitions = [acquisitions_by_id[file_id] for file_id in selected_ids]
    selected_paths = {item.acquisition_id: _processing_input_path(item) for item in selected_acquisitions}
    queue_paths = selected_paths
    if run_is_active and processing_run is not None:
        queue_paths = {
            file_id: processing_run.selected_file_paths.get(file_id, selected_paths.get(file_id, file_id))
            for file_id in processing_run.selected_file_ids
        }
    launch_feedback = st.empty()

    if st.session_state.pop(PROCESSING_OPEN_LOGS_KEY, False):
        st.session_state[PROCESSING_VIEW_KEY] = "Logs"
    width = st.session_state.setdefault(QUEUE_WIDTH_KEY, DEFAULT_QUEUE_WIDTH)
    st.markdown(
        f"<style>.st-key-processing_workspace{{--dm-processing-rail-width:{int(width)}px}}</style>",
        unsafe_allow_html=True,
    )
    with st.container(key="processing_workspace"):
        config_tab, logs_tab = st.tabs(
            ["Launch config", "Logs"], key=PROCESSING_VIEW_KEY, on_change="rerun"
        )
        with st.container(key="processing_queue_panel"):
            if render_processing_queue_header(can_choose=bool(filtered_ids)):
                st.session_state.pop(PROCESSING_ACQUISITION_PICKER_KEY, None)
                _render_acquisition_selection_dialog(filtered_ids, selected_ids)
            if run_is_active:
                _render_processing_queue_fragment(queue_paths, processing_run)
            else:
                _render_processing_queue_rows(queue_paths, processing_run)
        with config_tab:
            selected_stages = _render_launch_config(
                selected_acquisitions,
                selected_paths,
                bool(filtered_ids),
                root_input,
                scan_options,
                refresh_scan,
                run_action,
                launch_feedback,
                run_is_active,
            )
        with logs_tab:
            _render_processing_summary()
            if processing_run is not None:
                _render_processing_run_panel(processing_run, queue_paths)
            elif _has_processing_output():
                _render_processing_log_view(selected_ids, selected_stages)
            else:
                st.caption("No processing logs yet.")


def _processing_input_path(acquisition: AcquisitionResult) -> str:
    source = acquisition.source_holo or acquisition.acquisition_dir
    return source.path if source is not None else acquisition.acquisition_id


def _render_launch_config(
    selected_acquisitions: list[AcquisitionResult],
    selected_paths: dict[str, str],
    has_filtered_acquisitions: bool,
    root_input: str,
    scan_options: ScanOptions,
    refresh_scan,
    run_action,
    launch_feedback,
    run_is_active: bool,
) -> list[str]:
    if not has_filtered_acquisitions:
        run_action.button("Run", type="primary", disabled=True, key="run_processing_button")
        st.warning("No acquisition matches the active filters.")
        return []
    selected_ids = list(selected_paths)
    modes = st.session_state.get(PROCESSING_STAGE_MODES_KEY, {})
    selected_stages = [stage for stage in PROCESSING_STAGES if modes.get(stage, "skip") != "skip"]
    only_incomplete_stages = {stage for stage in selected_stages if modes[stage] == "needed"}
    execution_slot = st.container()

    runnable_stages = needed_processing_stages(
        selected_acquisitions,
        selected_stages,
        only_incomplete_stages=only_incomplete_stages,
    )
    (
        selected_angioeye_postprocesses,
        config_files,
        invalid_configs,
        angioeye_cohorts,
        cohort_upload_error,
    ) = _render_processing_options(
        selected_acquisitions,
        selected_stages,
        runnable_stages,
    )
    tool_stages = list(runnable_stages)
    if selected_angioeye_postprocesses and "ae" not in tool_stages:
        tool_stages.append("ae")
    cohort_error = None
    if (modes.get("ae") == "run" or "ae" in tool_stages) and angioeye_cohorts is None:
        cohort_error = cohort_upload_error or COHORT_REQUIRED
    with execution_slot:
        _render_processing_scope(modes, cohort_required=cohort_error is not None)
    missing_tools = missing_default_processing_tools(tool_stages)
    if missing_tools:
        missing_labels = ", ".join(STAGE_OPTIONS[stage] for stage in missing_tools)
        st.warning(
            f"Missing processing package(s): {missing_labels}. "
            "Run `scripts\\sync_processing.ps1`, then restart the app."
        )

    can_run = bool(
        selected_ids
        and not missing_tools
        and cohort_error is None
        and (runnable_stages or selected_angioeye_postprocesses)
        and invalid_configs.isdisjoint(tool_stages)
        and ("hd" not in runnable_stages or config_files["hd"])
    )
    no_incomplete_selected_scope = bool(
        selected_ids
        and selected_stages
        and not runnable_stages
        and not selected_angioeye_postprocesses
    )
    run_button_help = (
        "No files need to be processed: no selected acquisition is missing or needs "
        "review for the chosen processing method(s)."
        if no_incomplete_selected_scope
        else None
    )
    if not can_run and cohort_error is None:
        if no_incomplete_selected_scope:
            st.caption(
                "Selected stages are already complete for the selected acquisitions."
            )
        else:
            st.caption(
                "Select acquisitions and configure a stage or postprocess to run."
            )
    run_clicked = run_action.button(
        "Run",
        type="primary",
        disabled=run_is_active or (not can_run and cohort_error is None),
        help=run_button_help,
        key="run_processing_button",
    )

    if run_clicked and not run_is_active and cohort_error is not None:
        _render_cohort_required_dialog(cohort_error)
    elif run_clicked and can_run and not run_is_active:
        try:
            jobs = build_processing_jobs(
                selected_acquisitions,
                selected_ids,
                selected_stages,
                hd_settings_path=None,
                cache_dir=Path(".doppler_cache"),
                only_incomplete_stages=only_incomplete_stages,
                angioeye_postprocesses=selected_angioeye_postprocesses,
                config_files=config_files,
                angioeye_cohorts=angioeye_cohorts if "ae" in selected_stages else None,
            )
        except Exception as exc:  # noqa: BLE001
            log_manager(f"[FAIL] Could not build processing jobs: {exc}\n{traceback.format_exc()}")
            launch_feedback.error(str(exc))
            return selected_stages
        if not jobs:
            launch_feedback.info("No selected stage needs processing.")
            return selected_stages

        processing_run = ProcessingRun(
            jobs,
            selected_file_ids=selected_ids,
            selected_file_paths=selected_paths,
            allowed_apps=_processing_app_labels(selected_stages),
            log_limit=LOG_LIMIT,
        )
        st.session_state[PROCESSING_RUN_KEY] = processing_run
        st.session_state[PROCESSING_RUN_CONTEXT_KEY] = (
            str(root_input),
            copy.deepcopy(scan_options),
            refresh_scan,
        )
        st.session_state[PROCESSING_RUN_FINALIZED_KEY] = False
        st.session_state.pop("processing_summary", None)
        st.session_state.processing_log = []
        st.session_state[PROCESSING_LOG_ENTRIES_KEY] = []
        processing_run.start()
        st.session_state[PROCESSING_OPEN_LOGS_KEY] = True
        st.rerun()
    return selected_stages


def _render_processing_run_panel(run: ProcessingRun, queue_paths: dict[str, str]) -> None:
    if not st.session_state.get(PROCESSING_RUN_FINALIZED_KEY, False):
        _render_processing_run_fragment(run, queue_paths)
        return

    _render_processing_run_logs(run, run.snapshot(), queue_paths)


def _matches_run_path(run: ProcessingRun, file_id: str, paths: dict[str, str]) -> bool:
    return (
        file_id not in paths
        or file_id not in run.selected_file_paths
        or run.selected_file_paths[file_id] == paths[file_id]
    )


def _render_processing_run_logs(
    run: ProcessingRun, snapshot: ProcessingRunSnapshot, queue_paths: dict[str, str],
) -> None:
    allowed_files = [
        file_id for file_id in run.selected_file_ids if _matches_run_path(run, file_id, queue_paths)
    ]
    cell_statuses = _processing_cell_statuses(run, snapshot.job_statuses)
    _render_processing_log_view(
        list(dict.fromkeys((*run.selected_file_ids, *queue_paths))),
        [],
        entries=snapshot.log_entries,
        allowed_file_ids=allowed_files,
        allowed_apps=run.allowed_apps,
        cell_statuses={cell: statuses for cell, statuses in cell_statuses.items() if cell[0] in allowed_files},
    )


def _scan_context_key(root_input: str, scan_options: ScanOptions) -> tuple[object, ...]:
    return (
        str(root_input),
        int(scan_options.max_depth),
        int(scan_options.max_entries),
        int(scan_options.preview_limit_per_stage),
        bool(scan_options.read_versions),
        tuple(sorted(scan_options.holo_filter_ids or ())),
        tuple(scan_options.holo_filter_entries or ()),
    )


def _finalize_processing_run(run: ProcessingRun) -> bool:
    if not run.claim_completion():
        return False

    snapshot = run.snapshot()
    failures = [result for result in snapshot.results if not result.succeeded]
    if snapshot.error:
        summary = f"Processing failed: {snapshot.error}"
    elif failures:
        summary = f"Processing finished with {len(failures)} failed job(s)."
    else:
        summary = "Processing finished successfully."

    context = st.session_state.get(PROCESSING_RUN_CONTEXT_KEY)
    current_scan_context = st.session_state.get(PROCESSING_CURRENT_SCAN_CONTEXT_KEY)
    if isinstance(context, tuple) and len(context) == 3:
        original_root, original_options, refresh_scan = context
        if (
            current_scan_context
            == _scan_context_key(str(original_root), original_options)
        ):
            run.append_manager_log("[SCAN] Refreshing acquisition index...")
            try:
                st.session_state.scan_result = refresh_scan(
                    original_root,
                    original_options,
                )
            except Exception as exc:  # noqa: BLE001
                run.append_manager_log(f"[SCAN] Refresh failed: {exc}")
                summary += " Scan refresh failed."
            else:
                run.append_manager_log("[SCAN] Refresh complete.")

    snapshot = run.snapshot()
    st.session_state.processing_log = [
        str(entry["line"]) for entry in snapshot.log_entries
    ]
    st.session_state[PROCESSING_LOG_ENTRIES_KEY] = list(snapshot.log_entries)
    st.session_state.processing_summary = summary
    st.session_state[PROCESSING_RUN_FINALIZED_KEY] = True
    return True


def _selected_processing_acquisitions(filtered_ids: list[str]) -> list[str]:
    scope = tuple(filtered_ids)
    previous_scope, selected_ids = st.session_state.get(PROCESSING_ACQUISITIONS_KEY, (None, []))
    if scope != previous_scope:
        selected_ids = filtered_ids if len(filtered_ids) == 1 else []
        st.session_state[PROCESSING_ACQUISITIONS_KEY] = (scope, selected_ids)
    return selected_ids


@st.dialog("Choose acquisitions", icon=":material/checklist:", on_dismiss="rerun")
def _render_acquisition_selection_dialog(filtered_ids: list[str], selected_ids: list[str]) -> None:
    selection = _render_acquisition_selection(st, filtered_ids, selected_ids)
    if st.button("Apply", type="primary", key="processing_apply_acquisitions"):
        st.session_state[PROCESSING_ACQUISITIONS_KEY] = (tuple(filtered_ids), selection)
        st.rerun()


def _render_acquisition_selection(
    container, filtered_ids: list[str], selected_ids: list[str],
) -> list[str]:
    with container.container(key="processing_acquisition_selection"):
        selected_ids = st.multiselect(
            "Acquisitions",
            filtered_ids,
            default=selected_ids,
            key=PROCESSING_ACQUISITION_PICKER_KEY,
            label_visibility="collapsed",
        )
        st.caption(f"{len(selected_ids)} of {len(filtered_ids)} selected")
        return selected_ids


def _render_processing_scope(modes: dict[str, str], *, cohort_required: bool) -> None:
    legend = {**STAGE_MODES, "cohort": "Cohort list required"}
    with st.container(border=True, key="processing_stage_selection"):
        st.markdown("#### Execution")
        with st.container(key="processing_execution_graph"):
            columns = st.columns(
                [1, 0.18, 1, 0.18, 1, 0.18, 1], gap="small", vertical_alignment="center"
            )
            for index, stage in enumerate(PROCESSING_STAGES):
                mode = modes.get(stage, "skip")
                display_mode = "cohort" if stage == "ae" and cohort_required else mode
                if index:
                    columns[2 * index - 1].markdown(
                        '<div class="dm-execution-arrow" aria-hidden="true">→</div>',
                        unsafe_allow_html=True,
                    )
                with columns[2 * index].container(key=f"processing_node_{stage}_{display_mode}"):
                    st.button(
                        stage.upper(),
                        help=f"{STAGE_OPTIONS[stage]} · {legend[display_mode]}",
                        on_click=_cycle_processing_stage,
                        args=(stage,),
                        key=f"processing_execution_{stage}",
                        width="stretch",
                    )
        st.markdown(
            '<div class="dm-execution-legend">'
            + "".join(
                f'<span class="dm-execution-legend-{mode}"><i aria-hidden="true">−</i>{label}</span>'
                for mode, label in legend.items()
            )
            + "</div>",
            unsafe_allow_html=True,
        )
        st.caption("Click an app to cycle modes. If needed includes missing or needs-review outputs.")


def _cycle_processing_stage(stage: str) -> None:
    modes = st.session_state.setdefault(PROCESSING_STAGE_MODES_KEY, {})
    order = tuple(STAGE_MODES)
    modes[stage] = order[(order.index(modes.get(stage, "skip")) + 1) % len(order)]


def _render_processing_options(
    selected_acquisitions: list[AcquisitionResult],
    selected_stages: list[str],
    runnable_stages: list[str],
) -> tuple[
    tuple[str, ...],
    dict[str, dict[str, str]],
    set[str],
    dict[str, str] | None,
    str | None,
]:
    with st.container(key="processing_options"):
        with st.container(
            horizontal=True,
            vertical_alignment="center",
            gap="small",
            key="processing_options_header",
        ):
            st.markdown(
                '<div class="dm-processing-options-heading">Application configuration</div>',
                unsafe_allow_html=True,
            )
            help_clicked = st.button(
                "",
                icon=":material/help_outline:",
                help="Show pipeline and postprocess descriptions",
                type="tertiary",
                width="content",
                key="processing_options_info_button",
            )
        if help_clicked:
            _render_processing_info_dialog()
        if not selected_acquisitions:
            st.session_state.pop("angioeye_postprocesses", None)
        hd, dv, ef, ae = st.tabs(list(STAGE_OPTIONS.values()), key="processing_app_config_tabs")
        configs: dict[str, dict[str, str]] = {}
        valid = {}
        with hd:
            configs["hd"], valid["hd"] = render_holodoppler_config()
        with dv:
            configs["dv"], valid["dv"] = render_roaming_config("dv")
        with ef:
            configs["ef"], valid["ef"] = render_roaming_config("ef")
        with ae:
            cohorts, cohort_error = _render_angioeye_cohort_list(selected_acquisitions)
            postprocess_slot = st.container()
            configs["ae"], valid["ae"] = render_roaming_config("ae")
            postprocesses = ()
            if "ae" in selected_stages and selected_acquisitions:
                configured_pipelines = (
                    _angioeye_configured_pipelines(configs["ae"])
                    if "ae" in runnable_stages
                    else None
                )
                with postprocess_slot:
                    postprocesses = _render_postprocess_selection(
                        selected_acquisitions, configured_pipelines,
                    )
    invalid_configs = {stage for stage, is_valid in valid.items() if not is_valid}
    return postprocesses, configs, invalid_configs, cohorts, cohort_error


def _render_angioeye_cohort_list(
    acquisitions: list[AcquisitionResult],
) -> tuple[dict[str, str] | None, str | None]:
    with st.container(width=400):
        upload = st.file_uploader(
            "Cohort assignments (.txt)",
            type=["txt"],
            key="angioeye_cohort_file",
            help="Use [cohort name] headings and one acquisition path or name per line, as for the EyeFlow export.",
        )
    if upload is None:
        return None, None
    try:
        assignments = resolve_angioeye_cohorts(acquisitions, upload.getvalue().decode("utf-8-sig"))
    except UnicodeDecodeError:
        error = "Save the AngioEye cohort list as a UTF-8 text file."
    except ValueError as exc:
        error = str(exc)
    else:
        return assignments, None
    st.error(error)
    return None, error


@st.dialog("AngioEye cohort assignments required")
def _render_cohort_required_dialog(reason: str) -> None:
    st.write(reason)


@st.dialog(
    "Processing information",
    width="large",
    icon=":material/help_outline:",
    on_dismiss="rerun",
)
def _render_processing_info_dialog() -> None:
    selection_columns = st.columns(2)
    category = selection_columns[0].selectbox(
        "Information type",
        list(PROCESSING_INFO_OPTIONS),
        key="processing_info_category",
    )
    stage_or_postprocesses = PROCESSING_INFO_OPTIONS[category]

    if stage_or_postprocesses == "postprocesses":
        descriptors = tuple(
            descriptor
            for descriptor in _cached_angioeye_postprocesses()
            if descriptor.visibility != "hidden"
        )
        _render_processing_information(
            descriptors,
            empty_message=(
                "No AngioEye postprocesses were discovered. Install the optional "
                "AngioEye processing package and restart the application if needed."
            ),
            show_input_methods=True,
            selector_container=selection_columns[1],
        )
        return

    _render_processing_information(
        _cached_processing_pipelines(stage_or_postprocesses),
        empty_message=(
            f"No {category.lower()} were discovered. Install the corresponding "
            "optional processing package and restart the application if needed."
        ),
        selector_container=selection_columns[1],
    )


def _render_processing_information(
    descriptors: Sequence[Any],
    *,
    empty_message: str,
    show_input_methods: bool = False,
    selector_container=None,
) -> None:
    if not descriptors:
        st.info(empty_message)
        return

    descriptor_names = [descriptor.name for descriptor in descriptors]
    selector = st if selector_container is None else selector_container
    selected_name = selector.selectbox(
        "Postprocess" if show_input_methods else "Pipeline",
        descriptor_names,
        key="processing_info_descriptor",
    )
    descriptor = next(
        descriptor for descriptor in descriptors if descriptor.name == selected_name
    )
    _render_processing_descriptor(descriptor, show_input_methods=show_input_methods)


def _render_processing_descriptor(
    descriptor: Any,
    *,
    show_input_methods: bool,
) -> None:
    title = f"**{descriptor.name}**"
    if show_input_methods:
        input_methods = ", ".join(
            INPUT_METHOD_LABELS.get(method, method.replace("_", " "))
            for method in getattr(descriptor, "input_methods", ())
        )
        if input_methods:
            title += f"\n\n*Allowed inputs: {input_methods}*"
    st.markdown(f"## {title}")
    st.markdown(descriptor.description or "No description provided by the decorator.")
    if not descriptor.available:
        reason = ", ".join(
            (
                *getattr(descriptor, "missing_deps", ()),
                *getattr(descriptor, "missing_pipelines", ()),
            )
        )
        if not reason:
            reason = str(getattr(descriptor, "error_msg", "") or "").strip()
        st.caption("Unavailable" + (f": {reason}" if reason else "."))


def _render_postprocess_selection(
    selected_acquisitions: list[AcquisitionResult],
    selected_angioeye_pipelines: tuple[str, ...] | None,
) -> tuple[str, ...]:
    if not selected_acquisitions:
        st.caption(
            "Select at least one acquisition to show compatible postprocesses."
        )
        return ()

    proposed = proposed_angioeye_postprocesses(
        _cached_angioeye_postprocesses(),
        len(selected_acquisitions),
        selected_pipelines=selected_angioeye_pipelines,
    )
    if not proposed:
        st.caption(
            "No AngioEye postprocess supports this selection size and pipeline "
            "selection. "
            "ZIP postprocess mode is not available from the acquisition scan."
        )
        return ()

    options = [postprocess.name for postprocess in proposed]
    selected = st.multiselect(
        "AngioEye postprocesses",
        options,
        default=[],
        key="angioeye_postprocesses",
    )
    return tuple(selected)


def _angioeye_configured_pipelines(config: dict[str, str]) -> tuple[str, ...] | None:
    settings = json.loads(config.get("settings.json", "{}"))
    visibility = settings.get("postprocess_visibility")
    if not isinstance(visibility, dict):
        visibility = settings.get("pipeline_visibility")
    if not isinstance(visibility, dict):
        return None

    configured = {name: enabled for name, enabled in visibility.items() if isinstance(enabled, bool)}
    return tuple(name for name, enabled in configured.items() if enabled) if configured else None


def _render_processing_summary() -> None:
    summary = st.session_state.get("processing_summary")
    if not summary:
        return
    if "failed" in summary:
        st.warning(summary)
    else:
        st.success(summary)


def _has_processing_output() -> bool:
    return bool(
        st.session_state.get(PROCESSING_LOG_ENTRIES_KEY)
        or st.session_state.get("processing_log")
        or st.session_state.get("processing_summary")
    )


def _render_processing_log_export() -> None:
    run = st.session_state.get(PROCESSING_RUN_KEY)
    entries = _processing_log_entries(
        run.snapshot().log_entries if isinstance(run, ProcessingRun) else None
    )
    lines = []
    for entry in entries:
        files = ", ".join(entry["files"])
        context = f"[{entry['app']}]" + (f" [{files}]" if files else "")
        lines.append(f"{context} {entry['line']}\n")
    st.download_button(
        "Export logs",
        data="".join(lines),
        file_name="doppler_manager_processing.log",
        mime="text/plain",
        disabled=not entries,
        on_click="ignore",
        key="processing_export_logs",
    )


_render_processing_log_export_fragment = st.fragment(run_every="1s")(
    _render_processing_log_export
)


def _processing_app_labels(stages: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(_processing_app_label(stage) for stage in stages))


def _render_processing_log_view(
    selected_file_ids: list[str],
    selected_stages: list[str],
    *,
    entries: Sequence[dict[str, object]] | None = None,
    allowed_file_ids: list[str] | None = None,
    allowed_apps: tuple[str, ...] | None = None,
    cell_statuses: dict[tuple[str, str], list[str]] | None = None,
) -> tuple[str, str, object]:
    selected_log_file, selected_log_app = _render_log_filters(
        selected_file_ids,
        selected_stages,
        allowed_apps=allowed_apps,
        cell_statuses=cell_statuses,
    )
    st.markdown("#### Log")
    log_placeholder = st.empty()
    _render_previous_log(
        log_placeholder,
        file_filter=selected_log_file,
        app_filter=selected_log_app,
        allowed_file_ids=(
            selected_file_ids if allowed_file_ids is None else allowed_file_ids
        ),
        allowed_apps=(
            _processing_app_labels(selected_stages)
            if allowed_apps is None
            else allowed_apps
        ),
        entries=entries,
    )
    return selected_log_file, selected_log_app, log_placeholder


def _render_log_filters(
    selected_file_ids: list[str],
    selected_stages: list[str],
    *,
    allowed_apps: tuple[str, ...] | None = None,
    cell_statuses: dict[tuple[str, str], list[str]] | None = None,
) -> tuple[str, str]:
    file_options = list(dict.fromkeys(str(file_id) for file_id in selected_file_ids))
    app_options = list(STAGE_OPTIONS.values())
    file_options = [PROCESSING_LOG_ALL_FILES, *file_options]
    app_options = [PROCESSING_LOG_ALL_APPS, *app_options]

    file_key = PROCESSING_LOG_FILE_FILTER_KEY
    app_key = "processing_log_app_filter"
    if st.session_state.get(file_key) not in file_options:
        st.session_state[file_key] = file_options[0]
    if st.session_state.get(app_key) not in app_options:
        st.session_state[app_key] = app_options[0]

    file_count = len(file_options) - 1
    st.markdown(
        '<div class="dm-log-table-heading">'
        '<div><h4>Processing logs '
        f'<span class="dm-log-file-count">{file_count} '
        f'{"file" if file_count == 1 else "files"}</span></h4>'
        '<p>Select a cell, file, or app to view its logs.</p></div>'
        '<div class="dm-log-legend">'
        '<span><i class="dm-log-dot pending"></i>Waiting</span>'
        '<span><i class="dm-log-dot running"></i>Running</span>'
        '<span><i class="dm-log-dot complete"></i>Complete</span>'
        '<span><i class="dm-log-dot failed"></i>Failed</span>'
        '</div></div>',
        unsafe_allow_html=True,
    )
    styles = ["""
        .dm-log-table-heading {
            display: flex; align-items: center; justify-content: space-between;
            flex-wrap: wrap; gap: .6rem; margin: .5rem 0 .15rem;
        }
        .dm-log-table-heading h4 {margin: 0; padding: 0; font-size: 1.05rem;}
        .dm-log-table-heading p {
            margin: .25rem 0 0; font-size: .8rem; color: var(--dm-muted, #9ca3af);
        }
        .dm-log-file-count {
            display: inline-block; margin-left: .4rem; padding: .15rem .5rem;
            border-radius: 1rem; background: rgba(148, 163, 184, .12);
            color: var(--dm-muted, #9ca3af); font-size: .72rem; font-weight: 500;
            vertical-align: middle;
        }
        .dm-log-legend {display: flex; flex-wrap: wrap; gap: .8rem;}
        .dm-log-legend span {
            display: inline-flex; align-items: center; gap: .3rem;
            font-size: .72rem; color: var(--dm-muted, #9ca3af);
        }
        .dm-log-dot {width: .45rem; height: .45rem; border-radius: 50%;}
        .dm-log-dot.pending {background: #94a3b8;}
        .dm-log-dot.running {background: var(--dm-action-hover, #0e7490);}
        .dm-log-dot.complete {background: #4ade80;}
        .dm-log-dot.failed {background: #fb7185;}
        .st-key-processing_log_table {
            border-color: var(--dm-border, #2a3548) !important;
            border-radius: 12px; background: var(--dm-surface, #111827);
            padding: .7rem !important;
        }
        .st-key-processing_log_table [data-testid="stVerticalBlock"] {gap: .35rem;}
        .st-key-processing_log_table [data-testid="stHorizontalBlock"] {gap: .4rem;}
        .st-key-processing_log_table button {
            min-height: 2.1rem; padding: .25rem .6rem; border-radius: 7px;
            transition: filter .15s ease, box-shadow .15s ease;
        }
        .st-key-processing_log_table button p {
            font-size: .8rem; overflow: hidden; text-overflow: ellipsis;
            white-space: nowrap;
        }
        .st-key-processing_log_table button:hover {filter: brightness(1.25);}
        .st-key-processing_log_table button:focus-visible {
            outline: 2px solid var(--dm-accent, #22d3ee); outline-offset: 2px;
        }
    """]
    with st.container(
        height="content" if file_count <= 5 else 304,
        border=True,
        key="processing_log_table",
    ):
        for row, file_id in enumerate(file_options):
            columns = st.columns([2, 1, 1, 1, 1], gap="small")
            for col, app in enumerate(app_options):
                statuses = [
                    status
                    for (cell_file, cell_app), values in (cell_statuses or {}).items()
                    if (row == 0 or cell_file == file_id)
                    and (col == 0 or cell_app == app)
                    for status in values
                ]
                status = _aggregate_processing_status(statuses)
                key = f"processing_log_cell_{row}_{col}"
                selected = (
                    st.session_state[file_key] == file_id
                    and st.session_state[app_key] == app
                )
                background, foreground = {
                    "pending": ("rgba(148, 163, 184, .10)", "#cbd5e1"),
                    "running": ("var(--dm-action-hover, #0e7490)", "#ffffff"),
                    "complete": ("rgba(34, 197, 94, .18)", "#86efac"),
                    "failed": ("rgba(244, 63, 94, .18)", "#fda4af"),
                }[status]
                styles.append(
                    f".st-key-{key} button {{background:{background} !important;"
                    f"color:{foreground} !important;"
                    f"border:1px solid {foreground if selected else 'transparent'} !important;"
                    f"box-shadow:{'inset 0 0 0 1px ' + foreground if selected else 'none'} !important;"
                    f"{'justify-content:flex-start;' if col == 0 and row else ''}"
                    f"{'font-weight:650;' if row == 0 or col == 0 else ''}}}"
                    f".st-key-{key} button p {{color:{foreground} !important;}}"
                )
                label = (
                    ("All" if col == 0 else list(STAGE_OPTIONS)[col - 1].upper())
                    if row == 0
                    else (file_id if col == 0 else "Logs")
                )
                columns[col].button(
                    label,
                    key=key,
                    width="stretch",
                    help=f"{file_id} · {app}: {status}",
                    on_click=_select_processing_logs,
                    args=(file_id, app),
                )
    st.markdown("<style>" + "\n".join(styles) + "</style>", unsafe_allow_html=True)
    return str(st.session_state[file_key]), str(st.session_state[app_key])


def _select_processing_logs(file_id: str, app: str = PROCESSING_LOG_ALL_APPS) -> None:
    st.session_state[PROCESSING_LOG_FILE_FILTER_KEY] = file_id
    st.session_state["processing_log_app_filter"] = app


def _aggregate_processing_status(statuses: Sequence[str]) -> str:
    if "running" in statuses:
        return "running"
    if any(status in {"failed", "skipped"} for status in statuses):
        return "failed"
    if statuses and all(status == "complete" for status in statuses):
        return "complete"
    return "pending"


def _processing_cell_statuses(
    run: ProcessingRun, job_statuses: Sequence[str]
) -> dict[tuple[str, str], list[str]]:
    cells: dict[tuple[str, str], list[str]] = {}
    for job, status in zip(run.jobs, job_statuses):
        file_ids = (
            run.selected_file_ids
            if job.acquisition_id == "__angioeye_postprocess__"
            else job.acquisition_ids
        )
        for file_id in file_ids:
            cells.setdefault((file_id, _processing_app_label(job.stage)), []).append(status)
    return cells


def _processing_log_entries(
    entries: Sequence[dict[str, object]] | None = None,
) -> list[dict[str, object]]:
    using_explicit_entries = entries is not None
    raw_entries = entries if using_explicit_entries else st.session_state.get(
        PROCESSING_LOG_ENTRIES_KEY
    )
    if isinstance(raw_entries, (list, tuple)) and raw_entries:
        normalized: list[dict[str, object]] = []
        for raw_entry in raw_entries:
            if not isinstance(raw_entry, dict):
                continue
            files = raw_entry.get("files", ())
            if isinstance(files, str):
                files = (files,)
            elif isinstance(files, (list, tuple)):
                files = tuple(str(file_id) for file_id in files if file_id)
            else:
                files = ()
            normalized.append(
                {
                    "line": str(raw_entry.get("line", "")),
                    "files": files,
                    "app": str(raw_entry.get("app", "")),
                }
            )
        if normalized:
            return normalized
        if using_explicit_entries:
            return []

    if using_explicit_entries:
        return []

    return [
        {
            "line": str(line),
            "files": (),
            "app": PROCESSING_LOG_MANAGER_APP,
        }
        for line in st.session_state.get("processing_log", [])
    ]


def _processing_app_label(stage: str) -> str:
    if stage == "ae_postprocess":
        return STAGE_OPTIONS["ae"]
    return STAGE_OPTIONS.get(stage, stage)


def _render_previous_log(
    log_placeholder=None,
    *,
    file_filter: str = PROCESSING_LOG_ALL_FILES,
    app_filter: str = PROCESSING_LOG_ALL_APPS,
    allowed_file_ids: list[str] | None = None,
    allowed_apps: tuple[str, ...] | None = None,
    entries: Sequence[dict[str, object]] | None = None,
) -> None:
    normalized_entries = _processing_log_entries(entries)
    if not normalized_entries:
        return

    visible_entries = [
        entry
        for entry in normalized_entries
        if (
            allowed_file_ids is None
            or (
                allowed_file_ids
                and bool(set(entry["files"]).intersection(allowed_file_ids))
            )
        )
        and (allowed_apps is None or (allowed_apps and entry["app"] in allowed_apps))
        and (file_filter == PROCESSING_LOG_ALL_FILES or file_filter in entry["files"])
        and (app_filter == PROCESSING_LOG_ALL_APPS or app_filter == entry["app"])
    ]
    target = log_placeholder if log_placeholder is not None else st
    if not visible_entries:
        target.caption("No log entries match the selected file and app.")
        return
    file_order = list(dict.fromkeys(
        allowed_file_ids if allowed_file_ids is not None
        else (file_id for entry in visible_entries for file_id in entry["files"])
    ))
    app_order = list(STAGE_OPTIONS.values())
    grouped_lines = []
    for file_id in file_order:
        for app in app_order:
            lines = [
                str(entry["line"]) for entry in visible_entries
                if file_id in entry["files"] and entry["app"] == app
            ]
            if lines:
                grouped_lines.append(f"=== {file_id} · {app} ===\n" + "\n".join(lines))
    # Preserve manager output when displaying an unrestricted legacy log.
    ungrouped = [
        str(entry["line"]) for entry in visible_entries
        if not entry["files"] or entry["app"] not in app_order
    ]
    if ungrouped:
        grouped_lines.append("\n".join(ungrouped))
    target.code(
        "\n\n".join(grouped_lines),
        language="text",
    )
