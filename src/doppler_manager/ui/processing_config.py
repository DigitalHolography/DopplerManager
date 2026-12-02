from __future__ import annotations

from hashlib import sha256
from pathlib import Path

import streamlit as st

from doppler_manager.processing import (
    bundled_holodoppler_settings_dir,
    holodoppler_settings_from_path,
    preferred_holodoppler_settings,
)
from doppler_manager.processing.config.run_settings import (
    ROAMING_CONFIG_FILES,
    processing_config_sources,
    validate_run_config,
)
from doppler_manager.processing.runtimes import RuntimeStage
from doppler_manager.ui.config_highlight import render_config_highlight


CUSTOM_HOLODOPPLER_SETTINGS = "Upload custom settings..."
CONFIG_DRAFTS_KEY = "processing_config_drafts"


def render_holodoppler_config() -> tuple[dict[str, str], bool]:
    options = holodoppler_settings_from_path(bundled_holodoppler_settings_dir())
    if options:
        preferred = preferred_holodoppler_settings(options)
        selected = st.selectbox(
            "HoloDoppler settings",
            [*options, CUSTOM_HOLODOPPLER_SETTINGS],
            index=options.index(preferred) if preferred in options else 0,
            format_func=lambda option: option.name if isinstance(option, Path) else option,
        )
        if isinstance(selected, Path):
            return _render_config_path(selected.name, selected)
    else:
        st.caption("No bundled HoloDoppler settings were found.")

    uploaded = st.file_uploader(
        "Upload HoloDoppler settings",
        type=["json", "yaml", "yml"],
        key="hd_settings_upload",
    )
    if uploaded is None:
        return {}, True
    name = Path(uploaded.name).name
    data = uploaded.getvalue()
    try:
        original = data.decode("utf-8-sig")
    except UnicodeError:
        st.error(f"{name} could not be read as UTF-8.")
        return {}, False
    return _render_config_editor(name, original, f"upload:{name}:{sha256(data).hexdigest()}")


def render_roaming_config(stage: RuntimeStage) -> tuple[dict[str, str], bool]:
    sources = processing_config_sources(stage)
    names = ROAMING_CONFIG_FILES[stage]
    selected = names[0]
    if stage == "dv":
        selected = st.pills(
            "DopplerView configuration file",
            names,
            default=next(iter(sources), names[0]),
            required=True,
            format_func=lambda name: f"{':green[✓]' if name in sources else ':gray[○]'} `{name}`",
            key="processing_dv_config_file",
            label_visibility="collapsed",
        )

    configs = {}
    valid = True
    for name in names:
        path = sources.get(name)
        if path is None:
            if name == selected:
                st.caption("No configuration file was found.")
            continue
        files, valid_file = _render_config_path(name, path, visible=name == selected)
        configs.update(files)
        valid = valid and valid_file
    return configs, valid


def _render_config_path(name: str, path: Path, *, visible: bool = True) -> tuple[dict[str, str], bool]:
    if visible:
        st.caption(str(path))
    try:
        original = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        st.error(f"Could not read {name}. {exc}")
        return {}, False
    return _render_config_editor(name, original, str(path), visible=visible)


def _render_config_editor(
    name: str, original: str, source: str, *, visible: bool = True
) -> tuple[dict[str, str], bool]:
    source_key = sha256(source.encode("utf-8")).hexdigest()[:20]
    editor_key = f"processing_config_editor_{source_key}"
    text = st.session_state.get(CONFIG_DRAFTS_KEY, {}).get(source_key, original)
    if visible:
        language = "json" if Path(name).suffix.lower() == ".json" else "yaml"
        if st.toggle("Edit run copy", key=f"processing_config_edit_{source_key}"):
            text = st.text_area(
                name,
                value=text,
                height="content",
                key=editor_key,
                on_change=_save_config_draft,
                args=(source_key, editor_key),
            )
            render_config_highlight(editor_key, language)
        else:
            st.code(text, language=language, height="content", wrap_lines=True)

    try:
        validate_run_config(name, text)
    except ValueError as exc:
        st.error(str(exc))
        return {}, False
    return {name: text}, True


def _save_config_draft(source_key: str, editor_key: str) -> None:
    drafts = st.session_state.setdefault(CONFIG_DRAFTS_KEY, {})
    drafts[source_key] = st.session_state[editor_key]
