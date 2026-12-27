# Doppler Manager

Doppler Manager is a Streamlit application for tracking Doppler acquisitions stored on a NAS or a local drive. It scans a folder tree, checks the processing pipeline state, exposes parameters and tool versions, previews media, exports the acquisition index, and can run or rerun selected processing stages.

The application is an operational MVP. During scans, it does not load large `.holo` or `.h5` files into memory. It indexes paths, sizes, modification dates, small text/JSON files, and preview media.

## Supported Pipeline

The supported processing chain is:

```text
.holo -> HoloDoppler -> HD .h5 -> DopplerView -> DV .h5 -> EyeFlow -> EF .h5 -> AngioEye -> AE .h5
```

| Stage | Tool        | Expected inputs                            | Recognized outputs                                               |
| ----- | ----------- | ------------------------------------------ | ---------------------------------------------------------------- |
| HD    | HoloDoppler | Raw `<id>.holo` acquisition and settings JSON | `<id>_HD/h5/<id>_HD_output.h5`, JSON files, H5 app versions, previews |
| DV    | DopplerView | Acquisition with an available HD output    | `<id>_DV/h5/<id>_DV.h5`, config JSON, outputs under `output/`    |
| EF    | EyeFlow     | Acquisition with available HD and DV outputs | `<id>_EF/h5/<id>_EF.h5`, JSON files, previews                    |
| AE    | AngioEye    | EF `.h5` file                              | `<id>_AE/h5/<id>_AE.h5`                                         |

## Recognized Layout

The scanner can recognize an acquisition from a `.holo` file, an acquisition folder, or stage folders suffixed with `_HD`, `_DV`, `_EF`, or `_AE`.

Typical structure:

```text
root/
  251031_ALA_L_1.holo
  251031_ALA_L_1/
    251031_ALA_L_1_input_HD_params.json
    251031_ALA_L_1_HD/
      h5/
        251031_ALA_L_1_HD_output.h5
      json/
      png/
      avi/
      version_holodoppler.txt
      git_version.txt
      info_holodoppler.txt
    251031_ALA_L_1_DV/
      h5/
        251031_ALA_L_1_DV.h5
      config/
        DV_params.json
      output/
    251031_ALA_L_1_EF/
      h5/
        251031_ALA_L_1_EF.h5
      png/
    251031_ALA_L_1_AE/
      h5/
        251031_ALA_L_1_AE.h5
```

When present, `software_pipeline_validation/` is used as the local validation dataset and proposed as the default scan root.

## Status Model

Each acquisition has a global status and one status per stage:

| Status        | Meaning                                                                                   |
| ------------- | ----------------------------------------------------------------------------------------- |
| `not_started` | No artifact was recognized for the stage                                                  |
| `partial`     | The stage exists, but no usable `.h5` file was found                                      |
| `complete`    | The expected HDF5 passes structural checks and reports no incomplete run                    |
| `warning`     | The stage needs review: unexpected `.h5` name or missing source |
| `error`       | A blocking issue was detected, especially an empty `.h5` file                             |
| `unknown`     | The state could not be determined                                                         |

The global status is derived from stage statuses, warnings, and errors.

Manager quarantines IDs found at conflicting source or stage locations. A quarantined
row has no assigned products and cannot be scheduled, even in rerun mode. Scan one
site or supply one explicit source path to disambiguate. All discovered source paths
remain in the inventory.

The processing chain requires matching, nonempty HD moment volumes (0–2, including
legacy M0–M2 aliases), paired DV retinal artery and vein masks of the same size, and
numeric data in recognized EF analysis groups. These checks also run when version
display is disabled. AE retains its existing file checks. Optional upstream stages may be absent from an inventory.
An explicit unsuccessful run, mismatched HD batch counts, DV report failure, or
failed or skipped EF pipeline or variant prevents completion. A skipped pipeline
can reflect missing optional inputs. Check the recorded pipeline status and select
only the pipelines supported by the recording before rerunning. Older files without run metadata
can pass structural checks. This cannot prove that a legacy run finished, every chunk
is readable, or a biomarker is scientifically usable. A standalone render without
the required moment volumes is outside this processing chain. In incomplete-only
mode, rebuilding an HD or DV input also refreshes selected DV and EF consumers.
Unselected stages are never added automatically.

## User Interface

The Streamlit application provides three main tabs:

- `Acquisition Index`: filter by acquisition name, global status, missing HD, missing DV, or missing AE; view HD/DV/EF/AE statuses, warnings, errors, `.holo` presence, and acquisition folder presence.
- `Acquisition Details`: select a filtered acquisition, view status badges, and inspect `Parameters`, `Versions`, and `Media Preview` tabs.
- `Processing`: select acquisitions and stages to run or rerun, choose HoloDoppler settings, choose EyeFlow/AngioEye pipelines, follow real-time logs, and refresh the scan automatically after processing.

The scan bar accepts a typed or pasted path, a folder selected with `Browse`, and dropped paths when the browser provides a usable local path. Scan options control maximum depth, maximum inspected entries, indexed media per stage, and H5 app-version reading. The `Versions` detail tab reads the JSON dictionary stored at `/app_versions/` in each H5 and displays the complete dictionary, including upstream versions recorded by downstream applications. A stale upstream version is shown as a warning on the downstream stage, never as an error. Legacy text version files remain available in the detail view when present. The `Input filter` expander accepts an optional `.txt` filter list. When a filter list is uploaded, each non-empty line is treated as a `.holo` filename, full path, or acquisition ID, and only matching acquisitions are scanned. By default, no filter is applied.

## Media Preview

Media files are grouped by acquisition and tool. Filters let users choose a subfolder, file type, and filename search query.

The scanner indexes previews found in `png/`, `avi/`, the stage-folder root, and, with a bounded walk, `output/`.

Supported formats:

- Images: `.png`, `.jpg`, `.jpeg`
- Browser-native videos: `.mp4`, `.mov`, `.m4v`
- `.avi` videos: automatic cached MP4 conversion through `imageio-ffmpeg`, with a fallback to system `ffmpeg` when available

Generated MP4 files for AVI previews are stored in `%LOCALAPPDATA%\DopplerManager\.doppler_cache\video_previews\` on Windows, or in the system temp folder when `LOCALAPPDATA` is unavailable.

## Exports

The `Acquisition Index` tab exposes one scan-list export:

- `doppler_manager_scan_lists.zip`

The ZIP contains five text files:

- `missing_HD.txt`
- `missing_DV.txt`
- `missing_EF.txt`
- `missing_AE.txt`
- `all_scan_paths.txt`

The stage-specific files contain the `.holo` paths, limited to the active dashboard filters, for acquisitions where the corresponding stage is not already `complete`. `all_scan_paths.txt` contains every `.holo` path observed during the filesystem scan, without applying the dashboard filters or optional `.holo` filter list.

## Installation

The project targets Python 3.13 or newer.

Minimal installation for running the interface:

```bash
uv sync
```

Installation with processing tools:

```bash
uv run sync
```

The synchronization script installs Doppler Manager itself, then creates a
separate runtime environment for each processing stage. This separation keeps
upstream packages from sharing top-level namespaces and also keeps ONNX Runtime
with the DopplerView runtime that consumes it.

On Windows, `.\scripts\sync_processing.ps1` runs the same synchronization.
Both commands refresh the AE, EF, and HD files in `processing_defaults/` from
the installed upstream commits on every successful run, even when package
versions are unchanged. Deleted files and edited settings are restored from
those upstream defaults.

The runtime dependency manifest is centralized in
`[tool.doppler_manager.processing_runtimes]` in `pyproject.toml`:

- `hd`: HoloDoppler
- `dv`: DopplerView and ONNX Runtime
- `ef`: EyeFlow
- `ae`: AngioEye

HoloDoppler uses Python 3.13 through the nested runtime-Python manifest. Its
current `dev` branch requires Python 3.12 or newer; the runtime manifest also
pins the compatible `cinereader`/Numba range explicitly so an old cached Numba
source distribution cannot be selected. The other runtimes continue to use
the current Python as well.

The environments are installed under `processing_runtimes/<stage>/.venv`.
Doppler Manager runs every processing CLI through the corresponding isolated
interpreter; EyeFlow and AngioEye catalogs are queried through the same
subprocess boundary.

## Run the Application

```bash
uv run dopplermanager
```

The development command stops any recorded Doppler Manager server before starting
the full application with Streamlit file watching enabled.
Running `streamlit run` directly bypasses this lifecycle check.

On first launch, select a NAS or local root folder and click `Scan`.

## Build the Windows Installer

The release includes the acquisition scan views, the `Processing` tab, and all
four isolated processing runtimes.

Prerequisites on the Windows build machine:

- `uv`
- Inno Setup 6

Build the installer:

```powershell
.\scripts\build_installer.ps1
```

To override the release version:

```powershell
.\scripts\build_installer.ps1 -Version 1.7.3
```

The script stages the PyInstaller application under `build\installer-payload`, packages it with Inno Setup, then creates:

```text
dist\installer\DopplerManager-<version>-setup.exe
```

The installer uses Inno Setup and installs the application under:

```text
%LOCALAPPDATA%\Programs\DopplerManager\<version>\
```

The packaged entry point is `src\doppler_manager\app.py`, which renders:

- `Acquisition Index`
- `Acquisition Details`
- `Processing`

The build uses an isolated `.venv-release` environment and stages the four
processing runtimes alongside the packaged application.

Pushing a tag `v<version>` also builds and uploads this installer through the Windows release workflow:

```powershell
git tag v1.7.3
git push origin v1.7.3
```

If the installed executable does not open a browser on another PC, check the diagnostic log:

```text
%LOCALAPPDATA%\DopplerManager\logs\DopplerManager.log
```

The installer also creates Start Menu shortcuts named:

- `Doppler Manager diagnostic log`
- `Stop Doppler Manager`

Launching the app again while it is already running reopens the existing local Streamlit server instead of starting another copy.

## Run Processing

In the `Processing` tab:

1. Select one or more acquisitions.
2. Select the stages to run in `Run or rerun`.
3. Enable `Only missing or needs review` to skip stages that are already `complete`.
4. If HD is selected, choose a HoloDoppler settings JSON file.
5. If EF or AE is selected, choose at least one pipeline.
6. Click `Run Processing`.

The application always enforces this execution order:

```text
HD -> DV -> EF -> AE
```

Manager validates HD, DV and EF replacements before accepting them. HD and DV write to fixed
locations, so Manager moves the old folder to an adjacent reservation before launch,
preserving local DV settings. Manager stages the temporary EF result
beside its destination before swapping. A failed launch, cancellation,
nonzero exit or invalid HDF5 restores the previous result. The interface refreshes
the scan after execution.

If Manager cannot verify that all writers have stopped, it halts the queue.
After an abrupt shutdown, an unconfirmed stop or a storage failure, a `.dm-<id>_<stage>.pending` directory
blocks reuse. Confirm the producer has stopped, preserve any incomplete output
separately, and restore the `previous` folder to the normal stage path if present.
Inspect and move the reservation out of the scan tree before refreshing. Never
remove an active reservation. Use the standard output locations in HD settings.

Default commands:

```text
HD: processing_runtimes/holodoppler/.venv/Scripts/python.exe -c "from holodoppler.cli import main; raise SystemExit(main())"
DV: processing_runtimes/dopplerview/.venv/Scripts/python.exe -m dopplerview.cli
EF: processing_runtimes/eyeflow/.venv/Scripts/python.exe -c "from launcher import cli_main; raise SystemExit(cli_main())"
AE: processing_runtimes/angioeye/.venv/Scripts/python.exe -c "from launcher import cli_main; raise SystemExit(cli_main())"
```

Commands can be overridden with local executable paths:

- `DM_HOLODOPPLER_COMMAND`
- `DM_DOPPLERVIEW_COMMAND`
- `DM_EYEFLOW_COMMAND`
- `DM_ANGIOEYE_COMMAND`

The isolated interpreters can also be overridden when a runtime is installed
elsewhere:

- `DM_HOLODOPPLER_PYTHON`
- `DM_DOPPLERVIEW_PYTHON`
- `DM_EYEFLOW_PYTHON`
- `DM_ANGIOEYE_PYTHON`
- `DM_PROCESSING_RUNTIME_ROOT`: root containing `holodoppler/`, `dopplerview/`, `eyeflow/`, and `angioeye/`

HoloDoppler settings can be preconfigured with:

- `DM_HOLODOPPLER_SETTINGS`: path to a JSON or YAML file
- `DM_HOLODOPPLER_SETTINGS_DIR`: path to a folder containing JSON or YAML files

Settings discovery checks the installed HoloDoppler package, bundled defaults,
the scanned root's `parameters/` folder, and the explicit environment overrides
above. When available, `default_parameters_debug.json` is selected by default.
Only settings containing `temporal_transformation`, which is required by the
current HoloDoppler CLI, are preferred.

## EF and AE Pipelines

The default settings included in `processing_defaults/` define which pipelines are visible and which ones are selected by default.

EyeFlow:

- `waveform_shape_metrics` is selected by default.
- `dual_input_tutorial` is available but not selected by default.

AngioEye:

- `waveform_shape_metrics` is selected by default.
- `Windkessel_RC`, `lowrank_pulsatility_metrics`, `modal_analysis`, `waveform_harmonic_organization`, and `waveform_harmonic_organization_SVD` are available but not selected by default.

Temporary pipeline-selection files are generated under `.doppler_cache/processing/`.

## Tests

```bash
uv run pytest
```

## Code Structure

```text
processing_runtimes/             Isolated runtime support and environments
src/doppler_manager/
  app.py                       Streamlit entry point
  launcher.py                  Streamlit server lifecycle and release launcher
  models.py                    Scan data models
  processing/                  Job construction, external app calls, and execution
    apps/                      External app command builders
      holodoppler.py           HoloDoppler command builder
      dopplerview.py           DopplerView command builder
      eyeflow.py               EyeFlow command builder
      angioeye.py              AngioEye command builder
    config/                    Defaults, settings, and pipeline selection
    core/                      Job models, paths, commands, and orchestration
    execution/                 Subprocess runner and output installation
  _external_cli_runner.py       Isolated processing runtime dispatcher
  _eyeflow_runtime_limits.py    Legacy EyeFlow runtime compatibility
  scan/
    cache.py                   Streamlit scan cache bridge
    core.py                    Acquisition and status detection
    filters.py                 .holo filter list parsing
    options.py                 Scan options and defaults
  ui/
    scan.py                     Scan bar, filter upload, and scan messages
    dashboard.py                Index, filters, and exports
    detail.py                   Parameters, versions, and acquisition details
    media.py                    Image/video previews
    processing.py               Processing tab
    theme.py                    Streamlit styles
```

Other useful folders:

- `.streamlit/config.toml`: Streamlit dark theme
- `processing_defaults/`: short copies of upstream settings used by the app
- `software_pipeline_validation/`: local validation dataset
- `.doppler_cache/`: video-preview cache and temporary processing files
- `tests/`: unit tests for scanner, processing, and CLI wrappers
