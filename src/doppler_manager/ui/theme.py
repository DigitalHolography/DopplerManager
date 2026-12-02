from __future__ import annotations

import streamlit as st


def apply_dark_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
            --dm-bg: #0b0f17;
            --dm-surface: #111827;
            --dm-surface-2: #172033;
            --dm-border: #2a3548;
            --dm-text: #e5e7eb;
            --dm-muted: #9ca3af;
            --dm-accent: #22d3ee;
            --dm-action-bg: #111827;
            --dm-action-border: #2a3548;
            --dm-action-hover: var(--primary-color, var(--st-primary-color, #0e7490));
        }

        .stApp {
            background: var(--dm-bg);
            color: var(--dm-text);
        }

        .block-container {
            padding-top: 1.6rem;
            padding-bottom: 3rem;
        }

        h1, h2, h3, h4, h5, h6, p, label, span {
            color: var(--dm-text);
        }

        [data-testid="stCaptionContainer"] {
            color: var(--dm-muted);
        }

        .st-key-media-preview [data-testid="stImage"],
        .st-key-media-preview [data-testid="stVideo"] {
            width: fit-content;
            max-width: 100%;
            margin-left: auto;
            margin-right: auto;
        }

        div[data-testid="stMetric"] {
            border: 1px solid var(--dm-border);
            border-radius: 6px;
            padding: 0.8rem 0.9rem;
            background: var(--dm-surface);
        }

        div[data-testid="stMetric"] label,
        div[data-testid="stMetric"] [data-testid="stMetricValue"] {
            color: var(--dm-text);
        }

        .dm-badge {
            border: 1px solid;
            border-radius: 6px;
            padding: 0.45rem 0.6rem;
            display: flex;
            justify-content: space-between;
            gap: 0.75rem;
            align-items: center;
            background: var(--dm-surface);
            min-height: 2.4rem;
        }

        .dm-badge span {
            color: var(--dm-muted);
            font-size: 0.82rem;
        }

        .dm-badge strong {
            font-size: 0.9rem;
            font-weight: 650;
        }

        .dm-panel {
            border: 1px solid var(--dm-border);
            border-radius: 6px;
            padding: 0.9rem;
            background: var(--dm-surface);
        }

        .dm-detail-stage-chips {
            display: flex;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.5rem;
            min-height: 2.45rem;
            margin: 1.75rem 0 0.65rem;
        }

        .dm-stage-chip {
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            border-radius: 999px;
            border: 1px solid var(--dm-border);
            background: var(--dm-surface);
            padding: 0.24rem 0.7rem 0.24rem 0.35rem;
            min-height: 2rem;
            max-width: 100%;
            white-space: nowrap;
            font-size: 0.78rem;
            font-weight: 750;
        }

        .dm-stage-chip-icon {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 1.25rem;
            height: 1.25rem;
            border-radius: 999px;
            font-size: 0.82rem;
            font-weight: 850;
            line-height: 1;
        }

        .dm-stage-chip-complete {
            border-color: rgba(34, 197, 94, 0.4);
            color: #86efac;
        }

        .dm-stage-chip-complete .dm-stage-chip-icon {
            background: rgba(34, 197, 94, 0.2);
            color: #86efac;
        }

        .dm-stage-chip-review {
            border-color: rgba(245, 158, 11, 0.44);
            color: #fcd34d;
        }

        .dm-stage-chip-review .dm-stage-chip-icon {
            background: rgba(245, 158, 11, 0.22);
            color: #fcd34d;
        }

        .dm-stage-chip-error {
            border-color: rgba(244, 63, 94, 0.44);
            color: #fda4af;
        }

        .dm-stage-chip-error .dm-stage-chip-icon {
            background: rgba(244, 63, 94, 0.22);
            color: #fda4af;
        }

        .st-key-detail_main_tabs,
        .st-key-main_mode_tabs {
            background: rgba(17, 24, 39, 0.72);
        }

        .st-key-processing_acquisition_selection,
        .st-key-processing_stage_selection {
            background: rgba(17, 24, 39, 0.72);
        }

        .dm-processing-options-heading {
            display: flex;
            align-items: center;
            height: 2.1rem;
            margin: 0 !important;
            padding: 0 !important;
            color: var(--dm-text);
            font-size: 1.5rem;
            font-weight: 700;
            line-height: 1;
            white-space: nowrap;
        }

        .st-key-processing_options_header [data-testid="stMarkdownContainer"] {
            margin: 0 !important;
            padding: 0 !important;
        }

        .st-key-processing_stage_selection {
            --dm-execution-skip: #94a3b8;
            --dm-execution-run: #86efac;
            --dm-execution-needed: #c4b5fd;
            --dm-execution-cohort: #facc15;
        }

        .st-key-processing_execution_graph [class*="st-key-processing_node_"],
        .dm-execution-legend-skip {
            --dm-execution-color: var(--dm-execution-skip);
        }

        .st-key-processing_execution_graph [class*="st-key-processing_node_"][class*="_run"],
        .dm-execution-legend-run {
            --dm-execution-color: var(--dm-execution-run);
        }

        .st-key-processing_execution_graph [class*="st-key-processing_node_"][class*="_needed"],
        .dm-execution-legend-needed {
            --dm-execution-color: var(--dm-execution-needed);
        }

        .st-key-processing_execution_graph [class*="st-key-processing_node_"][class*="_cohort"],
        .dm-execution-legend-cohort {
            --dm-execution-color: var(--dm-execution-cohort);
        }

        .dm-execution-legend {
            display: flex;
            flex-wrap: wrap;
            gap: 0.3rem 1rem;
            font-size: 0.83rem;
        }

        .dm-execution-legend i {
            margin-right: 0.3rem;
            color: var(--dm-execution-color);
            font-style: normal;
            font-weight: 850;
        }

        .st-key-processing_execution_graph [class*="st-key-processing_node_"] button {
            min-height: 3.2rem;
            padding: 0.45rem 0.4rem;
            border: 1px solid color-mix(in srgb, var(--dm-execution-color) 48%, var(--dm-border));
            border-radius: 8px;
            color: var(--dm-execution-color);
            background: color-mix(in srgb, var(--dm-execution-color) 13%, var(--dm-surface));
        }

        .st-key-processing_execution_graph [class*="st-key-processing_node_"] button p {
            color: inherit;
            font-weight: 700;
        }

        .st-key-processing_execution_graph [class*="st-key-processing_node_"] button:hover,
        .st-key-processing_execution_graph [class*="st-key-processing_node_"] button:focus-visible {
            border-color: var(--dm-execution-color);
            color: var(--dm-execution-color);
            background: color-mix(in srgb, var(--dm-execution-color) 22%, var(--dm-surface));
        }

        .dm-execution-arrow {
            color: var(--dm-muted);
            font-size: 1.15rem;
            text-align: center;
        }

        .st-key-processing_app_config_tabs textarea,
        .dm-config-highlight-host .dm-config-highlight {
            font-family: ui-monospace, Consolas, monospace;
            font-size: 0.86rem;
            font-weight: 400;
            line-height: 1.55;
            letter-spacing: normal;
            tab-size: 4;
            white-space: pre-wrap;
            overflow-wrap: anywhere;
            word-break: normal;
            padding: 0.75rem 1rem;
        }

        .st-key-processing_app_config_tabs textarea {
            max-height: none !important;
            resize: none !important;
        }

        .dm-config-highlight-host {
            position: relative;
            min-width: 0;
        }

        .dm-config-highlight-host .dm-config-highlight {
            box-sizing: border-box;
            display: block;
            width: 100%;
            min-width: 0;
            min-height: 6rem;
            margin: 0;
            border: 0;
            pointer-events: none;
            color: var(--dm-text);
            background: transparent;
        }

        .dm-config-highlight-host textarea.dm-config-highlight-input {
            position: absolute;
            inset: 0;
            box-sizing: border-box;
            width: 100%;
            height: 100% !important;
            min-height: 0 !important;
            margin: 0;
            border: 0;
            overflow: hidden;
            color: transparent !important;
            caret-color: var(--dm-text);
            background: transparent;
        }

        .dm-config-highlight-input::selection {
            color: transparent;
            background: rgba(34, 211, 238, 0.25);
        }

        .dm-config-token-key { color: #93c5fd; }
        .dm-config-token-string { color: #86efac; }
        .dm-config-token-number { color: #fcd34d; }
        .dm-config-token-literal { color: #c4b5fd; }
        .dm-config-token-comment { color: #9ca3af; }

        @media (forced-colors: active) {
            .dm-config-highlight { visibility: hidden; }
            .dm-config-highlight-host textarea.dm-config-highlight-input {
                color: CanvasText !important;
                caret-color: CanvasText;
            }
            .dm-config-highlight-input::selection { color: HighlightText; }
        }

        .st-key-detail_main_tabs [data-testid="stTabs"],
        .stTabs.st-key-main_mode_navigation {
            padding-top: 0.1rem;
        }

        .st-key-detail_main_tabs [role="tablist"],
        .stTabs.st-key-main_mode_navigation > div > div > [role="tablist"] {
            background: #0f172a;
            border: 1px solid var(--dm-border);
            border-radius: 6px;
            padding: 0.2rem 0.3rem 0;
        }

        .st-key-detail_main_tabs button[role="tab"],
        .stTabs.st-key-main_mode_navigation > div > div > [role="tablist"] > button {
            min-width: 10rem;
        }

        .st-key-detail_main_tabs button[role="tab"] p {
            font-size: 1.05rem;
            font-weight: 800;
        }

        .stTabs.st-key-main_mode_navigation > div > div > [role="tablist"] > button p {
            font-size: 1.15rem;
            font-weight: 800;
        }

        .st-key-detail_main_tabs [data-testid="stTabs"] > div:not(:first-child),
        .stTabs.st-key-main_mode_navigation > div:not(:first-child) {
            padding-top: 0.85rem;
        }

        .st-key-detail_main_tabs [class*="-toolbar"] {
            background: #0f172a;
        }

        .st-key-detail_main_tabs [class*="-toolbar"] .stButton + .stButton {
            margin-top: 0.22rem;
        }

        .st-key-detail_main_tabs [class*="-toolbar"] button {
            min-height: 2rem;
            padding-left: 0.35rem;
            padding-right: 0.35rem;
            font-size: 0.78rem;
            font-weight: 800;
        }

        .st-key-detail_main_tabs [class*="-toolbar"] .stButton {
            margin-bottom: 0.2rem;
        }

        .stTabs [data-baseweb="tab-list"] {
            gap: 1.35rem !important;
            border-bottom: 1px solid var(--dm-border);
        }

        div[data-testid="stTabs"] div[role="tablist"] {
            gap: 1.35rem !important;
        }

        .stTabs [data-baseweb="tab"] {
            background: transparent;
            border-radius: 6px 6px 0 0;
            color: var(--dm-muted);
        }

        div[data-testid="stTabs"] button[role="tab"] {
            padding: 0.65rem 1.05rem !important;
            margin-right: 0.2rem !important;
            min-width: fit-content;
        }

        div[data-testid="stTabs"] button[role="tab"] p {
            white-space: nowrap;
        }

        .stTabs [aria-selected="true"] {
            color: var(--dm-text);
            border-bottom: 2px solid var(--dm-accent);
        }

        .st-key-processing_workspace {
            display: grid;
            grid-template-columns: min(var(--dm-processing-rail-width, 380px), 46%) minmax(0, 1fr);
            grid-template-rows: max-content minmax(0, 1fr);
            align-items: start;
            gap: 0.9rem 2rem;
        }

        /* Streamlit versions differ in whether the tab list has its own wrapper. */
        .st-key-processing_workspace > .st-key-processing_view,
        .st-key-processing_view > div:has(> [role="tabpanel"]) {
            display: contents;
        }

        .st-key-processing_view > div > :is([role="tablist"], :has(> [role="tablist"])) {
            grid-area: 1 / 1;
            min-width: 0;
        }

        .st-key-processing_workspace > :has(> .st-key-processing_queue_panel) {
            grid-area: 2 / 1;
            min-width: 0;
        }

        .stTabs.st-key-processing_view > div > [role="tablist"],
        .stTabs.st-key-processing_view > div > div > [role="tablist"] {
            flex-direction: column;
            align-items: stretch;
            gap: 0.35rem !important;
            margin: 0;
            padding: 0.55rem;
            overflow: visible;
            border: 1px solid var(--dm-border);
            border-radius: 6px;
            background: #0f172a;

            & > [role="tab"] {
                justify-content: flex-start;
                height: auto;
                min-height: 0;
                padding: 0.65rem 1.05rem;
                margin: 0 !important;
                border: 0;
                border-radius: 4px;
                color: var(--dm-muted);
                background: transparent;
            }

            & > [aria-selected="true"] {
                color: var(--dm-text);
                background: var(--dm-surface-2);
                box-shadow: inset 3px 0 var(--dm-accent);
            }

            & > [role="tab"]:focus-visible {
                outline: 2px solid var(--dm-accent);
                outline-offset: -2px;
            }

            & > [data-baseweb="tab-highlight"] {
                display: none;
            }
        }

        .st-key-processing_view > div > [data-baseweb="tab-border"] {
            display: none;
        }

        .st-key-processing_view > div > [role="tabpanel"] {
            grid-area: 1 / 2 / 3;
            min-width: 0;
            padding-top: 0;
        }

        .dm-processing-queue {
            width: 100%;
            max-height: 23rem;
            overflow-y: auto;
            padding: 0.35rem;
            border: 1px solid var(--dm-border);
            border-radius: 8px;
            background: var(--dm-surface);
            scrollbar-gutter: stable;
        }

        .dm-processing-queue-row {
            display: flex;
            align-items: center;
            justify-content: flex-start;
            gap: 0.45rem;
            width: 100%;
            min-width: 0;
            min-height: 2rem;
            padding: 0.35rem 0.55rem;
            border: 1px solid transparent;
            border-radius: 5px;
            background: transparent;
            color: #a7b3c5;
            font-size: 0.8rem;
            text-align: left;
            cursor: pointer;
        }

        .dm-processing-queue-row[data-status="running"] { color: #67e8f9; }
        .dm-processing-queue-row[data-status="complete"] { color: #86efac; }
        .dm-processing-queue-row[data-status="failed"] { color: #fda4af; }
        .dm-processing-queue-row:hover { background: var(--dm-surface-2); }

        .dm-processing-queue-row[aria-pressed="true"] {
            background: #193b64;
            border-color: #3b82f6;
        }

        .dm-processing-queue-row:focus-visible {
            outline: 2px solid #93c5fd;
            outline-offset: -2px;
        }

        .dm-processing-queue-path {
            display: flex;
            flex: 0 1 auto;
            min-width: 0;
            color: inherit;
        }

        .dm-processing-queue-start,
        .dm-processing-queue-end {
            display: block;
            min-width: 0;
            overflow: hidden;
            white-space: nowrap;
            text-overflow: ellipsis;
            color: inherit;
        }

        .dm-processing-queue-end {
            flex: 0 0 auto;
            max-width: 76%;
            direction: rtl;
        }

        .dm-processing-queue-start:empty + .dm-processing-queue-end { max-width: 100%; }

        .dm-processing-queue-indicator {
            flex: 0 0 auto;
            width: 0.42rem;
            height: 0.42rem;
            border-radius: 50%;
            background: currentColor;
            color: inherit;
        }

        .dm-processing-queue-row[data-status="running"] .dm-processing-queue-indicator {
            width: 0.78rem;
            height: 0.78rem;
            border: 2px solid rgba(103, 232, 249, 0.25);
            border-top-color: currentColor;
            background: transparent;
            animation: dm-processing-queue-spin 0.8s linear infinite;
        }

        @keyframes dm-processing-queue-spin { to { transform: rotate(360deg); } }

        @media (prefers-reduced-motion: reduce) {
            .dm-processing-queue-row[data-status="running"] .dm-processing-queue-indicator {
                animation: none;
            }
        }

        @media (max-width: 900px) {
            .st-key-processing_workspace {
                grid-template-columns: minmax(0, 1fr);
                grid-template-rows: max-content max-content minmax(0, 1fr);
            }

            .stTabs.st-key-processing_view > div > [role="tablist"],
            .stTabs.st-key-processing_view > div > div > [role="tablist"] {
                flex-direction: row;
                flex-wrap: wrap;
            }

            .st-key-processing_view > div > [role="tabpanel"] {
                grid-area: 3 / 1;
            }
        }

        @media (max-width: 640px) {
            .dm-execution-arrow {
                transform: rotate(90deg);
            }
        }

        div[data-testid="stDataFrame"] {
            border: 1px solid var(--dm-border);
            border-radius: 6px;
        }

        .stButton > button,
        .stDownloadButton > button {
            border-radius: 6px;
        }

        .st-key-processing_options_info_button button {
            width: 2.1rem;
            min-height: 2.1rem;
            padding: 0 !important;
            border: 0 !important;
            border-radius: 999px !important;
            background: transparent !important;
            box-shadow: none !important;
            color: var(--dm-muted) !important;
        }

        .st-key-processing_options_info_button button:hover,
        .st-key-processing_options_info_button button:focus-visible {
            border: 0 !important;
            background: var(--dm-action-hover) !important;
            color: #ffffff !important;
        }

        .st-key-processing_options_info_button button [data-testid="stIconMaterial"] {
            font-size: 1.55rem !important;
        }

        .st-key-run_processing_button button,
        .st-key-processing_export_logs button {
            width: 7.5rem;
            min-height: 2.5rem;
            padding: 0.35rem 0.6rem;
        }

        .st-key-run_processing_button button p,
        .st-key-processing_export_logs button p {
            font-size: 0.95rem;
            font-weight: 600;
        }

        .st-key-run_processing_button button:not(:disabled),
        .st-key-scan_button button:not(:disabled) {
            background: var(--dm-action-hover) !important;
            background-color: var(--dm-action-hover) !important;
            border-color: var(--dm-action-hover) !important;
            color: #ffffff !important;
            transition: none !important;
        }

        .st-key-run_processing_button button:not(:disabled):hover,
        .st-key-run_processing_button button:not(:disabled):focus,
        .st-key-run_processing_button button:not(:disabled):active,
        .st-key-scan_button button:not(:disabled):hover,
        .st-key-scan_button button:not(:disabled):focus,
        .st-key-scan_button button:not(:disabled):active {
            background: var(--dm-action-hover) !important;
            background-color: var(--dm-action-hover) !important;
            border-color: var(--dm-action-hover) !important;
            color: #ffffff !important;
            transition: none !important;
        }

        .st-key-run_processing_button button:disabled,
        .st-key-scan_button button:disabled {
            background: color-mix(in srgb, var(--dm-action-hover) 38%, var(--dm-action-bg));
            border-color: color-mix(in srgb, var(--dm-action-hover) 42%, var(--dm-action-border));
            color: rgba(255, 255, 255, 0.62);
            opacity: 1;
        }

        .dm-scan-or {
            min-height: 2.4rem;
            display: flex;
            align-items: center;
            justify-content: center;
            color: var(--dm-muted);
            font-size: 0.78rem;
            font-weight: 750;
            letter-spacing: 0;
            text-transform: uppercase;
        }

        .dm-index-scroll {
            width: 100%;
            border: 1px solid var(--dm-border);
            border-radius: 6px;
            background: var(--dm-surface);
        }

        .dm-index-table {
            width: 100%;
            table-layout: fixed;
            border-collapse: collapse;
            font-size: 0.9rem;
        }

        .dm-index-table th:nth-child(1),
        .dm-index-table td:nth-child(1) {
            width: 26%;
        }

        .dm-index-table th:nth-child(n+2):nth-child(-n+5),
        .dm-index-table td:nth-child(n+2):nth-child(-n+5) {
            width: 10%;
        }

        .dm-index-table th:nth-child(n+6),
        .dm-index-table td:nth-child(n+6) {
            width: 6%;
        }

        .dm-index-table th {
            text-align: left;
            color: var(--dm-muted);
            font-weight: 650;
            padding: 0.7rem 0.75rem;
            border-bottom: 1px solid var(--dm-border);
            background: #0f172a;
            white-space: nowrap;
        }

        .dm-index-table td {
            padding: 0.62rem 0.75rem;
            border-bottom: 1px solid rgba(42, 53, 72, 0.7);
            color: var(--dm-text);
            vertical-align: middle;
        }

        .dm-index-table tr:last-child td {
            border-bottom: 0;
        }

        .dm-acquisition-cell {
            font-weight: 650;
            color: #f8fafc !important;
            white-space: nowrap;
        }

        .dm-status-pill {
            display: inline-block;
            width: 100%;
            max-width: 6.6rem;
            text-align: center;
            border-radius: 999px;
            padding: 0.22rem 0.55rem;
            font-size: 0.78rem;
            font-weight: 750;
            border: 1px solid transparent;
            white-space: nowrap;
        }

        .dm-status-complete {
            box-sizing: border-box;
            width: fit-content;
            min-width: min(100%, 6.6rem);
            max-width: 100%;
            white-space: normal;
            overflow-wrap: anywhere;
            background: rgba(34, 197, 94, 0.18);
            border-color: rgba(34, 197, 94, 0.38);
            color: #86efac;
        }

        .dm-status-warning {
            background: rgba(245, 158, 11, 0.2);
            border-color: rgba(245, 158, 11, 0.42);
            color: #fcd34d;
        }

        .dm-status-partial {
            background: rgba(59, 130, 246, 0.18);
            border-color: rgba(59, 130, 246, 0.36);
            color: #93c5fd;
        }

        .dm-status-error {
            background: rgba(244, 63, 94, 0.2);
            border-color: rgba(244, 63, 94, 0.42);
            color: #fda4af;
        }

        .dm-status-not-started,
        .dm-status-unknown {
            background: rgba(148, 163, 184, 0.14);
            border-color: rgba(148, 163, 184, 0.28);
            color: #cbd5e1;
        }

        .dm-count-warning {
            color: #fcd34d;
            font-weight: 750;
        }

        .dm-count-with-details {
            cursor: help;
            display: inline-flex;
            align-items: center;
            position: relative;
            text-decoration: underline dotted rgba(252, 211, 77, 0.7);
            text-underline-offset: 0.18rem;
        }

        .dm-count-with-details:focus {
            outline: 1px solid rgba(252, 211, 77, 0.55);
            outline-offset: 0.18rem;
            border-radius: 3px;
        }

        .dm-count-tooltip {
            position: absolute;
            left: 0;
            top: calc(100% + 0.45rem);
            z-index: 20;
            width: max-content;
            min-width: 16rem;
            max-width: min(30rem, 72vw);
            padding: 0.55rem 0.7rem;
            border: 1px solid rgba(245, 158, 11, 0.42);
            border-radius: 6px;
            background: #111827;
            box-shadow: 0 0.7rem 1.6rem rgba(0, 0, 0, 0.32);
            opacity: 0;
            pointer-events: none;
            transform: translateY(-0.15rem);
            transition: opacity 120ms ease, transform 120ms ease;
            visibility: hidden;
        }

        .dm-count-with-details:hover .dm-count-tooltip,
        .dm-count-with-details:focus .dm-count-tooltip {
            opacity: 1;
            transform: translateY(0);
            visibility: visible;
        }

        .dm-count-tooltip-line {
            display: block;
            color: #e5e7eb;
            font-size: 0.78rem;
            font-weight: 500;
            line-height: 1.35;
            padding-left: 0.85rem;
            text-indent: -0.85rem;
            white-space: normal;
        }

        .dm-count-tooltip-line + .dm-count-tooltip-line {
            margin-top: 0.35rem;
        }

        .dm-count-muted,
        .dm-muted {
            color: var(--dm-muted);
        }

        .dm-path-cell {
            display: inline-block;
            max-width: 18rem;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            color: #cbd5e1;
        }

        .dm-presence-ok,
        .dm-presence-missing {
            display: inline-block;
            width: 100%;
            max-width: 4.6rem;
            text-align: center;
            border-radius: 999px;
            padding: 0.18rem 0.45rem;
            font-size: 0.76rem;
            font-weight: 700;
            white-space: nowrap;
        }

        .dm-presence-ok {
            background: rgba(20, 184, 166, 0.16);
            border: 1px solid rgba(20, 184, 166, 0.35);
            color: #5eead4;
        }

        .dm-presence-missing {
            background: rgba(148, 163, 184, 0.12);
            border: 1px solid rgba(148, 163, 184, 0.22);
            color: #cbd5e1;
        }

        .dm-export-spacer {
            height: 1rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
