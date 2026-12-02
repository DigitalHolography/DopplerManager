from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path, PureWindowsPath

import yaml
from packaging.version import InvalidVersion, Version

from doppler_manager.models import STAGE_LABELS
from doppler_manager.processing.config.pipelines import default_pipeline_settings_path
from doppler_manager.processing.runtimes import RuntimeStage, runtime_distribution


DOPPLERVIEW_PARAMS = "default_DV_params.json"
ROAMING_CONFIG_FILES = {
    "dv": (DOPPLERVIEW_PARAMS, "h5_schema.json", "models.yaml", "output_config.json"),
    "ef": ("settings.json",),
    "ae": ("settings.json",),
}


def processing_config_sources(stage: RuntimeStage) -> dict[str, Path]:
    names = ROAMING_CONFIG_FILES[stage]
    distribution = runtime_distribution(stage)
    version = _settings_version(stage, distribution.version if distribution else None)
    roaming = _roaming_config_dir(stage, version)
    sources = {}
    for name in names:
        if roaming is not None and (roaming / name).is_file():
            sources[name] = roaming / name
        elif stage == "dv" and distribution is not None:
            resource = distribution.locate_file(f"dopplerview/resources/{name.lower()}")
            if resource.is_file():
                sources[name] = Path(resource)
        elif stage in {"ef", "ae"}:
            default = default_pipeline_settings_path(stage)
            if default is not None:
                sources[name] = default
    return sources


def _settings_version(stage: str, installed_version: str | None) -> str | None:
    if stage in {"ef", "ae"}:
        version = os.getenv(f"{STAGE_LABELS[stage].upper()}_VERSION", "").strip() or installed_version
        if version:
            return "".join("-" if char in '<>:"/\\|?*' else char for char in version).rstrip(" .")
    return installed_version


def _roaming_config_dir(stage: str, version: str | None) -> Path | None:
    base = os.getenv("APPDATA") or os.getenv("LOCALAPPDATA")
    config_root = Path(base) if base else Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    root = config_root / STAGE_LABELS[stage]
    names = ROAMING_CONFIG_FILES[stage]
    if version and any((root / version / name).is_file() for name in names):
        return root / version
    if any((root / name).is_file() for name in names):
        return root

    candidates = []
    for directory in root.glob("*"):
        if directory.name == STAGE_LABELS[stage] and any((directory / name).is_file() for name in names):
            return directory
        try:
            candidate_version = Version(directory.name)
        except InvalidVersion:
            continue
        if any((directory / name).is_file() for name in names):
            candidates.append((candidate_version, directory))
    return max(candidates, key=lambda candidate: candidate[0])[1] if candidates else None


def validate_run_config(name: str, text: str) -> None:
    if Path(name).name != name or PureWindowsPath(name).name != name:
        raise ValueError(f"Invalid configuration filename: {name}")
    suffix = Path(name).suffix.lower()
    if suffix not in {".json", ".yaml", ".yml"}:
        raise ValueError(f"Unsupported configuration format: {name}")
    try:
        value = json.loads(text) if suffix == ".json" else yaml.safe_load(text)
    except (ValueError, yaml.YAMLError) as exc:
        raise ValueError(f"{name}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{name} must contain a configuration object.")


def stage_run_settings(
    run_dir: Path,
    configs: Mapping[str, Mapping[str, str]],
) -> tuple[Path | None, set[str]]:
    for files in configs.values():
        for name, text in files.items():
            validate_run_config(name, text)

    hd_settings = None
    configured_apps: set[str] = set()
    for stage, files in configs.items():
        if stage == "hd":
            if len(files) != 1:
                raise ValueError("Select one HoloDoppler settings file.")
            target = run_dir / "holodoppler"
        else:
            if set(files) - set(ROAMING_CONFIG_FILES[stage]):
                raise ValueError(f"Unexpected {STAGE_LABELS[stage]} configuration file.")
            distribution = runtime_distribution(stage)
            version = _settings_version(stage, distribution.version if distribution else None)
            if stage == "dv" and not version:
                roaming = _roaming_config_dir(stage, version=None)
                if roaming is None or roaming.name == STAGE_LABELS[stage]:
                    raise ValueError("Unable to determine the DopplerView configuration version.")
                version = roaming.name
            target = run_dir / "roaming" / STAGE_LABELS[stage] / (version or STAGE_LABELS[stage])
            configured_apps.add(stage)
        target.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            settings_file = target / name
            settings_file.write_text(text, encoding="utf-8")
            if stage == "hd":
                hd_settings = settings_file
    return hd_settings, configured_apps
