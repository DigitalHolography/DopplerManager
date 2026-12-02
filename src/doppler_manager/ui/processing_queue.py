from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass

import streamlit as st


QUEUE_WIDTH_KEY = "processing_queue_width"
DEFAULT_QUEUE_WIDTH = 380
_QUEUE_COMPONENT_KEY = "processing_queue_rows"


@dataclass(frozen=True)
class ProcessingQueueRow:
    file_id: str
    path: str
    status: str


_QUEUE_COMPONENT = (
    st.components.v2.component(
        "processing_acquisition_queue",
        html='<div class="dm-processing-queue" role="group" aria-label="Selected acquisitions"></div>',
        js=r"""
const STATUS_LABELS = {pending: "Waiting", running: "Running", complete: "Complete", failed: "Error"};

function makeRow(fileId) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "dm-processing-queue-row";
    row.dataset.fileId = fileId;

    const path = document.createElement("span");
    path.className = "dm-processing-queue-path";
    const start = document.createElement("span");
    start.className = "dm-processing-queue-start";
    const end = document.createElement("span");
    end.className = "dm-processing-queue-end";
    end.append(document.createElement("bdi"));
    path.append(start, end);
    const status = document.createElement("span");
    status.className = "dm-processing-queue-indicator";
    status.setAttribute("aria-hidden", "true");
    row.append(path, status);
    return row;
}

export default function renderQueue({ data, parentElement, setTriggerValue }) {
    const queue = parentElement.querySelector(".dm-processing-queue");
    const existing = new Map(Array.from(queue.children, row => [row.dataset.fileId, row]));
    for (const [index, item] of data.rows.entries()) {
        const row = existing.get(item.file_id) ?? makeRow(item.file_id);
        existing.delete(item.file_id);
        row.dataset.status = item.status;
        row.setAttribute("aria-label", `${item.path} (${STATUS_LABELS[item.status]})`);
        row.setAttribute("aria-pressed", String(item.file_id === data.selected));
        if (row.title !== item.path) {
            row.title = item.path;
            const split = Math.max(item.path.lastIndexOf("\\"), item.path.lastIndexOf("/")) + 1;
            row.querySelector(".dm-processing-queue-start").textContent = item.path.slice(0, split);
            row.querySelector(".dm-processing-queue-end bdi").textContent = item.path.slice(split);
        }
        if (queue.children[index] !== row) {
            queue.insertBefore(row, queue.children[index] ?? null);
        }
    }
    for (const row of existing.values()) {
        row.remove();
    }

    function select(event) {
        const row = event.target.closest(".dm-processing-queue-row");
        if (row && queue.contains(row)) {
            const previous = queue.querySelector('[aria-pressed="true"]');
            previous?.setAttribute("aria-pressed", "false");
            row.setAttribute("aria-pressed", "true");
            setTriggerValue("file", row.dataset.fileId);
        }
    }
    queue.addEventListener("click", select);
    return () => queue.removeEventListener("click", select);
}
""",
        isolate_styles=False,
    )
    if hasattr(st.components, "v2")
    else None
)


def render_processing_queue_header(*, can_choose: bool) -> bool:
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.markdown("**Acquisitions**")
        with st.container(horizontal=True, gap="xxsmall", width="content"):
            choose = st.button(
                "Choose",
                icon=":material/checklist:",
                help="Choose acquisitions to run",
                key="processing_choose_acquisitions",
                disabled=not can_choose,
            )
            with st.popover("", icon=":material/tune:", help="Adjust the width of the processing panel"):
                st.slider("Panel width (px)", min_value=240, max_value=560, step=20, key=QUEUE_WIDTH_KEY)
    return choose


def render_processing_queue(
    rows: Sequence[ProcessingQueueRow],
    selected_file_id: str,
    on_select: Callable[[str], None],
) -> None:
    if not rows:
        st.caption("No acquisitions selected.")
        return

    def select_file() -> None:
        state = st.session_state.get(_QUEUE_COMPONENT_KEY, {})
        selected = state.get("file") if isinstance(state, dict) else getattr(state, "file", None)
        if any(row.file_id == selected for row in rows):
            on_select(selected)

    if _QUEUE_COMPONENT is not None:
        try:
            _QUEUE_COMPONENT(
                key=_QUEUE_COMPONENT_KEY,
                data={"rows": [asdict(row) for row in rows], "selected": selected_file_id},
                on_file_change=select_file,
            )
            return
        except ValueError as exc:
            if "not registered" not in str(exc):
                raise

    for index, row in enumerate(rows):
        st.button(
            row.path,
            key=f"processing_queue_file_{index}",
            help=row.path,
            type="primary" if row.file_id == selected_file_id else "secondary",
            on_click=on_select,
            args=(row.file_id,),
            width="stretch",
        )
