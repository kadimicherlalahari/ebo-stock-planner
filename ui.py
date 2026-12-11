"""Look and feel for the EBO Stock Planner: palette, fonts, drawn icons and HTML cards.
World: a bright, tidy shop shelf. Warm paper canvas, chunky white cards, a candy colour per group."""
import html

# --------------------------------------------------------------------------- palette
CANVAS = '#FFF8F0'      # warm paper
CARD = '#FFFFFF'
INK = '#22223B'         # deep ink (plum-navy)
INK2 = '#5A5A72'        # secondary ink, 6.4:1 on canvas
LINE = '#F0E6DA'        # hairlines on the warm canvas
ACCENT = '#E8492B'      # tomato: controls, cap line, highlights
ACCENT_INK = '#B8361C'  # accent as text (4.9:1 on white)
GOOD, GOOD_BG = '#1F7A4D', '#DDF5E8'
WARN, WARN_BG = '#9A4A00', '#FFE9CC'

GROUP_COLORS = {   # hue = family, lightness = wear type; same on every chart
    'Men Upper Wear': '#3451C7', 'Men Bottom Wear': '#6C8CF5', 'Men Innerwear': '#AFC0FF',
    'Women Upper Wear': '#C2255C', 'Women Bottom Wear': '#F06595', 'Women Innerwear': '#FBB4CF',
    'Kids Upper Wear': '#0B8A6B', 'Kids Bottom Wear': '#4FD1A8',
    'Briefs': '#7950F2', 'Caps': '#F2A900', 'Accessories': '#8A8FA3'}
MOVE_COLORS = {'Fast': '#1E2A78', 'Medium': '#5C7CFA', 'Slow': '#BAC8FF', 'Not selling': '#E9E4DD'}
DIR_COLORS = {'Growing': '#2F9E6B', 'Flat': '#B9B4AC', 'Declining': '#F0803C', 'Stopped selling': '#C92A2A',
              'New (under 6 months)': '#74C0FC'}
FONT_BODY = "'Nunito Sans', 'Segoe UI', sans-serif"
FONT_DISPLAY = "'Bricolage Grotesque', 'Nunito Sans', sans-serif"

# --------------------------------------------------------------------------- drawn icons (24px grid, 1.8 stroke)
_P = {
    'tee': '<path d="M8.5 3.5 3.5 6.5l2 4 2-1v11h9v-11l2 1 2-4-5-3c-.6 1.5-1.9 2.4-3.5 2.4S9.1 5 8.5 3.5z"/>',
    'pants': '<path d="M7 3.5h10l1.2 17h-4.4L12 10l-1.8 10.5H5.8z"/><path d="M7 6.5h10"/>',
    'shorts': '<path d="M5.5 5.5h13l1 10h-5.2L12 10.5l-2.3 5H4.5z"/><path d="M5.5 8h13"/>',
    'vest': '<path d="M8.5 3.5v2.5c0 2-2.5 3-2.5 5.5v9h12v-9c0-2.5-2.5-3.5-2.5-5.5V3.5"/><path d="M8.5 6c1.2 2.2 5.8 2.2 7 0"/>',
    'brief': '<path d="M4 7.5h16l-1 4c-3 .8-5 3-6 6.5h-2c-1-3.5-3-5.7-6-6.5z"/><path d="M4.4 9.5h15.2"/>',
    'cap': '<path d="M5 15.5c0-5 3.1-8.5 7-8.5s7 3.5 7 8.5z"/><path d="M12 15.5h9"/><path d="M12 7V5.5"/>',
    'sock': '<path d="M9 3.5h6v8.5l3 4c1.4 2.2.2 5-2.6 5-1.4 0-2.4-.6-3.3-1.8L8 13.5z"/><path d="M9 6.5h6"/>',
    'shelf': '<path d="M3.5 5.5h17M3.5 12h17M3.5 18.5h17"/><path d="M6.5 5.5v4M10 5.5v4M14.5 12v4M18 12v4M8 18.5v-3"/>',
    'box': '<path d="M3.5 7.5 12 3.5l8.5 4v9L12 20.5l-8.5-4z"/><path d="M3.5 7.5 12 11.5l8.5-4M12 11.5v9"/>',
    'calendar': '<rect x="3.5" y="5" width="17" height="15.5" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    'trend': '<path d="M3.5 17.5 9 12l4 3.5 7.5-8"/><path d="M15.5 7.5h5v5"/>',
    'target': '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1"/>',
    'layers': '<path d="M12 3.5 20.5 8 12 12.5 3.5 8z"/><path d="m3.5 12 8.5 4.5 8.5-4.5M3.5 16l8.5 4.5 8.5-4.5"/>',
    'badge': '<path d="M12 3.2 14.2 5l2.8-.3.9 2.7 2.4 1.5-.9 2.7.9 2.7-2.4 1.5-.9 2.7-2.8-.3L12 20.8 9.8 19l-2.8.3-.9-2.7-2.4-1.5.9-2.7-.9-2.7 2.4-1.5.9-2.7 2.8.3z"/><path d="m8.8 12 2.2 2.2 4.2-4.4"/>',
    'alert': '<path d="M12 4 21 19.5H3z"/><path d="M12 10v4.5M12 17.2v.3"/>',
    'ruler': '<path d="M3.5 15.5 15.5 3.5l5 5-12 12z"/><path d="m7 12 2 2M10 9l2 2M13 6l2 2"/>',
    'star': '<path d="m12 3.5 2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9l-5.2 2.8 1-5.9L3.5 9.7l5.9-.8z"/>',
    'hanger': '<path d="M12 7.5a2 2 0 1 1 2-2c0 1.2-2 1.6-2 3.2L3.5 15a1.2 1.2 0 0 0 .7 2.2h15.6a1.2 1.2 0 0 0 .7-2.2L12 8.7"/>',
    'check': '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    'upload': '<path d="M12 15.5v-11M7.5 9 12 4.5 16.5 9"/><path d="M4.5 15.5v3a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-3"/>',
    'sliders': '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
    'map': '<path d="M3.5 6.5 9 4l6 2.5 5.5-2.5v13.5L15 20l-6-2.5-5.5 2.5z"/><path d="M9 4v13.5M15 6.5V20"/>',
}
GROUP_ICON = {'Men Upper Wear': 'tee', 'Women Upper Wear': 'tee', 'Kids Upper Wear': 'tee',
              'Men Bottom Wear': 'pants', 'Women Bottom Wear': 'pants', 'Kids Bottom Wear': 'shorts',
              'Men Innerwear': 'vest', 'Women Innerwear': 'vest', 'Briefs': 'brief', 'Caps': 'cap',
              'Accessories': 'sock'}


def icon(name, size=22, color='currentColor', stroke=1.8):
    return (f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_P[name]}</svg>')


def esc(s):
    return html.escape(str(s))


# --------------------------------------------------------------------------- CSS
CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700;12..96,800&family=Nunito+Sans:opsz,wght@6..12,400;6..12,600;6..12,700;6..12,800&display=swap');
html, body, .stApp, .stMarkdown, p, li, label, input, textarea, select, button {{
  font-family: {FONT_BODY};
}}
[data-testid="stIconMaterial"], .material-symbols-rounded {{ font-family: 'Material Symbols Rounded' !important; }}
.stApp {{ background: {CANVAS}; color: {INK}; }}
.block-container {{ padding-top: 1.4rem; max-width: 1440px; }}
h1, h2, h3, .disp {{ font-family: {FONT_DISPLAY} !important; color: {INK}; letter-spacing: -0.02em; }}
h3 {{ margin-top: 1.6rem !important; margin-bottom: .35rem !important; font-weight: 700 !important; }}
::selection {{ background: #FFD3C7; color: {INK}; }}
* {{ scrollbar-color: #E7D9C9 transparent; }}
*:focus-visible {{ outline: 2px solid {ACCENT} !important; outline-offset: 2px; }}
[data-testid="stSidebar"] {{ background: #FFF1E2; border-right: 1px solid {LINE}; }}
[data-testid="stSidebar"] [data-testid="stExpander"] details {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 14px; }}
[data-testid="stExpander"] summary p {{ font-weight: 700; }}
.stCaption, [data-testid="stCaptionContainer"] {{ color: {INK2} !important; }}

/* charts and tables sit on chunky white cards */
[data-testid="stPlotlyChart"], [data-testid="stDataFrame"], [data-testid="stTable"] {{
  background: {CARD}; border-radius: 18px; padding: 10px 12px 6px;
  box-shadow: 0 1px 2px rgba(34,34,59,.06), 0 6px 18px -6px rgba(34,34,59,.12);
  border: 1px solid {LINE};
}}
[data-testid="stDataFrame"] {{ padding: 6px; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 6px; }}
.stTabs [data-baseweb="tab"] {{ background: #FFFFFF; border-radius: 999px; padding: 6px 14px; border: 1px solid {LINE}; }}
.stTabs [aria-selected="true"] {{ background: {INK}; color: #FFFFFF; }}
.stTabs [aria-selected="true"] p {{ color: #FFFFFF; }}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display: none; }}
.stDownloadButton button, .stButton button {{ border-radius: 999px; font-weight: 700; padding: .5rem 1.2rem; }}

/* header */
.hero {{ display: flex; align-items: flex-end; justify-content: space-between; gap: 24px; flex-wrap: wrap; margin: .2rem 0 1.1rem; }}
.hero h1 {{ font-size: clamp(2.2rem, 4vw, 3.4rem); font-weight: 800; line-height: 1.02; margin: 0; padding: 0; }}
.hero p.lede {{ font-size: 1.12rem; color: {INK2}; margin: .55rem 0 0; max-width: 62ch; text-wrap: pretty; }}
.hero p.lede b {{ color: {INK}; }}
.hero .meta {{ font-size: .85rem; color: {INK2}; margin-top: .45rem; }}
.ready {{ display: inline-flex; align-items: center; gap: 10px; background: {INK}; color: #FFFFFF; border-radius: 999px;
  padding: 10px 18px 10px 12px; font-weight: 800; font-family: {FONT_DISPLAY}; font-size: 1.02rem;
  box-shadow: 0 8px 20px -8px rgba(34,34,59,.55); }}
.ready .ic {{ background: #FFD43B; color: {INK}; border-radius: 999px; padding: 4px; }}
.ready small {{ font-family: {FONT_BODY}; font-weight: 600; opacity: .8; font-size: .8rem; margin-left: 2px; }}
.ready.todo {{ background: #FFFFFF; color: {INK}; border: 1.5px dashed #E2C9B0; box-shadow: none; }}
.ready.todo .ic {{ background: {WARN_BG}; color: {WARN}; }}
@media (prefers-reduced-motion: no-preference) {{
  .ready:not(.todo) {{ animation: pop .6s cubic-bezier(.16, 1, .3, 1); }}
  .ready:not(.todo) .ic {{ animation: spin .9s cubic-bezier(.16, 1, .3, 1); }}
  @keyframes pop {{ from {{ transform: scale(.94); }} to {{ transform: none; }} }}
  @keyframes spin {{ from {{ transform: rotate(-90deg) scale(.7); }} to {{ transform: none; }} }}
}}

/* KPI tiles */
.kpis {{ display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 14px; margin: .4rem 0 .4rem; }}
@media (max-width: 1100px) {{ .kpis {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
.kpi {{ background: {CARD}; border-radius: 18px; padding: 14px 16px 14px; border: 1px solid {LINE};
  box-shadow: 0 1px 2px rgba(34,34,59,.05), 0 6px 16px -8px rgba(34,34,59,.14); position: relative; min-height: 118px; }}
.kpi .top {{ display: flex; align-items: center; gap: 10px; }}
.kpi .blob {{ width: 36px; height: 36px; border-radius: 12px; display: grid; place-items: center; flex: none; }}
.kpi .lbl {{ font-size: .84rem; font-weight: 700; color: {INK2}; line-height: 1.2; }}
.kpi .val {{ font-family: {FONT_DISPLAY}; font-weight: 800; font-size: 1.75rem; color: {INK}; margin-top: 8px;
  font-variant-numeric: tabular-nums; letter-spacing: -0.02em; line-height: 1.05; }}
.kpi .val small {{ font-size: .95rem; font-weight: 700; color: {INK2}; letter-spacing: 0; }}
.kpi .sub {{ font-size: .8rem; color: {INK2}; margin-top: 6px; line-height: 1.35; }}
.pill {{ display: inline-flex; align-items: center; gap: 4px; border-radius: 999px; padding: 2px 9px 2px 6px;
  font-size: .76rem; font-weight: 800; margin-top: 7px; }}
.pill.good {{ background: {GOOD_BG}; color: {GOOD}; }}
.pill.warn {{ background: {WARN_BG}; color: {WARN}; }}
.pill.info {{ background: #EEF0FB; color: #3A4380; }}

/* group shelf */
.shelf {{ display: flex; flex-wrap: wrap; gap: 10px; margin: .3rem 0 .8rem; }}
.chip {{ display: flex; align-items: center; gap: 10px; background: {CARD}; border: 1px solid {LINE}; border-radius: 16px;
  padding: 8px 14px 8px 8px; box-shadow: 0 4px 12px -8px rgba(34,34,59,.25); }}
.chip .blob {{ width: 38px; height: 38px; border-radius: 12px; display: grid; place-items: center; }}
.chip b {{ font-family: {FONT_DISPLAY}; font-size: 1.15rem; color: {INK}; font-variant-numeric: tabular-nums; }}
.chip span {{ display: block; font-size: .76rem; color: {INK2}; font-weight: 700; line-height: 1.15; }}

/* friendly panels: welcome, no-plan */
.panel {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 24px; padding: 28px 30px;
  box-shadow: 0 10px 30px -14px rgba(34,34,59,.25); display: flex; gap: 28px; align-items: center; flex-wrap: wrap; }}
.panel h2 {{ margin: 0 0 .4rem; font-size: 1.9rem; font-weight: 800; }}
.panel p {{ color: {INK2}; font-size: 1.02rem; max-width: 60ch; margin: .2rem 0; }}
.steps {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-top: 18px; }}
@media (max-width: 900px) {{ .steps {{ grid-template-columns: 1fr; }} }}
.step {{ background: {CANVAS}; border-radius: 16px; padding: 14px 16px; border: 1px solid {LINE}; }}
.step b {{ display: block; font-family: {FONT_DISPLAY}; font-size: 1.05rem; margin: 8px 0 2px; color: {INK}; }}
.step span {{ font-size: .9rem; color: {INK2}; }}
.brand {{ display: flex; align-items: center; gap: 10px; font-family: {FONT_DISPLAY}; font-weight: 800; font-size: 1.15rem; color: {INK}; margin: .2rem 0 .6rem; white-space: nowrap; }}
.brand .blob {{ width: 38px; height: 38px; border-radius: 12px; background: {ACCENT}; display: grid; place-items: center; }}
</style>
"""


def tint(hex_color, a):
    h = hex_color.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f'rgba({r},{g},{b},{a})'


def kpi(icon_name, color, label, value, sub='', pill=None, title=''):
    """One KPI tile. pill = (kind, text) with kind in good / warn / info."""
    p = ''
    if pill:
        kind, text = pill
        p = f'<div class="pill {kind}">{icon("check" if kind == "good" else "alert" if kind == "warn" else "ruler", 13, stroke=2.4)}{esc(text)}</div>'
    s = f'<div class="sub">{sub}</div>' if sub else ''
    return (f'<div class="kpi" title="{esc(title)}"><div class="top"><div class="blob" style="background:{tint(color, .14)}">'
            f'{icon(icon_name, 20, color)}</div><div class="lbl">{esc(label)}</div></div>'
            f'<div class="val">{value}</div>{p}{s}</div>')


def ink_of(hex_color):
    """A legible stroke for a fill colour: light fills are mixed toward the ink."""
    h = hex_color.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    if 0.299 * r + 0.587 * g + 0.114 * b < 150:
        return hex_color
    k = 0.45
    ir, ig, ib = 0x22, 0x22, 0x3B
    return '#%02x%02x%02x' % (round(r * (1 - k) + ir * k), round(g * (1 - k) + ig * k), round(b * (1 - k) + ib * k))


def group_chip(group, carried, slots):
    c = GROUP_COLORS.get(group, '#8A8FA3')
    return (f'<div class="chip" title="{esc(group)}: {carried} carried of {slots} slots"><div class="blob" style="background:{tint(c, .22)}">'
            f'{icon(GROUP_ICON.get(group, "box"), 22, ink_of(c))}</div><div><b>{carried:,}</b><span>{esc(group)}</span></div></div>')


def rack_illustration():
    """A small clothes rack drawn in the group colours, for the welcome panel."""
    cols = ['#3451C7', '#F06595', '#4FD1A8', '#F2A900', '#7950F2', '#6C8CF5']
    tees = ''.join(
        f'<g transform="translate({22 + i * 36},42)"><path d="M18 -12v10" stroke="{INK}" stroke-width="2" stroke-linecap="round"/>'
        f'<path d="M11 0 2 4 5 11l4-2v26h18V9l4 2 3-7-9-4c-1 3-3 4.5-7 4.5S12 3 11 0z" fill="{c}" stroke="{INK}" stroke-width="1.6" stroke-linejoin="round"/></g>'
        for i, c in enumerate(cols))
    return (f'<svg width="260" height="150" viewBox="0 0 260 150" aria-hidden="true">'
            f'<rect x="8" y="138" width="244" height="6" rx="3" fill="{LINE}"/>'
            f'<path d="M20 138V30h220v108" fill="none" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
            f'<path d="M14 30h232" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>{tees}</svg>')
