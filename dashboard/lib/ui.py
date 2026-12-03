"""Fungsi tampilan bersama."""
from __future__ import annotations
 
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
 
from . import config
 
 
def rp(x, d: int = 0) -> str:
    """Format Rupiah gaya Indonesia: Rp 1.234.567."""
    if x is None or pd.isna(x):
        return "-"
    return "Rp " + f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
 
 
def num(x, d: int = 1) -> str:
    if x is None or pd.isna(x):
        return "-"
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
 
 
def pct(x, d: int = 1, sign: bool = True) -> str:
    if x is None or pd.isna(x):
        return "-"
    return f"{x:+.{d}f}%".replace(".", ",") if sign else f"{x:.{d}f}%".replace(".", ",")
 
 
CSS_BASE = """
<style>
:root { color-scheme: var(--scheme); }
html, body, [class*="css"], .stApp { font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; }
.stApp { background: var(--bg); color: var(--fg); }
.stApp p, .stApp label, .stApp span, .stApp li, .stApp td, .stApp th { color: inherit; }
[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="popover"] li, [data-baseweb="menu"] { background-color: var(--card) !important; color: var(--fg) !important; }
button[kind], [data-testid="stFileUploaderDropzone"] { background: var(--card); color: var(--fg); border-color: var(--line); }
.block-container, [data-testid="stMainBlockContainer"] { max-width: min(1680px, 96vw) !important; width: 100% !important; padding: 4.1rem clamp(0.75rem, 2.5vw, 2.5rem) 0.8rem !important; margin: 0 auto !important; }
@media (min-width: 900px) { nav[data-testid="stTopNav"] { position: absolute !important; left: 50% !important; transform: translateX(-50%) !important; width: min(960px, 70vw) !important; display: flex !important; justify-content: center !important; } nav[data-testid="stTopNav"] .rc-overflow-item { flex: 0 0 auto; } }
nav[data-testid="stTopNav"] > * { flex: 0 0 auto; }
[data-testid="stToolbar"] > div { justify-content: center !important; }
@media (max-width: 900px) { [data-testid="stMetricValue"] { font-size: 1.2rem; } }
@media (min-width: 900px) { [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] { display: none; } }
footer, #MainMenu, [data-testid="stDeployButton"], [data-testid="stAppDeployButton"] { display: none !important; }
header[data-testid="stHeader"] { background: var(--card); border-bottom: 1px solid var(--line); }
h1 { font-size: 1.3rem !important; font-weight: 650 !important; letter-spacing: -0.01em; color: var(--fg); padding: 0 !important; margin: 0 !important; }
h2, h3 { font-weight: 600 !important; color: var(--fg); letter-spacing: -0.005em; }
h3 { font-size: 1rem !important; margin-top: 0.6rem; padding: 0.2rem 0 !important; }
[data-testid="stMetric"] { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 8px 14px; }
[data-testid="stMetricLabel"] p { font-size: 0.78rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
[data-testid="stMetricValue"] { font-size: 1.3rem; font-weight: 650; color: var(--fg); }
[data-testid="stVerticalBlockBorderWrapper"] { background: var(--card); border-radius: 10px; }
[data-testid="stPlotlyChart"] { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 6px; }
[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 10px; }
.stCaption, [data-testid="stCaptionContainer"] { color: var(--muted); }
.page-sub { color: var(--muted); margin: 0 0 0.5rem 0; font-size: 0.85rem; }
.filter-label { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); margin-bottom: 2px; }
[data-testid="stVerticalBlock"] { gap: 0.55rem; }
[data-testid="stCaptionContainer"] p, .stCaption p { font-size: 0.76rem; margin: 0; }
button[data-baseweb="tab"] { padding: 0.35rem 0.9rem; }
[data-baseweb="tab-list"] { gap: 0.25rem; }
a[data-testid="stTopNavLink"], a[data-testid="stTopNavLink"] span { color: var(--fg) !important; }
button[data-baseweb="tab"], button[data-baseweb="tab"] p, [data-testid="stSegmentedControl"] button, [data-testid="stSegmentedControl"] p { color: var(--fg) !important; }
[data-testid="stSegmentedControl"] button { background: var(--card) !important; border-color: var(--line) !important; }
[data-baseweb="input"] input, [data-baseweb="base-input"], [data-baseweb="base-input"] input { background-color: var(--card) !important; color: var(--fg) !important; -webkit-text-fill-color: var(--fg) !important; }
[data-testid="stDateInputField"], [data-testid="stDateInputField"] input, [data-testid="stDateInput"] div[data-baseweb] { background: var(--card) !important; color: var(--fg) !important; -webkit-text-fill-color: var(--fg) !important; }
button[data-testid^="stBaseButton-segmented"], button[data-testid^="stBaseButton-segmented"] p { background: var(--card) !important; color: var(--fg) !important; }
button[data-testid="stBaseButton-segmented_controlActive"], button[data-testid="stBaseButton-segmented_controlActive"] p { color: #dc2626 !important; }
[data-baseweb="tab-list"] button[aria-selected="false"] * { color: var(--muted) !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] > div, [data-testid="stMultiSelect"] [data-baseweb="select"] > div { background: var(--card) !important; border-color: var(--line) !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] *, [data-testid="stMultiSelect"] [data-baseweb="select"] input { color: var(--fg) !important; }
[data-testid="stSegmentedControl"] [role="radiogroup"], [data-testid="stSegmentedControl"] [role="radiogroup"] > * { background: var(--card) !important; }
button[role="tab"][aria-selected="false"], button[role="tab"][aria-selected="false"] * { color: var(--muted) !important; }
[data-testid="stTab"][aria-selected="false"], [data-testid="stTab"][aria-selected="false"] * { color: var(--muted) !important; }
[data-testid="stTab"][aria-selected="true"] * { color: #dc2626 !important; }
[data-testid="stSelectbox"] div, [data-testid="stMultiSelect"] div { background-color: var(--card); color: var(--fg); }
[data-testid="stSelectbox"] input, [data-testid="stMultiSelect"] input { background-color: var(--card) !important; color: var(--fg) !important; -webkit-text-fill-color: var(--fg) !important; }
[data-baseweb="popover"] *, [data-baseweb="menu"] * { background-color: var(--card); color: var(--fg); }
[data-baseweb="popover"] li:hover, [data-baseweb="popover"] li[aria-selected="true"] { background-color: var(--line) !important; }
[data-testid="stButtonGroup"] button { background: var(--card) !important; color: var(--muted) !important; border: 1px solid var(--line) !important; }
[data-testid="stButtonGroup"] button *, [data-testid="stButtonGroup"] button svg { color: inherit !important; fill: currentColor; }
[data-testid="stButtonGroup"] button[aria-checked="true"] { background: #dc2626 !important; color: #ffffff !important; border-color: #dc2626 !important; box-shadow: 0 0 0 2px rgba(220,38,38,.35); }
[data-testid="stSelectboxVirtualDropdown"], [data-testid="stSelectboxVirtualDropdown"] [role="option"], [data-testid="stSelectboxVirtualDropdown"] [role="listbox"] { background-color: var(--card) !important; color: var(--fg) !important; border-color: var(--line); }
[data-testid="stSelectboxVirtualDropdown"] [role="option"] * { color: var(--fg) !important; }
[data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover, [data-testid="stSelectboxVirtualDropdown"] [role="option"][aria-selected="true"], [data-testid="stSelectboxVirtualDropdown"] [data-item-hl] { background-color: var(--line) !important; }
a[data-testid="stTopNavLink"] { opacity: 0.7; transition: opacity .15s ease; }
a[data-testid="stTopNavLink"]:hover, a[data-testid="stTopNavLink"][aria-current="page"] { opacity: 1; }
[data-testid="stPlotlyChart"] { cursor: zoom-in; }
[data-testid="stMainBlockContainer"] [data-testid="stPlotlyChart"] { height: clamp(380px, calc(100vh - 360px), 640px) !important; }
[data-testid="stMainBlockContainer"] [data-testid="stElementContainer"][class*="st-key-"] { height: auto !important; flex: 0 0 auto !important; }
[data-testid="stMainBlockContainer"] [data-testid="stElementContainer"][class*="st-key-"] > [data-testid="stFullScreenFrame"] { height: auto !important; }
[data-testid="stMainBlockContainer"] [data-testid="stPlotlyChart"] > div, [data-testid="stMainBlockContainer"] .js-plotly-plot, [data-testid="stMainBlockContainer"] .plot-container { height: 100% !important; }
</style>
"""
 
 
 
THEMES = {
    "Terang": dict(bg="#f8fafc", card="#ffffff", line="#e2e8f0", fg="#0f172a", muted="#64748b", scheme="light",
                   grid="#eef2f7", plotly="plotly_white", font="#334155",
                   colors={"actual": "#1e293b", "backtest": "#2563eb", "forecast": "#dc2626", "accent": "#0f766e", "muted": "#cbd5e1"}),
    "Gelap": dict(bg="#0b1220", card="#111a2e", line="#26334d", fg="#e2e8f0", muted="#94a3b8", scheme="dark",
                  grid="#1f2a44", plotly="plotly_dark", font="#cbd5e1",
                  colors={"actual": "#e2e8f0", "backtest": "#60a5fa", "forecast": "#f87171", "accent": "#2dd4bf", "muted": "#475569"}),
}
 
 
def theme() -> dict:
    return THEMES.get(st.session_state.get("tema", "Terang"), THEMES["Terang"])
 
 
def theme_selector() -> None:
    """Pemilih tema terang/gelap di bagian atas halaman (kanan)."""
    if "tema" not in st.session_state:
        st.session_state["tema"] = "Terang"
    _, c = st.columns([6, 1.4])
    with c:
        st.segmented_control("Tampilan", list(THEMES), key="tema", label_visibility="collapsed",
                             format_func=lambda x: {"Terang": ":material/light_mode:", "Gelap": ":material/dark_mode:"}[x])
        if st.session_state.get("tema") is None:
            st.session_state["tema"] = "Terang"
 
 
def inject_css() -> None:
    t = theme()
    config.COLORS.update(t["colors"])
    root = ":root{" + "".join(f"--{k}:{t[k]};" for k in ("bg", "card", "line", "fg", "muted", "scheme")) + "}"
    st.markdown(CSS_BASE.replace("<style>", "<style>\n" + root, 1), unsafe_allow_html=True)
 
 
CHART_H = 340          # tinggi diagram standar (muat satu layar bersama KPI dan tab)
CHART_H_WIDE = 400
 
 
def _style(fig: go.Figure, height: int | None) -> go.Figure:
    fig.update_layout(template=theme()["plotly"], margin=dict(l=12, r=12, t=30, b=12),
                      font=dict(family="Segoe UI, Helvetica Neue, Arial, sans-serif", size=12, color=theme()["font"]),
                      paper_bgcolor=theme()["card"], plot_bgcolor=theme()["card"],
                      legend=dict(font=dict(color=theme()["font"]), orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0))
    fig.update_layout(separators=",.")             # format Indonesia: 1.234,5
    fig.update_layout(autosize=True, height=None)   # tinggi diatur CSS (menyesuaikan tinggi layar)
    fig.update_xaxes(showgrid=False, linecolor=theme()["line"])
    fig.update_yaxes(gridcolor=theme()["grid"], zeroline=False)
    return fig
 
 
@st.dialog("Diagram", width="large")
def _enlarge(fig: go.Figure, title: str) -> None:
    big = go.Figure(fig)
    big.update_layout(height=640, title=dict(text=title, x=0) if title else None, margin=dict(l=12, r=12, t=50 if title else 30, b=12))
    try:
        st.plotly_chart(big, width="stretch")
    except TypeError:
        st.plotly_chart(big, use_container_width=True)
 
 
def show_plot(fig: go.Figure, key: str | None = None, height: int | None = None, title: str = "", chart_title: str = "") -> None:
    """Diagram ringkas. Klik pada diagram untuk membuka versi besar.
    chart_title: judul yang digambar di dalam diagram (ikut tersimpan bila diagram diunduh sebagai gambar)."""
    _style(fig, height or CHART_H)
    if chart_title:
        fig.update_layout(title=dict(text=chart_title, x=0, xanchor="left", y=0.97, yanchor="top", yref="container", font=dict(size=14, color=theme()["fg"])),
                          margin=dict(l=12, r=12, t=100, b=12))
    state_key = f"zoom_{key}"
    if any(t.type in ("heatmap", "box") for t in fig.data): # type: ignore
        try:
            st.plotly_chart(fig, width="stretch", key=key)
        except TypeError:
            st.plotly_chart(fig, use_container_width=True, key=key)
        if st.button("Perbesar diagram", key=f"zb_{key}", type="tertiary", icon=":material/zoom_in:"):
            _enlarge(fig, title)
        return
    try:
        ev = st.plotly_chart(fig, width="stretch", key=key, on_select="rerun", selection_mode="points")
        pts = ev.selection.points if ev is not None else []
    except TypeError:                       # Streamlit lama: tanpa klik
        try:
            st.plotly_chart(fig, width="stretch", key=key)
        except TypeError:
            st.plotly_chart(fig, use_container_width=True, key=key)
        return
    sig = repr([(p.get("curve_number"), p.get("point_index", p.get("point_number"))) for p in pts]) if pts else None
    if sig is None:
        st.session_state[state_key] = None
    elif st.session_state.get(state_key) != sig:
        st.session_state[state_key] = sig
        _enlarge(fig, title)
 
 
def _fmt_cell(v) -> str:
    import html
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int,)) or (isinstance(v, float) and float(v).is_integer() and abs(v) >= 1000):
        return f"{int(v):,}".replace(",", ".")
    if isinstance(v, float):
        return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return html.escape(str(v))
 
 
def show_df(df: pd.DataFrame, **kw) -> None:
    """Tampilkan tabel. Tema Terang: st.dataframe. Tema Gelap: tabel HTML berwarna tema,
    karena st.dataframe digambar di canvas dan selalu mengikuti tema terang pada config.toml."""
    if theme()["scheme"] == "dark":
        h = kw.get("height")
        h = int(h) if isinstance(h, (int, float)) else 420
        num = {c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])}
        head = "".join(f'<th style="text-align:{"right" if c in num else "left"}">{c}</th>' for c in df.columns)
        body = "".join(
            "<tr>" + "".join(f'<td style="text-align:{"right" if c in num else "left"}">{_fmt_cell(v)}</td>'
                             for c, v in zip(df.columns, row)) + "</tr>"
            for row in df.itertuples(index=False, name=None))
        css = ("<style>.dkt{max-height:%dpx;overflow:auto;border:1px solid var(--line);border-radius:10px;background:var(--card);margin-bottom:.6rem}"
               ".dkt table{border-collapse:collapse;width:100%%;font-size:.88rem;color:var(--fg)}"
               ".dkt th{position:sticky;top:0;background:var(--card);color:var(--muted);font-weight:600;padding:8px 12px;border-bottom:1px solid var(--line)}"
               ".dkt td{padding:8px 12px;border-bottom:1px solid var(--line)}"
               ".dkt tr:last-child td{border-bottom:none}</style>") % h
        st.markdown(css + f'<div class="dkt"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>',
                    unsafe_allow_html=True)
        return
    try:
        st.dataframe(df, width="stretch", hide_index=True, **kw)
    except TypeError:
        st.dataframe(df, use_container_width=True, hide_index=True, **kw)
 
 
def need(df, name: str, hint: str = "Jalankan 03_Analisis.ipynb sampai selesai, lalu pastikan berkas hasilnya berada di folder keluaran (CAFE_OUT_DIR).") -> bool:
    """Tampilkan pesan ramah jika data belum tersedia. True bila data ada."""
    if df is None or (hasattr(df, "empty") and df.empty):
        st.warning(f"Data **{name}** belum tersedia. {hint}")
        return False
    return True
 
 
def page_header(title: str, subtitle: str = "") -> None:
    st.title(title)
    if subtitle:
        st.markdown(f'<div class="page-sub">{subtitle}</div>', unsafe_allow_html=True)
 
 
def filter_bar(n: int, weights: list[float] | None = None):
    """Baris filter di bagian atas halaman; mengembalikan kolom-kolomnya."""
    box = st.container(border=True)
    return box.columns(weights or [1] * n)
 
 
def footer() -> None:
    st.caption("Klik diagram untuk memperbesar")


def require_db() -> None:
    """Hentikan halaman dengan pesan jelas bila database belum tersedia."""
    if not config.DB_PATH.exists():
        st.error(f"Database tidak ditemukan: `{config.DB_PATH}`. Periksa folder database/ atau atur "
                 "variabel lingkungan CAFE_DB_PATH.")
        st.stop()
 