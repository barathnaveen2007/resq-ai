"""Hybrid Glassmorphism + Bento Box Dark Navy Command Center theme."""

from __future__ import annotations

import streamlit as st


def get_theme_css(background_effects: bool = True) -> str:
    """Return full CSS for RESQ AI command center."""
    css = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {
  --bg-0: #060B18;
  --bg-1: #0A1226;
  --bg-2: #0F1B36;
  --glass-bg: rgba(255, 255, 255, 0.06);
  --glass-bg-elevated: rgba(255, 255, 255, 0.08);
  --glass-border: rgba(255, 255, 255, 0.10);
  --glass-highlight: rgba(255, 255, 255, 0.14);
  --text-primary: #EAF0FF;
  --text-secondary: #A9B6D3;
  --critical: #FF3B3B;
  --high: #FF7A1A;
  --moderate: #FFC31F;
  --low: #2ED47A;
  --info: #3DA5FF;
  --radius-lg: 20px;
  --radius-md: 14px;
  --radius-sm: 10px;
  --gap: 16px;
}

html, body, [class*="css"] {
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  color: var(--text-primary);
  background-color: var(--bg-0);
}

@keyframes resq-bg-drift {
  0% { background-position: 0% 0%; }
  50% { background-position: 100% 50%; }
  100% { background-position: 0% 0%; }
}

.stApp {
  background: linear-gradient(135deg, #060B18 0%, #0A1226 40%, #0F1B36 75%, #060B18 100%);
  background-size: 220% 220%;
  animation: resq-bg-drift 18s ease-in-out infinite;
}

.mono {
  font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
}

@keyframes resq-fade-up {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes resq-pulse-dot {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.45;
    transform: scale(0.82);
  }
}

@keyframes resq-border-shimmer {
  0% { background-position: 0% 50%; }
  50% { background-position: 100% 50%; }
  100% { background-position: 0% 50%; }
}

@keyframes resq-ring {
  0% { box-shadow: 0 0 0 0 rgba(46, 212, 122, 0.55); }
  70% { box-shadow: 0 0 0 8px rgba(46, 212, 122, 0); }
  100% { box-shadow: 0 0 0 0 rgba(46, 212, 122, 0); }
}

@keyframes resq-scan {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(200%); }
}

@keyframes resq-flood-wave {
  0% { transform: translate3d(-18%, 8px, 0) rotate(-1deg); }
  50% { transform: translate3d(12%, -8px, 0) rotate(1deg); }
  100% { transform: translate3d(-18%, 8px, 0) rotate(-1deg); }
}

@keyframes resq-radar-sweep {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

@keyframes resq-aurora-drift {
  0% { background-position: 15% 30%, 85% 70%, 50% 50%; }
  50% { background-position: 70% 20%, 20% 75%, 55% 35%; }
  100% { background-position: 15% 30%, 85% 70%, 50% 50%; }
}

.resq-live-dot {
  display: inline-block;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--low);
  margin-right: 8px;
  animation: resq-pulse-dot 2s ease-in-out infinite, resq-ring 2s ease-out infinite;
}

.resq-tile.elev-2 {
  position: relative;
  overflow: hidden;
  background: linear-gradient(135deg, rgba(255,255,255,0.09) 0%, rgba(255,255,255,0.04) 100%);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.18), 0 12px 32px rgba(0, 0, 0, 0.36);
}

.resq-tile.elev-2::after {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  width: 55%;
  height: 3px;
  background: linear-gradient(90deg, transparent, #3DA5FF, #2ED47A, transparent);
  animation: resq-scan 2.8s linear infinite;
}

.resq-tile {
  background: var(--glass-bg);
  border: 1px solid var(--glass-border);
  box-shadow: inset 0 1px 0 var(--glass-highlight), 0 8px 24px rgba(0, 0, 0, 0.28);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  border-radius: var(--radius-lg);
  padding: 16px 18px;
  margin-bottom: var(--gap);
  animation: resq-fade-up 0.45s cubic-bezier(0.16, 1, 0.3, 1) both;
  transition: transform 0.22s cubic-bezier(0.16, 1, 0.3, 1), border-color 0.22s ease, box-shadow 0.22s ease;
}

.resq-tile:hover {
  transform: translateY(-2px);
  border-color: rgba(61, 165, 255, 0.28);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.20), 0 14px 32px rgba(0, 0, 0, 0.38);
}

.resq-tile.elev-2 {
  background: var(--glass-bg-elevated);
  box-shadow: inset 0 1px 0 var(--glass-highlight), 0 12px 32px rgba(0, 0, 0, 0.36);
}

.resq-tile-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  gap: 8px;
}

.resq-tile-title {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 600;
  color: var(--text-primary);
  letter-spacing: 0.01em;
}

.resq-tile-sub {
  font-size: 0.78rem;
  color: var(--text-secondary);
}

.resq-kpi {
  background: var(--glass-bg);
  border: 1px solid var(--glass-border);
  box-shadow: inset 0 1px 0 var(--glass-highlight);
  backdrop-filter: blur(16px);
  border-radius: var(--radius-md);
  padding: 14px 16px;
  animation: resq-fade-up 0.5s cubic-bezier(0.16, 1, 0.3, 1) both;
  transition: transform 0.22s cubic-bezier(0.16, 1, 0.3, 1), border-color 0.22s ease, background 0.22s ease;
}

.resq-kpi:hover {
  transform: translateY(-3px);
  background: var(--glass-bg-elevated);
  border-color: rgba(255, 255, 255, 0.22);
}

.stButton > button {
  transition: transform 0.18s cubic-bezier(0.16, 1, 0.3, 1), border-color 0.18s ease !important;
}

.stApp :focus-visible {
  outline: 2px solid var(--info);
  outline-offset: 2px;
}

.stButton > button:hover {
  transform: translateY(-1px);
}

.resq-kpi-label {
  display: block;
  font-size: 0.75rem;
  color: var(--text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  overflow-wrap: anywhere;
}

.resq-kpi-origin {
  min-height: 28px;
  padding-top: 5px;
}

.resq-kpi-val {
  font-family: 'JetBrains Mono', monospace;
  font-size: 1.55rem;
  font-weight: 600;
  color: var(--text-primary);
  margin: 4px 0 2px 0;
  overflow-wrap: anywhere;
}

.resq-kpi-delta {
  font-size: 0.76rem;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.resq-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px;
  border-radius: var(--radius-sm);
  font-size: 0.72rem;
  font-weight: 600;
  font-family: 'JetBrains Mono', monospace;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.07);
  color: var(--text-primary);
}

.resq-badge.sample { border-color: #FFC31F; color: #FFC31F; background: rgba(255, 195, 31, 0.12); }
.resq-badge.real { border-color: #2ED47A; color: #2ED47A; background: rgba(46, 212, 122, 0.12); }
.resq-badge.estimated { border-color: #3DA5FF; color: #3DA5FF; background: rgba(61, 165, 255, 0.12); }
.resq-badge.fallback { border-color: #FF7A1A; color: #FF7A1A; background: rgba(255, 122, 26, 0.12); }
.resq-badge.critical { border-color: #FF3B3B; color: #FF3B3B; background: rgba(255, 59, 59, 0.14); }
.resq-badge.simulated { border-color: #FF7A1A; color: #FF7A1A; background: rgba(255, 122, 26, 0.12); }

.resq-banner-sample {
  background: linear-gradient(90deg, rgba(255, 195, 31, 0.14), rgba(255, 122, 26, 0.10), rgba(255, 195, 31, 0.14));
  background-size: 200% 100%;
  animation: resq-border-shimmer 6s ease infinite;
  border: 1px solid rgba(255, 195, 31, 0.45);
  color: #EAF0FF;
  border-radius: var(--radius-md);
  padding: 10px 14px;
  margin-bottom: var(--gap);
  font-size: 0.85rem;
}

section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #060B18 0%, #0A1226 100%);
  border-right: 1px solid rgba(255, 255, 255, 0.08);
}

.stTabs [data-baseweb="tab-list"] {
  display: flex;
  justify-content: flex-start;
  align-items: center;
  gap: 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.12);
  padding-bottom: 8px;
  margin-bottom: 12px;
}

.stTabs [data-baseweb="tab"] {
  border-radius: 10px;
  padding: 8px 16px;
  font-weight: 600;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(255, 255, 255, 0.04);
  transition: background 0.2s ease, transform 0.2s ease, border-color 0.2s ease;
}

.stTabs [data-baseweb="tab"][aria-selected="true"] {
  background: rgba(61, 165, 255, 0.16) !important;
  border-color: rgba(61, 165, 255, 0.5) !important;
  color: #EAF0FF !important;
}

.stTabs [data-baseweb="tab"]:hover {
  background: rgba(255, 255, 255, 0.08);
  transform: translateY(-1px);
}

.resq-state-card {
  border-radius: var(--radius-md);
  border: 1px dashed var(--glass-border);
  padding: 16px;
  background: rgba(255, 255, 255, 0.03);
  color: var(--text-secondary);
  font-size: 0.85rem;
}

.resq-motion-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin: 2px 0 16px;
}

.resq-motion-card {
  position: relative;
  min-height: 150px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.10);
  border-radius: var(--radius-md);
  isolation: isolate;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12), 0 12px 26px rgba(0, 0, 0, 0.24);
}

.resq-motion-card::after {
  content: "";
  position: absolute;
  z-index: 1;
  left: 0;
  right: 0;
  bottom: 0;
  height: 48%;
  background: linear-gradient(180deg, transparent, rgba(4, 11, 30, 0.88));
  pointer-events: none;
}

.stApp::before,
.stApp::after {
  position: fixed;
  z-index: -1;
  pointer-events: none;
}

[data-testid="stMain"] {
  position: relative;
  z-index: 0;
}

.stApp iframe {
  position: relative;
  z-index: 1;
  pointer-events: auto;
}

.stApp::before,
.stApp::after {
  position: fixed;
  z-index: -1;
  pointer-events: none;
}

[data-testid="stMain"] {
  position: relative;
  z-index: 0;
}

.stApp iframe {
  position: relative;
  z-index: 1;
  pointer-events: auto;
}

.resq-motion-copy {
  position: absolute;
  z-index: 3;
  left: 16px;
  right: 16px;
  bottom: 14px;
}

.resq-motion-title {
  display: block;
  font-size: 1rem;
  font-weight: 700;
  color: var(--text-primary);
}

.resq-motion-sub {
  display: block;
  margin-top: 3px;
  color: var(--text-secondary);
  font-size: 0.78rem;
}

.resq-flood-card {
  background: linear-gradient(180deg, #102E63 0%, #1D4F82 65%, #07182F 100%);
}

.resq-flood-card::before {
  content: "";
  position: absolute;
  z-index: 0;
  left: -30%;
  top: -42%;
  width: 160%;
  height: 104%;
  border-radius: 42% 58% 48% 52%;
  background:
    radial-gradient(ellipse at 25% 52%, rgba(61, 165, 255, 0.72), transparent 31%),
    radial-gradient(ellipse at 72% 38%, rgba(46, 212, 122, 0.22), transparent 34%),
    linear-gradient(155deg, rgba(12, 62, 124, 0.92), rgba(3, 16, 38, 0.88));
  box-shadow: 0 0 28px rgba(61, 165, 255, 0.18);
  animation: resq-flood-wave 7s ease-in-out infinite;
}

.resq-radar-card {
  background:
    linear-gradient(rgba(61, 165, 255, 0.10) 1px, transparent 1px),
    linear-gradient(90deg, rgba(61, 165, 255, 0.10) 1px, transparent 1px),
    radial-gradient(circle at 50% 46%, #15375A 0%, #091831 78%);
  background-size: 24px 24px, 24px 24px, auto;
}

.resq-radar-card::before {
  content: "";
  position: absolute;
  z-index: 0;
  width: 220px;
  height: 220px;
  left: calc(50% - 110px);
  top: -70px;
  border-radius: 50%;
  background: conic-gradient(from 90deg, transparent 0deg, transparent 300deg, rgba(61, 165, 255, 0.68) 348deg, rgba(46, 212, 122, 0.92) 360deg);
  transform-origin: center;
  animation: resq-radar-sweep 4.2s linear infinite;
  opacity: 0.82;
}

.resq-radar-card .resq-radar-hotspot {
  position: absolute;
  z-index: 2;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #FF7A1A;
  box-shadow: 0 0 14px #FF7A1A;
  animation: resq-pulse-dot 2s ease-in-out infinite;
}

.resq-radar-card .resq-radar-hotspot.one { left: 30%; top: 28%; }
.resq-radar-card .resq-radar-hotspot.two { right: 23%; top: 48%; background: #FF3B3B; box-shadow: 0 0 14px #FF3B3B; animation-delay: 0.7s; }

.resq-aurora-card {
  background:
    radial-gradient(ellipse at 18% 28%, rgba(61, 165, 255, 0.82), transparent 28%),
    radial-gradient(ellipse at 82% 66%, rgba(46, 212, 122, 0.35), transparent 31%),
    radial-gradient(ellipse at 52% 48%, rgba(89, 91, 255, 0.48), transparent 34%),
    #0A1733;
  background-size: 130% 130%, 140% 140%, 150% 150%, auto;
  animation: resq-aurora-drift 10s ease-in-out infinite;
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation: none !important;
    transition: none !important;
  }
  .resq-tile:hover,
  .resq-kpi:hover,
  .stButton > button:hover,
  .stTabs [data-baseweb="tab"]:hover {
    transform: none !important;
  }
  .resq-radar-icon animateTransform {
    display: none;
  }
}

@media (prefers-reduced-transparency: reduce) {
  .resq-tile, .resq-tile.elev-2, .resq-kpi {
    background: #0F1B36 !important;
    backdrop-filter: none !important;
    -webkit-backdrop-filter: none !important;
  }
}

@media (forced-colors: active) {
  .stApp :focus-visible {
    outline: 2px solid Highlight;
  }
  .resq-tile,
  .resq-kpi,
  .resq-state-card,
  .resq-badge {
    border: 1px solid CanvasText;
  }
}

@media (max-width: 1199px) {
  [data-testid="stMainBlockContainer"] {
    padding-left: 1.5rem;
    padding-right: 1.5rem;
  }
  [data-testid="stHorizontalBlock"] {
    flex-wrap: wrap !important;
    gap: 0.75rem !important;
  }
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    flex: 1 1 calc(50% - 0.75rem) !important;
    width: calc(50% - 0.75rem) !important;
    min-width: min(100%, 280px) !important;
  }
  .resq-kpi-val { font-size: clamp(1.15rem, 2vw, 1.4rem); }
}

@media (max-width: 700px) {
  [data-testid="stMainBlockContainer"] {
    padding: 1rem 0.75rem 2rem !important;
  }
  .resq-motion-grid {
    grid-template-columns: 1fr;
  }
  .resq-motion-card {
    min-height: 138px;
  }
  [data-testid="stHorizontalBlock"] {
    gap: 0.6rem !important;
  }
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    flex: 1 1 100% !important;
    width: 100% !important;
    min-width: 100% !important;
    max-width: 100% !important;
  }
  .resq-tile {
    padding: 12px;
    border-radius: 14px;
    margin-bottom: 12px;
  }
  .resq-tile-header {
    align-items: flex-start;
    flex-wrap: wrap;
  }
  .resq-kpi { padding: 12px; }
  .resq-kpi-val {
    font-size: clamp(1.15rem, 6vw, 1.45rem);
    overflow-wrap: anywhere;
  }
  .resq-tile-sub,
  .resq-kpi-delta {
    overflow-wrap: anywhere;
  }
  .resq-badge { white-space: normal; }
  .stTabs [data-baseweb="tab-list"] {
    flex-wrap: nowrap;
    justify-content: flex-start;
    gap: 6px;
    overflow-x: auto;
    overscroll-behavior-x: contain;
    scrollbar-width: thin;
  }
  .stTabs [data-baseweb="tab"] {
    flex: 0 0 auto;
    padding: 8px 10px;
    font-size: 0.8rem;
    white-space: nowrap;
  }
  .stButton > button {
    min-height: 44px;
    white-space: normal;
  }
  [data-testid="stDataFrame"],
  [data-testid="stTable"],
  iframe {
    max-width: 100%;
  }
}
</style>
"""
    if not background_effects:
        css += """
<style>
.stApp { animation: none !important; background-size: auto !important; }
.resq-motion-card, .resq-banner-sample, .resq-tile, .resq-kpi,
.resq-live-dot, .resq-radar-icon animateTransform {
  animation: none !important;
}
</style>
"""
    return css


def inject_theme(background_effects: bool = True) -> None:
    """Inject command center CSS into Streamlit."""
    st.markdown(get_theme_css(background_effects), unsafe_allow_html=True)
