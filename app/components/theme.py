"""Visual layer for the DriftTrace dashboard: CSS (glass cards, 3D tilt, animated gradients), hero banner,
pipeline cards and Plotly helpers incl. a rotatable 3D evidence graph. Purely presentational: no numbers are computed here."""
from __future__ import annotations
import math

PALETTE = {"bg": "#0A0F24", "panel": "#121936", "violet": "#7C6CFF", "cyan": "#22D3EE", "green": "#34D399", "amber": "#FBBF24",
           "rose": "#FB7185", "grey": "#8B93B8", "text": "#E8EBF8"}

CSS = """
<style>
html, body, [class*="css"], .stApp {font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;}
.stApp {
  background:
    radial-gradient(1200px 600px at 8% -10%, rgba(124,108,255,.28), transparent 60%),
    radial-gradient(900px 500px at 100% 0%, rgba(34,211,238,.16), transparent 55%),
    radial-gradient(800px 600px at 50% 120%, rgba(251,113,133,.10), transparent 60%),
    #0A0F24;
  background-attachment: fixed;
}
.block-container {padding-top: 2.2rem; max-width: 1240px; animation: dt-rise .6s ease both;}
@keyframes dt-rise {from {opacity:0; transform: translateY(14px);} to {opacity:1; transform:none;}}
@keyframes dt-shift {0% {background-position: 0% 50%;} 50% {background-position: 100% 50%;} 100% {background-position: 0% 50%;}}
@keyframes dt-float {0%,100% {transform: translateY(0);} 50% {transform: translateY(-8px);}}
@keyframes dt-spin {from {transform: rotateX(-24deg) rotateY(0deg);} to {transform: rotateX(-24deg) rotateY(360deg);}}
@keyframes dt-glow {0%,100% {box-shadow: 0 0 0 rgba(124,108,255,0);} 50% {box-shadow: 0 0 28px rgba(124,108,255,.35);}}

h1 {font-weight: 800 !important; letter-spacing: -0.02em;
    background: linear-gradient(90deg, #A89CFF, #22D3EE 45%, #7C6CFF 90%); background-size: 200% 100%;
    -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; animation: dt-shift 9s ease infinite;}
h2, h3 {font-weight: 700 !important; letter-spacing: -0.01em;}
h3 {border-left: 3px solid #7C6CFF; padding: 0 0 0 .75rem !important; margin-top: .6rem;}
[data-testid="stCaptionContainer"] {color: #9AA3C7 !important;}
hr {border-color: rgba(255,255,255,.08);}

/* sidebar */
[data-testid="stSidebar"] {background: linear-gradient(180deg, #0F1630 0%, #0A0F24 100%); border-right: 1px solid rgba(124,108,255,.25);}
[data-testid="stSidebar"] h3 {border-left: none; padding-left: 0; background: linear-gradient(90deg,#A89CFF,#22D3EE); -webkit-background-clip: text; -webkit-text-fill-color: transparent;}
[data-testid="stSidebarNav"] a {border-radius: 10px; transition: all .2s ease;}
[data-testid="stSidebarNav"] a:hover {background: rgba(124,108,255,.18); transform: translateX(4px);}
[data-testid="stSidebarNav"] a[aria-current="page"] {background: linear-gradient(90deg, rgba(124,108,255,.35), rgba(34,211,238,.12)); border: 1px solid rgba(124,108,255,.45);}

/* metric cards: glass + 3D tilt on hover */
[data-testid="stMetric"] {
  background: linear-gradient(145deg, rgba(255,255,255,.08), rgba(255,255,255,.02));
  border: 1px solid rgba(255,255,255,.10); border-radius: 16px; padding: 16px 18px;
  backdrop-filter: blur(10px); box-shadow: 0 10px 30px rgba(0,0,0,.35), inset 0 1px 0 rgba(255,255,255,.08);
  transform-style: preserve-3d; transition: transform .25s ease, box-shadow .25s ease, border-color .25s ease;}
[data-testid="stMetric"]:hover {transform: perspective(700px) rotateX(5deg) rotateY(-6deg) translateY(-6px) scale(1.02);
  box-shadow: 0 22px 44px rgba(0,0,0,.5), 0 0 30px rgba(124,108,255,.35); border-color: rgba(124,108,255,.6);}
[data-testid="stMetricValue"] {font-weight: 800; background: linear-gradient(90deg,#fff,#B9B2FF); -webkit-background-clip: text; -webkit-text-fill-color: transparent;}
[data-testid="stMetricLabel"] {color: #9AA3C7;}

/* expanders, alerts, tables, plots */
[data-testid="stExpander"] {background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.09) !important; border-radius: 14px; transition: border-color .2s, box-shadow .2s;}
[data-testid="stExpander"]:hover {border-color: rgba(124,108,255,.55) !important; box-shadow: 0 8px 28px rgba(124,108,255,.15);}
[data-testid="stAlert"] {border-radius: 14px; backdrop-filter: blur(6px); border: 1px solid rgba(255,255,255,.08);}
[data-testid="stDataFrame"] {border-radius: 14px; overflow: hidden; border: 1px solid rgba(255,255,255,.09); box-shadow: 0 8px 26px rgba(0,0,0,.3);}
[data-testid="stPlotlyChart"] {background: rgba(255,255,255,.025); border: 1px solid rgba(255,255,255,.08); border-radius: 16px; padding: 6px; box-shadow: 0 10px 30px rgba(0,0,0,.3);}
.stButton button, .stFormSubmitButton button {border-radius: 12px; border: 1px solid rgba(124,108,255,.6); background: linear-gradient(135deg,#7C6CFF,#5B8CFF); color: #fff; font-weight: 600; transition: all .2s;}
.stButton button:hover, .stFormSubmitButton button:hover {transform: translateY(-2px); box-shadow: 0 10px 24px rgba(124,108,255,.45);}

/* badges */
.dt-badge {display:inline-block; padding:3px 12px; border-radius:999px; font-size:.76rem; font-weight:600; margin-right:6px; border:1px solid transparent; letter-spacing:.01em;}
.dt-ok {background:rgba(52,211,153,.14); color:#6EE7B7; border-color:rgba(52,211,153,.45);}
.dt-warn {background:rgba(251,191,36,.13); color:#FCD34D; border-color:rgba(251,191,36,.45);}
.dt-bad {background:rgba(251,113,133,.14); color:#FDA4AF; border-color:rgba(251,113,133,.45);}
.dt-info {background:rgba(34,211,238,.12); color:#67E8F9; border-color:rgba(34,211,238,.4);}
.dt-muted {background:rgba(139,147,184,.14); color:#B9C0DE; border-color:rgba(139,147,184,.35);}
.dt-card {border:1px solid rgba(255,255,255,.1); border-radius:14px; padding:14px 16px; background:rgba(255,255,255,.04); margin-bottom:10px;}
.dt-small {font-size:.85rem; color:#9AA3C7;}

/* hero with a rotating 3D prism (decorative) */
.dt-hero {position:relative; display:flex; align-items:center; gap:28px; padding:28px 32px; margin:6px 0 22px; border-radius:22px; overflow:hidden;
  background: linear-gradient(120deg, rgba(124,108,255,.28), rgba(34,211,238,.10) 55%, rgba(251,113,133,.12)); background-size: 220% 220%; animation: dt-shift 14s ease infinite;
  border: 1px solid rgba(255,255,255,.14); box-shadow: 0 24px 60px rgba(0,0,0,.45), inset 0 1px 0 rgba(255,255,255,.12);}
.dt-hero h2 {margin:0 0 6px; border:none; padding:0; font-size:1.55rem; color:#fff;}
.dt-hero p {margin:0; color:#CBD1EE; max-width:640px; line-height:1.55;}
.dt-scene {width:120px; height:120px; perspective:640px; flex:0 0 auto; animation: dt-float 5s ease-in-out infinite;}
.dt-prism {position:relative; width:84px; height:84px; margin:18px; transform-style:preserve-3d; animation: dt-spin 16s linear infinite;}
.dt-prism i {position:absolute; inset:0; border:1.5px solid rgba(168,156,255,.9); border-radius:10px; background:linear-gradient(135deg, rgba(124,108,255,.28), rgba(34,211,238,.18));
  box-shadow: 0 0 22px rgba(124,108,255,.45) inset;}
.dt-prism i:nth-child(1) {transform: translateZ(42px);} .dt-prism i:nth-child(2) {transform: rotateY(180deg) translateZ(42px);}
.dt-prism i:nth-child(3) {transform: rotateY(90deg) translateZ(42px);} .dt-prism i:nth-child(4) {transform: rotateY(-90deg) translateZ(42px);}
.dt-prism i:nth-child(5) {transform: rotateX(90deg) translateZ(42px);} .dt-prism i:nth-child(6) {transform: rotateX(-90deg) translateZ(42px);}

/* pipeline step cards: 3D tilt */
.dt-steps {display:grid; grid-template-columns: repeat(5, 1fr); gap:14px; margin: 8px 0 20px; perspective: 1100px;}
.dt-step {position:relative; padding:16px 14px 14px; border-radius:16px; background: linear-gradient(150deg, rgba(255,255,255,.09), rgba(255,255,255,.02));
  border: 1px solid rgba(255,255,255,.12); box-shadow: 0 12px 30px rgba(0,0,0,.35); transform-style: preserve-3d; transition: transform .3s ease, box-shadow .3s ease, border-color .3s;}
.dt-step:hover {transform: rotateX(8deg) rotateY(-10deg) translateY(-8px) translateZ(20px); border-color: rgba(34,211,238,.6); box-shadow: 0 26px 50px rgba(0,0,0,.55), 0 0 34px rgba(34,211,238,.25);}
.dt-step b {display:block; font-size:.98rem; margin: 6px 0 4px; color:#fff;} .dt-step span {font-size:.8rem; color:#AEB6D8; line-height:1.4; display:block;}
.dt-step .dt-num {display:inline-flex !important; font-size:.85rem !important; line-height:1; align-items:center; justify-content:center; width:28px; height:28px; border-radius:50%; font-weight:800; font-size:.85rem; color:#0A0F24 !important; background: linear-gradient(135deg,#A89CFF,#22D3EE); box-shadow: 0 0 16px rgba(124,108,255,.6);}
@media (max-width: 900px) {.dt-steps {grid-template-columns: 1fr 1fr;} .dt-hero {flex-direction: column; align-items:flex-start;}}
@media (prefers-reduced-motion: reduce) {* {animation: none !important; transition: none !important;}}
</style>
"""

STEPS = [("Detect", "Run both versions on the same cases; flag newly failing checks."), ("Diff", "List every change unit between A and B: docs, config, prompt, tools."),
         ("Trace", "Read retrieval, citation and tool evidence from recorded traces."), ("Rerun", "Add one change to A, revert one in B; repeat to check stability."),
         ("Verdict", "Supported, weakened or inconclusive, never a stronger claim than the evidence.")]


def hero(headline: str, text: str) -> str:
    prism = '<div class="dt-scene"><div class="dt-prism"><i></i><i></i><i></i><i></i><i></i><i></i></div></div>'
    return f'<div class="dt-hero">{prism}<div><h2>{headline}</h2><p>{text}</p></div></div>'


def pipeline() -> str:
    cards = "".join(f'<div class="dt-step"><span class="dt-num">{i}</span><b>{t}</b><span>{d}</span></div>' for i, (t, d) in enumerate(STEPS, 1))
    return f'<div class="dt-steps">{cards}</div>'


def style_fig(fig, height=380):
    """Apply the dark DriftTrace look to a Plotly figure (2D or 3D)."""
    fig.update_layout(height=height, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter, sans-serif", color=PALETTE["text"]),
                      margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h", y=-0.2, font=dict(color="#C5CBEA")))
    fig.update_xaxes(gridcolor="rgba(255,255,255,.07)", zerolinecolor="rgba(255,255,255,.12)")
    fig.update_yaxes(gridcolor="rgba(255,255,255,.07)", zerolinecolor="rgba(255,255,255,.12)")
    return fig


RES_COLOR = {"supported_within_tested_environment": PALETTE["green"], "weakened_by_available_evidence": PALETTE["rose"], "inconclusive": PALETTE["amber"]}
RES_LABEL = {"supported_within_tested_environment": "Supported (tested env.)", "weakened_by_available_evidence": "Weakened", "inconclusive": "Inconclusive"}


def evidence_graph_3d(inv: dict):
    """Rotatable 3D graph: change units (upper ring) <-> regressed cases (lower ring). An edge exists only where a
    hypothesis was recorded as explaining that case. Layout/colours are cosmetic; the links come from the recorded report."""
    import plotly.graph_objects as go
    hyps = inv.get("hypotheses", [])
    units = []
    for h in hyps:
        for u in h["change_units"]:
            if u not in units:
                units.append(u)
    cases = list(dict.fromkeys(list(inv.get("regressed_cases", [])) + list(inv.get("residual_cases", []))))
    if not units and not cases:
        return None

    def ring(n, r, z, phase=0.0):
        return [(r * math.cos(phase + 2 * math.pi * i / max(n, 1)), r * math.sin(phase + 2 * math.pi * i / max(n, 1)), z) for i in range(n)]
    up, lo = dict(zip(units, ring(len(units), 1.25, 0.8))), dict(zip(cases, ring(len(cases), 2.0, -0.8, 0.4)))
    best = {}
    order = ["supported_within_tested_environment", "inconclusive", "weakened_by_available_evidence"]
    for h in hyps:
        for u in h["change_units"]:
            if u not in best or order.index(h["result"]) < order.index(best[u]):
                best[u] = h["result"]
    fig = go.Figure()
    for res in order:                                         # edges, one trace per hypothesis result
        xs, ys, zs = [], [], []
        for h in hyps:
            if h["result"] != res:
                continue
            for u in h["change_units"]:
                for c in h["explained_cases"]:
                    if u in up and c in lo:
                        xs += [up[u][0], lo[c][0], None]; ys += [up[u][1], lo[c][1], None]; zs += [up[u][2], lo[c][2], None]
        if xs:
            fig.add_trace(go.Scatter3d(x=xs, y=ys, z=zs, mode="lines", line=dict(color=RES_COLOR[res], width=5), name=f"explains: {RES_LABEL[res]}", hoverinfo="skip", opacity=.85))
    for res in order:
        us = [u for u in units if best.get(u) == res]
        if us:
            fig.add_trace(go.Scatter3d(x=[up[u][0] for u in us], y=[up[u][1] for u in us], z=[up[u][2] for u in us], mode="markers+text",
                                       marker=dict(size=11, color=RES_COLOR[res], line=dict(color="#fff", width=1.5)), text=[u.split(":")[-1][:18] for u in us], textposition="top center",
                                       textfont=dict(size=10, color="#E8EBF8"), name=f"change unit: {RES_LABEL[res]}", hovertext=us, hoverinfo="text"))
    expl = {c for h in hyps if h["result"] == "supported_within_tested_environment" for c in h["explained_cases"]}
    for name, sel, col in (("regressed case, explained", [c for c in cases if c in expl], PALETTE["cyan"]), ("regressed case, unexplained", [c for c in cases if c not in expl], PALETTE["grey"])):
        if sel:
            fig.add_trace(go.Scatter3d(x=[lo[c][0] for c in sel], y=[lo[c][1] for c in sel], z=[lo[c][2] for c in sel], mode="markers+text",
                                       marker=dict(size=7, color=col, symbol="diamond", line=dict(color="#fff", width=1)), text=sel, textposition="bottom center",
                                       textfont=dict(size=9, color="#B9C0DE"), name=name, hovertext=sel, hoverinfo="text"))
    ax = dict(visible=False, showbackground=False)
    frames = [go.Frame(layout=dict(scene_camera=dict(eye=dict(x=1.45 * math.cos(t), y=1.45 * math.sin(t), z=0.55)))) for t in [i * 2 * math.pi / 60 for i in range(60)]]
    fig.frames = frames
    fig.update_layout(scene=dict(xaxis=ax, yaxis=ax, zaxis=ax, camera=dict(eye=dict(x=1.05, y=0.95, z=0.55)), aspectmode="manual", aspectratio=dict(x=1, y=1, z=0.6)),
                      updatemenus=[dict(type="buttons", direction="left", showactive=False, x=0.02, y=0.02, bgcolor="#2A3170", bordercolor="#7C6CFF", font=dict(color="#FFFFFF", size=13), pad=dict(r=8, t=4, b=4, l=8),
                                        buttons=[dict(label="▶ Rotate", method="animate", args=[None, dict(frame=dict(duration=90, redraw=True), fromcurrent=True, transition=dict(duration=0), mode="immediate")]),
                                                 dict(label="⏸ Pause", method="animate", args=[[None], dict(frame=dict(duration=0, redraw=False), mode="immediate", transition=dict(duration=0))])])])
    return style_fig(fig, 520)
