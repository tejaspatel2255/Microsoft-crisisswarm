"""UI theme CSS and small render helpers for the CrisisSwarm dashboard."""
from __future__ import annotations

import html
from typing import Literal

import streamlit as st

_BASE_CSS = """
<style>
.cs-muted { color: #5B6472; font-size: 0.9rem; }
.cs-stepper { display: flex; gap: 8px; flex-wrap: wrap; margin: 8px 0 16px 0; }
.cs-step {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid #E3E7ED;
    background: #FFFFFF;
    color: #5B6472;
    font-size: 0.875rem;
    font-weight: 500;
}
.cs-step-active {
    border-color: #C62828;
    color: #C62828;
    font-weight: 600;
}
.cs-step-done {
    border-color: #15803D;
    color: #15803D;
}
.cs-badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 8px;
    font-size: 0.78rem;
    font-weight: 600;
    border: 1px solid transparent;
}
.cs-badge-info { background: #EFF6FF; color: #1D4ED8; border-color: #BFDBFE; }
.cs-badge-ok { background: #F0FDF4; color: #15803D; border-color: #BBF7D0; }
.cs-badge-warn { background: #FFFBEB; color: #B45309; border-color: #FDE68A; }
.cs-badge-crit { background: #FEF2F2; color: #C62828; border-color: #FECACA; }
</style>
"""


def inject_base_css() -> None:
    """Inject minimal, class-scoped CSS for the EOC console."""
    st.markdown(_BASE_CSS, unsafe_allow_html=True)


def render_stepper(stage: Literal["idle", "awaiting_approval", "complete"]) -> None:
    """Render the 3-step Scenario -> Review -> Report indicator."""
    steps = [
        ("1. Scenario", "idle"),
        ("2. Review", "awaiting_approval"),
        ("3. Report", "complete"),
    ]
    order = {"idle": 0, "awaiting_approval": 1, "complete": 2}
    current = order.get(stage, 0)
    parts = []
    for idx, (label, _) in enumerate(steps):
        if idx < current:
            cls = "cs-step cs-step-done"
        elif idx == current:
            cls = "cs-step cs-step-active"
        else:
            cls = "cs-step"
        parts.append(f'<span class="{cls}">{html.escape(label)}</span>')
    st.markdown(f'<div class="cs-stepper">{"".join(parts)}</div>', unsafe_allow_html=True)


def status_badge(label: str, kind: Literal["info", "ok", "warn", "crit"] = "info") -> str:
    """Return an escaped HTML status badge with explicit text label."""
    safe = html.escape(label)
    return f'<span class="cs-badge cs-badge-{kind}">{safe}</span>'
