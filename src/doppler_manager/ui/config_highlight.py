from __future__ import annotations

import streamlit as st


_CONFIG_HIGHLIGHT = (
    st.components.v2.component(
        "processing_config_highlight",
        html='<span aria-hidden="true"></span>',
        js=r"""
const jsonTokens = /(?<key>"(?:\\.|[^"\\\r\n])*"(?=\s*:))|(?<string>"(?:\\.|[^"\\\r\n])*")|(?<number>-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)|(?<literal>\b(?:true|false|null)\b)/g;
const yamlTokens = /(?<comment>(?:^|(?<=\s))#[^\r\n]*)|(?<key>(?:"(?:\\.|[^"\\\r\n])*"|'(?:''|[^'\r\n])*'|[\w.-][\w .-]*?)(?=[ \t]*:(?:\s|$)))|(?<string>"(?:\\.|[^"\\\r\n])*"|'(?:''|[^'\r\n])*')|(?<number>[-+]?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)|(?<literal>\b(?:true|false|null|yes|no|on|off)\b|~)/gim;

function renderTokens(target, text, tokens) {
    const fragment = document.createDocumentFragment();
    let offset = 0;
    for (const match of text.matchAll(tokens)) {
        fragment.append(text.slice(offset, match.index));
        const type = Object.keys(match.groups).find(key => match.groups[key] !== undefined);
        const token = document.createElement("span");
        token.className = `dm-config-token-${type}`;
        token.textContent = match[0];
        fragment.append(token);
        offset = match.index + match[0].length;
    }
    // Keep an empty last line the same height as in the textarea.
    fragment.append(text.slice(offset) + "\u200b");
    target.replaceChildren(fragment);
}

export default function highlightConfig({ data }) {
    let cleanup;
    const frame = requestAnimationFrame(() => {
        const textarea = document.querySelector(`.st-key-${data.editorKey} textarea`);
        const host = textarea?.parentElement;
        if (!host) {
            return;
        }

        const overlay = document.createElement("pre");
        overlay.className = "dm-config-highlight";
        overlay.setAttribute("aria-hidden", "true");
        const tokens = data.language === "json" ? jsonTokens : yamlTokens;
        const render = () => renderTokens(overlay, textarea.value, tokens);
        render();
        host.append(overlay);
        host.classList.add("dm-config-highlight-host");
        textarea.classList.add("dm-config-highlight-input");
        textarea.addEventListener("input", render);
        textarea.addEventListener("focus", render);
        cleanup = () => {
            textarea.removeEventListener("input", render);
            textarea.removeEventListener("focus", render);
            textarea.classList.remove("dm-config-highlight-input");
            host.classList.remove("dm-config-highlight-host");
            overlay.remove();
        };
    });
    return () => {
        cancelAnimationFrame(frame);
        cleanup?.();
    };
}
""",
        isolate_styles=False,
    )
    if hasattr(st.components, "v2")
    else None
)


def render_config_highlight(editor_key: str, language: str) -> None:
    if _CONFIG_HIGHLIGHT is None:
        return
    try:
        _CONFIG_HIGHLIGHT(
            key=f"{editor_key}_highlight",
            data={"editorKey": editor_key, "language": language},
            height=1,
        )
    except ValueError as exc:
        if "not registered" not in str(exc):
            raise
