"""Reusable UI components: tile(), kpi(), badge(), severity_pill(), state_card()."""

from __future__ import annotations

import html
from typing import Literal, Optional

import streamlit as st

from agents.schemas import SeverityLevel

_SEVERITY_META = {
    "Critical": ("#FF3B3B", "▲", "CRITICAL"),
    "High": ("#FF7A1A", "◆", "HIGH"),
    "Moderate": ("#FFC31F", "●", "MODERATE"),
    "Low": ("#2ED47A", "✓", "LOW"),
}


def badge(label: str, tone: str = "info") -> str:
    """Render an origin/status badge."""
    safe = html.escape(label, quote=True)
    cls = tone.lower() if tone.lower() in {"sample", "real", "estimated", "fallback", "critical"} else "info"
    return f'<span class="resq-badge {cls}" role="img" aria-label="{safe}">{safe}</span>'


def severity_pill(level: SeverityLevel | str) -> str:
    """Accessible severity pill: colour + icon + text."""
    key = level.value if isinstance(level, SeverityLevel) else str(level)
    color, icon, text = _SEVERITY_META.get(key, ("#3DA5FF", "ℹ", key.upper()))
    return (
        f'<span class="resq-badge" role="img" aria-label="Severity: {html.escape(text, quote=True)}" '
        f'style="border-color:{color};color:{color};'
        f'background:rgba(255,255,255,0.06);">{icon} {html.escape(text)}</span>'
    )


def tile(
    title: str,
    subtitle: str = "",
    origin_badge: Optional[str] = None,
    body_html: str = "",
    elevation: int = 1,
) -> str:
    """Render a glassmorphism Bento tile."""
    elev_cls = "elev-2" if elevation >= 2 else ""
    b_html = badge(origin_badge, origin_badge.lower()) if origin_badge else ""
    sub_html = f'<div class="resq-tile-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    return (
        f'<div class="resq-tile {elev_cls}">'
        f'<div class="resq-tile-header"><div><h3 class="resq-tile-title">{html.escape(title)}</h3>{sub_html}</div>{b_html}</div>'
        f'{body_html}</div>'
    )


def kpi(
    label: str,
    value: str,
    delta: str = "",
    accent: str = "#3DA5FF",
    icon: str = "",
    origin_tag: Optional[str] = None,
) -> str:
    """Render a KPI tile with monospace metric."""
    tag_html = badge(origin_tag, origin_tag.lower()) if origin_tag else ""
    delta_html = f'<div class="resq-kpi-delta">{html.escape(delta)}</div>' if delta else ""
    icon_html = f'<span aria-hidden="true">{html.escape(icon)}</span> ' if icon else ""
    return (
        f'<div class="resq-kpi" style="border-top:2px solid {accent};">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span class="resq-kpi-label">{icon_html}{html.escape(label)}</span>{tag_html}</div>'
        f'<div class="resq-kpi-val">{html.escape(value)}</div>'
        f'{delta_html}</div>'
    )


def state_card(kind: Literal["loading", "empty", "error"], title: str, message: str) -> str:
    """Render loading, empty, or error state card."""
    icons = {"loading": "⏳", "empty": "○", "error": "⚠"}
    role = "alert" if kind == "error" else "status"
    busy = ' aria-busy="true"' if kind == "loading" else ""
    return (
        f'<div class="resq-state-card" role="{role}"{busy}>'
        f'<strong><span aria-hidden="true">{icons.get(kind, "ℹ")}</span> {html.escape(title)}</strong><br/>'
        f'<span>{html.escape(message)}</span></div>'
    )


def animated_visual_modes() -> str:
    """Render the three animated visual styles used by the command center."""
    return (
        '<div class="resq-motion-grid">'
        '<div class="resq-motion-card resq-flood-card">'
        '<div class="resq-motion-copy"><span class="resq-motion-title">Flood waves</span>'
        '<span class="resq-motion-sub">Water rise and hazard movement</span></div></div>'
        '<div class="resq-motion-card resq-radar-card">'
        '<span class="resq-radar-hotspot one" aria-hidden="true"></span>'
        '<span class="resq-radar-hotspot two" aria-hidden="true"></span>'
        '<div class="resq-motion-copy"><span class="resq-motion-title">Radar sweep</span>'
        '<span class="resq-motion-sub">Satellite watch and pulsing hotspots</span></div></div>'
        '<div class="resq-motion-card resq-aurora-card">'
        '<div class="resq-motion-copy"><span class="resq-motion-title">Aurora drift</span>'
        '<span class="resq-motion-sub">Soft command-center atmosphere</span></div></div>'
        '</div>'
    )


def sample_data_banner(active: bool) -> None:
    """Persistent banner whenever sample data is active."""
    if active:
        st.markdown(
            '<div class="resq-banner-sample" role="note">'
            '<strong>⚠ SAMPLE DATA ACTIVE:</strong> One or more layers (GIS infrastructure, imagery, or telemetry) '
            'use bundled <code>SAMPLE</code> data for demonstration. Do not use for live operational dispatch.'
            '</div>',
            unsafe_allow_html=True,
        )
