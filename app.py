"""TechnoSport EBO Stock Planner: upload the EBO master Excel, get one dashboard page per store.
Run:  streamlit run app.py
All planning rules live in pipeline.py."""
import hashlib
import io
import json
import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import pipeline as pp

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_CSV = os.path.join(HERE, 'store_settings.csv')

st.set_page_config(page_title='EBO Stock Planner', layout='wide', page_icon='📦')

# --------------------------------------------------------------------------- look (see ui.py)
import ui  # noqa: E402
from ui import ACCENT, INK, INK2, GROUP_COLORS, MOVE_COLORS, DIR_COLORS  # noqa: E402,F401
GRID = '#F1E9DF'
st.markdown(ui.CSS, unsafe_allow_html=True)


def fmt(x, d=0):
    return '–' if x is None or (isinstance(x, float) and np.isnan(x)) else f'{x:,.{d}f}'


def pct(x, d=0):
    return '–' if x is None or (isinstance(x, float) and np.isnan(x)) else f'{x:.{d}%}'


def style_fig(fig, title, height=380, legend=True):
    fig.update_layout(title=dict(text=title, x=0.01, xanchor='left',
                                 font=dict(size=17, color=INK, family=ui.FONT_DISPLAY, weight=700)),
                      template='plotly_white', height=height, margin=dict(l=10, r=14, t=62, b=12),
                      font=dict(family=ui.FONT_BODY, size=12.5, color=INK2),
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      separators='.,', showlegend=legend,
                      legend=dict(orientation='h', yanchor='top', y=-0.12, x=0, title=None, font=dict(color=INK)),
                      hoverlabel=dict(bgcolor='white', font_color=INK, bordercolor='#E7D9C9',
                                      font=dict(family=ui.FONT_BODY)))
    fig.update_xaxes(gridcolor=GRID, zeroline=False, linecolor='#E7D9C9')
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor='#E7D9C9')
    if fig.layout.xaxis.tickformat is None:      # keep a format the chart already set (%, dates)
        fig.update_xaxes(tickformat=',')
    if fig.layout.yaxis.tickformat is None:
        fig.update_yaxes(tickformat=',')
    fig.update_traces(selector=dict(type='bar'), marker_cornerradius=6)
    return fig


# --------------------------------------------------------------------------- data (cached)
@st.cache_data(show_spinner='Reading the Excel file…', max_entries=2)
def read_excel(key, _data):
    """Read once per file (key = content hash). calamine reads ~430k rows in ~15 s."""
    return pd.read_excel(io.BytesIO(_data) if isinstance(_data, bytes) else _data, engine='calamine')


@st.cache_resource(show_spinner='Preparing groups and style types…', max_entries=2)
def prepared(key, _data):
    return pp.prepare(read_excel(key, _data))


@st.cache_data(show_spinner=False, max_entries=300)
def store_plan(key, store, pjson):
    prep = prepared(key, None)
    try:
        return pp.plan_store(prep, store, json.loads(pjson))
    except pp.NoPlan as e:
        return str(e)


@st.cache_data(show_spinner=False, max_entries=300)
def rule_table(key, store, pjson):
    pl = store_plan(key, store, pjson)
    return pp.compare_rules(pl, json.loads(pjson))


@st.cache_data(show_spinner='Planning every store…', max_entries=10)
def network(key, pjson, sjson):
    prep = prepared(key, None)
    summ, skipped, plans = pp.plan_network(prep, json.loads(pjson), json.loads(sjson))
    skus = pd.concat([pl.skus[pl.skus['Planned units'] > 0].assign(Store=s) for s, pl in plans.items()],
                     ignore_index=True)
    cols = ['Store', 'Rank', 'Group', 'Style Type', 'SKU', 'Style', 'Colour', 'Size', 'Size share', 'Planned units',
            'Last 3M units', 'Prior 6M units']
    return summ, skipped, skus[cols].to_csv(index=False).encode()


@st.cache_data(show_spinner=False, max_entries=50)
def store_excel(key, store, pjson):
    pl = store_plan(key, store, pjson)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='xlsxwriter') as xw:
        info = pl.info
        summary = pd.DataFrame([
            ('Store', store), ('Latest month', info['latest_month']), ('Depth method', info['depth_method']),
            ('Options with sales history', info['n_options']), ('Options selling (last 3 months)', info['n_selling']),
            ('Options eligible', info['n_eligible']), ('Carpet area (sq ft)', round(info['area'] or 0)),
            ('Area source', info['area_source']), ('Option cap', info['option_cap']), ('Options carried', info['carried']),
            ('Forecast units per day', round(info['store_rate'], 1)), ('Planned SKU units', int(info['planned_units'])),
            ('Days on hand', round(info['days_on_hand'], 1)), ('Total ÷ display', round(info['total_to_display'], 2)),
            ('Demand covered', round(info['demand_covered'], 3)), ('Valid options %', round(info['valid_pct'], 3))],
            columns=['Measure', 'Value'])
        summary.to_excel(xw, sheet_name='Summary', index=False)
        oc = [c for c in pl.options.columns if c not in ('oid', 'nsizes', 'Final units')]
        pl.options[oc].to_excel(xw, sheet_name='Options', index=False)
        pl.skus.drop(columns=['OptIdx']).to_excel(xw, sheet_name='SKUs', index=False)
        for name, ws in xw.sheets.items():
            ws.set_column(0, 30, 14)
            ws.freeze_panes(1, 0)
    return buf.getvalue()


def load_settings():
    return pp.load_store_settings(SETTINGS_CSV)


# --------------------------------------------------------------------------- sidebar: file
st.sidebar.markdown(f'<div class="brand"><div class="blob">{ui.icon("hanger", 22, "#FFFFFF")}</div>EBO Stock Planner</div>',
                    unsafe_allow_html=True)
up = st.sidebar.file_uploader('EBO master Excel (.xlsx)', type=['xlsx'])
with st.sidebar.expander('Load from a file path instead', expanded=bool(os.environ.get('EBO_FILE'))):
    path = st.text_input('File path on the computer running the app', value=os.environ.get('EBO_FILE', ''),
                         help='Handy when running locally with a big file.')
data, key = None, None
if up is not None:
    data = up.getvalue()
    key = hashlib.md5(data).hexdigest()
elif path.strip():
    p = os.path.expanduser(path.strip())
    if os.path.exists(p):
        data = p
        key = hashlib.md5(f'{p}|{os.path.getmtime(p)}|{os.path.getsize(p)}'.encode()).hexdigest()
    else:
        st.sidebar.error('No file at that path.')

if data is None:
    st.markdown(f'''<div class="panel"><div style="flex:1 1 420px">
<h2>Let's stock the shelves.</h2>
<p>Drop the EBO master sheet into the sidebar: one row per SKU per store, one column per month.
The planner reads every store and tells you which options to carry, how many units of each size to stock, and why.</p>
<div class="steps">
<div class="step">{ui.icon("upload", 24, ui.ACCENT)}<b>Upload the Excel</b><span>About 15 seconds for the full 47 MB file, then it stays cached.</span></div>
<div class="step">{ui.icon("shelf", 24, "#3451C7")}<b>Pick a store</b><span>Range, depth and size split for that store, with the reason for every option.</span></div>
<div class="step">{ui.icon("sliders", 24, "#0B8A6B")}<b>Tune the rules</b><span>Change days on hand, density or the restock rule in the sidebar; the plan redraws.</span></div>
</div></div><div style="flex:0 0 auto">{ui.rack_illustration()}</div></div>''', unsafe_allow_html=True)
    st.stop()

try:
    prep = prepared(key, data)
except Exception as e:  # bad file
    st.error(f'Could not read the file: {e}')
    st.stop()
months = prep.attrs['months']
all_stores = pp.stores(prep)

page = st.sidebar.radio('Page', ['Store', 'Network'], horizontal=True)
store = st.sidebar.selectbox('Store', all_stores, index=all_stores.index('HSR-EBO') if 'HSR-EBO' in all_stores else 0,
                             disabled=page != 'Store')

# --------------------------------------------------------------------------- sidebar: settings
D = pp.PARAMS
settings = load_settings()
P = {}
with st.sidebar.expander('Range and display', expanded=False):
    P['display_units'] = st.number_input('Display units per option', 1, 50, D['display_units'])
    P['max_display_days'] = st.number_input('Max days to sell display', 10, 720, D['max_display_days'])
    P['store_doh'] = st.number_input('Store target days on hand', 10, 365, D['store_doh'])
    P['total_density'] = st.number_input('Total density (units / sq ft)', 0.5, 20.0, D['total_density'], 0.05)
    P['display_density'] = st.number_input('Display density (units / sq ft)', 0.5, 20.0, D['display_density'], 0.05)
    P['max_options'] = st.number_input('Option cap override (blank = from area)', min_value=1, value=None, step=10)
with st.sidebar.expander('Depth', expanded=False):
    method = st.radio('Method', ['Days', 'Restock'], horizontal=True)
    P['depth_method'] = method.lower()
    P['hero_doh'] = st.number_input('Hero days (company rule = 90)', 1, 365, D['hero_doh'])
    P['smooth_doh'] = st.number_input('Smooth / Intermittent days', 1, 365, D['smooth_doh'])
    P['erratic_doh'] = st.number_input('Erratic / Lumpy / New days', 1, 365, D['erratic_doh'])
with st.sidebar.expander('Restock rule', expanded=False):
    P['review_days'] = st.number_input('Restock days (default for all stores)', 1, 90, D['review_days'])
    P['lead_days'] = st.number_input('Delivery days (default for all stores)', 0, 60, D['lead_days'])
    P['buffer_days'] = st.number_input('Buffer days', 0, 60, D['buffer_days'])
    c1, c2, c3 = st.columns(3)
    P['z_fast'] = c1.number_input('Fast z', 0.0, 4.0, D['z_fast'], 0.01)
    P['z_medium'] = c2.number_input('Medium z', 0.0, 4.0, D['z_medium'], 0.01)
    P['z_slow'] = c3.number_input('Slow z', 0.0, 4.0, D['z_slow'], 0.01)
with st.sidebar.expander('Labels', expanded=False):
    P['fast_share'] = st.slider('Fast = top share of forecast', 0.1, 0.95, D['fast_share'], 0.05)
    P['medium_share'] = st.slider('Fast + Medium = top share', 0.2, 0.99, D['medium_share'], 0.01)
    P['hero_style_share'] = st.slider('Hero = top share of styles', 0.05, 0.9, D['hero_style_share'], 0.05)
with st.sidebar.expander('Group target shares (optional)', expanded=False):
    st.caption('Type a % to override a group\'s sales share when setting slots. Others share the rest by sales.')
    tg = {}
    for g in pp.GROUPS:
        v = st.number_input(f'{g} %', min_value=0.0, max_value=100.0, value=None, step=1.0, key=f'tg_{g}')
        if v is not None:
            tg[g] = v / 100
    P['group_targets'] = tg or None
    if tg and sum(tg.values()) > 1:
        st.warning('Typed shares add up to more than 100%.')

# store facts, persisted in store_settings.csv
if page == 'Store':
    with st.sidebar.expander(f'Store facts: {store}', expanded=False):
        cur = settings.get(store, {})
        clean = lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) or v == '' else float(v)
        area_in = st.number_input('Measured carpet area (sq ft, blank = implied)', min_value=1.0,
                                  value=clean(cur.get('carpet_area')), step=50.0, key=f'area_{store}')
        rd_in = st.number_input('Restock days (blank = default)', min_value=1.0, value=clean(cur.get('review_days')),
                                step=1.0, key=f'rd_{store}')
        ld_in = st.number_input('Delivery days (blank = default)', min_value=0.0, value=clean(cur.get('lead_days')),
                                step=1.0, key=f'ld_{store}')
        new = {'carpet_area': area_in, 'review_days': rd_in, 'lead_days': ld_in}
        if new != {k: clean(cur.get(k)) for k in new}:
            settings[store] = new
            if all(v is None for v in new.values()):
                settings.pop(store, None)
            pp.save_store_settings(SETTINGS_CSV, settings)
            st.caption('Saved to store_settings.csv')
        st.caption('These values are saved per store and used on both pages.')

base_json = json.dumps(P, sort_keys=True, default=str)
settings_json = json.dumps({s: {k: (None if v is None or (isinstance(v, float) and np.isnan(v)) else v)
                                for k, v in d.items()} for s, d in settings.items()}, sort_keys=True)


def params_for(s):
    return json.dumps({**P, **pp.store_overrides(settings, s)}, sort_keys=True, default=str)


# =========================================================================== network page
if page == 'Network':
    st.markdown(f'<div class="hero"><div><h1>Every EBO, side by side</h1><p class="lede">How each store&rsquo;s plan stacks up on range, depth and coverage.</p></div></div>', unsafe_allow_html=True)
    summ, skipped, sku_csv = network(key, base_json, settings_json)
    n = len(summ)
    st.caption(f'{n} stores planned · {len(skipped)} skipped (no sales in the last 3 months) · '
               f'latest month {months[-1]} · depth method {P["depth_method"]}')
    tiles = [ui.kpi('map', '#3451C7', 'Stores planned', fmt(n), f'{len(skipped)} skipped for no recent sales'),
             ui.kpi('shelf', '#7950F2', 'Median options carried', fmt(summ['Options carried'].median()),
                    'Company norm is 400 to 500 options'),
             ui.kpi('box', '#0B8A6B', 'Total planned units', fmt(summ['Planned units'].sum()), 'SKU units across all stores'),
             ui.kpi('calendar', '#C2255C', 'Median days on hand', f"{summ['Days on hand'].median():.1f} <small>days</small>"),
             ui.kpi('target', '#E8492B', 'Median demand covered', pct(summ['Demand covered'].median()))]
    st.markdown('<div class="kpis">' + ''.join(tiles) + '</div>', unsafe_allow_html=True)
    if skipped:
        st.info('No plan for: ' + ', '.join(skipped) + ' (no sales in the last 3 months).')

    metric = st.selectbox('Compare stores on', ['Options carried', 'Planned units', 'Forecast per day', 'Days on hand',
                                                 'Total ÷ display', 'Demand covered', 'Valid-option %'])
    t = summ.sort_values(metric, ascending=True)
    med = t[metric].median()
    is_pct = metric in ('Demand covered', 'Valid-option %')
    nf = ',.0f' if metric in ('Options carried', 'Planned units') else ',.1f'
    top = t.iloc[-1]
    fig = go.Figure(go.Bar(y=t.Store, x=t[metric], orientation='h', marker_color=ACCENT,
                           hovertemplate='%{y}: %{x:,.2f}<extra></extra>' if not is_pct else '%{y}: %{x:.1%}<extra></extra>'))
    fig.add_vline(x=med, line_dash='dot', line_color=INK2)
    fig.add_annotation(x=med, y=1.0, yref='paper', text=f'median {med:.0%}' if is_pct else f'median {med:{nf}}',
                       showarrow=False, yanchor='bottom', font=dict(color=INK2))
    title = (f'{top.Store} is highest on {metric.lower()} at '
             + (f'{top[metric]:.0%}' if is_pct else f'{top[metric]:{nf}}') + '; the median store is at '
             + (f'{med:.0%}' if is_pct else f'{med:{nf}}'))
    style_fig(fig, title, height=max(420, 16 * n + 80), legend=False)
    if is_pct:
        fig.update_xaxes(tickformat='.0%')
    st.plotly_chart(fig)

    st.subheader('One row per store')
    st.dataframe(summ, hide_index=True, width='stretch', column_config={
        'Options carried': st.column_config.NumberColumn(format='localized'),
        'Option cap': st.column_config.NumberColumn(format='localized'),
        'Area (sq ft)': st.column_config.NumberColumn(format='localized'),
        'Planned units': st.column_config.NumberColumn(format='localized'),
        'Forecast per day': st.column_config.NumberColumn(format='%.1f'),
        'Days on hand': st.column_config.NumberColumn(format='%.1f'),
        'Total ÷ display': st.column_config.NumberColumn(format='%.2f×'),
        'Demand covered': st.column_config.NumberColumn(format='percent'),
        'Valid-option %': st.column_config.NumberColumn(format='percent'),
        'Men share': st.column_config.NumberColumn(format='percent'),
        'Women share': st.column_config.NumberColumn(format='percent'),
        'Kids share': st.column_config.NumberColumn(format='percent'),
        'Options with history': st.column_config.NumberColumn(format='localized'),
        'Options selling': st.column_config.NumberColumn(format='localized')})
    c1, c2 = st.columns(2)
    c1.download_button('Download all stores\' SKU plans (CSV, carried SKUs)', sku_csv,
                       file_name=f'ebo_sku_plans_{months[-1].replace(" ", "_")}.csv', mime='text/csv')
    c2.download_button('Download the store table (CSV)', summ.to_csv(index=False).encode(),
                       file_name='ebo_store_summary.csv', mime='text/csv')
    st.stop()

# =========================================================================== store page
pjson = params_for(store)
plan = store_plan(key, store, pjson)
if isinstance(plan, str):
    st.markdown(f'''<div class="hero"><div><h1>{ui.esc(store)}</h1></div></div>
<div class="panel"><div>{ui.icon("calendar", 54, ui.ACCENT, 1.5)}</div><div style="flex:1 1 380px">
<h2>No plan for this store yet</h2>
<p>{ui.esc(store)} sold nothing in the last 3 months ({", ".join(months[-3:])}), so there is no recent demand to plan from.
Pick another store, or come back once the next month of sales is in the file.</p></div></div>''', unsafe_allow_html=True)
    st.stop()

op, sk, rows, info = plan.options, plan.skus, plan.rows, plan.info
Q = json.loads(pjson)
carry = op.Decision == 'Carry'
area_txt = f"{fmt(info['area'])} sq ft {info['area_source']}" if info['area'] else 'option cap typed in'

# shelf-ready: the plan meets every store target the method sets
vp = info['valid_pct']
checks = {'days on hand': info['days_on_hand'] <= Q['store_doh'],
          'total ÷ display': 1.5 <= info['total_to_display'] <= 2.5,
          'valid options': np.isnan(vp) or vp >= 0.75}
off = [k for k, ok in checks.items() if not ok]
if not off:
    badge = (f'<div class="ready">{ui.icon("check", 26, ui.INK, 2.6)}<span style="white-space:nowrap">Shelf-ready</span>'
             f'<small>meets the days, display and size targets</small></div>')
else:
    badge = (f'<div class="ready todo">{ui.icon("alert", 26, ui.WARN, 2.2)}{len(off)} to look at'
             f'<small>{", ".join(off)}</small></div>')
st.markdown(f'''<div class="hero"><div><h1>{ui.esc(store)}</h1>
<p class="lede">Carry <b>{info['carried']:,} options</b> and stock <b>{fmt(info['planned_units'])} units</b>:
about <b>{info['days_on_hand']:.0f} days</b> of sales, covering <b>{info['demand_covered']:.0%}</b> of demand.</p>
<div class="meta">Latest month {months[-1]} · {fmt(info['sku_rows'])} SKU rows · {ui.esc(pp.current_rule(Q))} depth · area {ui.esc(area_txt)}</div>
</div>{badge}</div>''', unsafe_allow_html=True)

# 1. KPI tiles
doh_ok, td_ok = checks['days on hand'], checks['total ÷ display']
tiles = [
    ui.kpi('shelf', '#3451C7', 'Options carried', f"{info['carried']:,} <small>of {info['option_cap']:,} cap</small>",
           f"{info['n_selling']:,} selling · {info['n_eligible']:,} eligible · {info['n_options']:,} with history",
           title=f"Eligible = display of {Q['display_units']} sells within {Q['max_display_days']} days"),
    ui.kpi('box', '#7950F2', 'Planned units', fmt(info['planned_units']),
           f"SKU units after the size split ({fmt(info['option_units'])} before size minimums)"),
    ui.kpi('calendar', '#C2255C', 'Days on hand', f"{info['days_on_hand']:.0f} <small>days</small>",
           pill=('good', f"Under {Q['store_doh']}-day target") if doh_ok else ('warn', f"Over {Q['store_doh']}-day target")),
    ui.kpi('trend', '#0B8A6B', 'Forecast per day', f"{info['store_rate']:,.1f} <small>units</small>",
           f"Last 3 months sold {info['l3_rate']:,.1f} a day; adds season and broken-size correction"),
    ui.kpi('target', '#E8492B', 'Demand covered', pct(info['demand_covered']),
           'Share of store forecast on carried options'),
    ui.kpi('layers', '#3451C7', 'Total ÷ display', f"{info['total_to_display']:.2f}×",
           pill=('good', 'Near the 2× target') if td_ok else ('warn', 'Away from the 2× target'),
           title='Planned units ÷ (carried options × display units)'),
    ui.kpi('badge', '#0B8A6B', 'Valid options', pct(vp),
           f"{info['valid_n']:,} of {info['letter_n']:,} letter-size options hold L, XL and M or 2XL",
           pill=None if np.isnan(vp) else (('good', 'Meets 75% target') if vp >= 0.75 else ('warn', 'Below 75% target'))),
    ui.kpi('alert', '#F2A900', 'Possible broken sizes', fmt(info['broken_carried']),
           f"carried options; {info['broken_all']:,} flagged across all options"),
    ui.kpi('ruler', '#C2255C', 'Carpet area used', f"{fmt(info['area'])} <small>sq ft</small>" if info['area'] else '–',
           pill=('info', info['area_source'].capitalize())),
    ui.kpi('hanger', '#7950F2', 'Display units on floor', fmt(info['display_units_total']),
           f"{info['hero_carried']:,} hero-style options carried"),
]
st.markdown('<div class="kpis">' + ''.join(tiles) + '</div>', unsafe_allow_html=True)

st.subheader('What goes on the shelf')
gc = op[carry].groupby('Group').size()
chips = [ui.group_chip(g, int(gc.get(g, 0)), int(info['slots'].get(g, 0)))
         for g in sorted(info['slots'], key=lambda g: -gc.get(g, 0)) if gc.get(g, 0) > 0]
st.markdown('<div class="shelf">' + ''.join(chips) + '</div>', unsafe_allow_html=True)
st.caption('Options carried per group. Slots follow each group\'s share of forecast.')

# 2. Rule comparison
st.subheader('Depth rules compared on the same range')
rt = rule_table(key, store, pjson)
sel = rt[rt.Selected].iloc[0]
comp = rt.set_index('Rule')
lo = comp['Planned units'].idxmin()
st.caption(f"Selected: **{sel.Rule}** – {fmt(sel['Planned units'])} units, {sel['Days on hand']:.0f} days. "
           f"{lo} needs the fewest units ({fmt(comp.loc[lo, 'Planned units'])}).")
st.dataframe(rt.drop(columns='Selected').style.apply(
    lambda r: ['background-color:#FFE3DA; font-weight:700' if rt.loc[r.name, 'Selected'] else '' for _ in r], axis=1)
    .format({'Options carried': '{:,}', 'Planned units': '{:,}', 'Days on hand': '{:.0f}',
             'Total ÷ display': '{:.1f}×', 'Demand covered': '{:.0%}'}),
    hide_index=True, width='stretch')

# 3. Monthly trend
gm = rows.groupby('Group')[months].sum()
gm = gm.loc[[g for g in pp.GROUPS if g in gm.index]]
tot_m = gm.sum()
last = months[-1]
if len(months) >= 13:
    ly = months[-13]
    ch = tot_m[last] / tot_m[ly] - 1 if tot_m[ly] else np.nan
    trend_title = (f"The store sold {fmt(tot_m[last])} units in {last}, "
                   + (f"{ch:+.0%} on {ly}" if not np.isnan(ch) else f'none in {ly}'))
else:
    trend_title = f"The store sold {fmt(tot_m[last])} units in {last}"
c1, c2 = st.columns([4, 1])
with c2:
    stacked = st.toggle('Stacked area', value=False)
fig = go.Figure()
mdates = pd.to_datetime(months, format='%b %Y')
for g, r in gm.iterrows():
    fig.add_trace(go.Scatter(x=mdates, y=r.values, name=g, mode='lines', line=dict(color=GROUP_COLORS.get(g), width=2),
                             stackgroup='one' if stacked else None,
                             hovertemplate=f'{g}: %{{y:,.0f}} units<extra></extra>'))
fig.update_layout(hovermode='x unified')
fig.update_xaxes(tickformat='%b %Y', dtick='M2', hoverformat='%b %Y')
with c1:
    st.subheader('Monthly sales trend')
style_fig(fig, trend_title, 380)
fig.update_xaxes(tickformat='%b %Y', dtick='M2', hoverformat='%b %Y')
fig.update_layout(legend=dict(orientation='v', yanchor='top', y=1, x=1.01, xanchor='left'))
st.plotly_chart(fig)

# 4. Demand vs plan by group
st.subheader('Demand vs plan by group')
gs = pd.DataFrame({'forecast': op.groupby('Group')['Forecast daily rate'].sum(),
                   'planned': op.groupby('Group')['Planned units'].sum(),
                   'carried': op[carry].groupby('Group').size()}).fillna(0)
gs['slots'] = pd.Series(info['slots'])
gs = gs.fillna(0)
gs['f_share'] = gs.forecast / gs.forecast.sum()
gs['p_share'] = gs.planned / max(gs.planned.sum(), 1)
gs = gs.sort_values('f_share')
big = gs.f_share.idxmax()
fig = go.Figure()
fig.add_trace(go.Bar(y=gs.index, x=gs.f_share, name='Share of forecast', orientation='h', marker_color='#D9D3EA',
                     hovertemplate='%{y}: %{x:.1%} of forecast<extra></extra>'))
fig.add_trace(go.Bar(y=gs.index, x=gs.p_share, name='Share of planned units', orientation='h', marker_color=ACCENT,
                     text=[f'{int(s)} slots · {int(c)} carried' for s, c in zip(gs.slots, gs.carried)],
                     textposition='outside', cliponaxis=False,
                     hovertemplate='%{y}: %{x:.1%} of planned units<extra></extra>'))
fig.update_layout(barmode='group', bargap=0.25, bargroupgap=0.08)
fig.update_xaxes(tickformat='.0%', range=[0, gs[['f_share', 'p_share']].to_numpy().max() * 1.35])
st.plotly_chart(style_fig(fig, f"{big} is {gs.loc[big, 'f_share']:.0%} of demand and gets "
                               f"{int(gs.loc[big, 'slots'])} of {info['option_cap']:,} option slots",
                          max(340, 46 * len(gs) + 80)))

# 5. Style mix
st.subheader('Style mix')
c1, c2 = st.columns([1, 3])
groups_here = [g for g in pp.GROUPS if g in op.Group.unique()]
grp = c1.selectbox('Group', groups_here, key='mix_group')
sm = op[op.Group == grp].groupby(['Style Type', 'Direction'])['Last 3M units'].sum().unstack(fill_value=0)
order = sm.sum(axis=1).sort_values().index
sm = sm.loc[order]
fig = go.Figure()
for dname in [d for d in DIR_COLORS if d in sm.columns]:
    fig.add_trace(go.Bar(y=sm.index, x=sm[dname], name=dname, orientation='h', marker_color=DIR_COLORS[dname],
                         marker_line=dict(color='white', width=1),
                         hovertemplate=f'%{{y}} · {dname}: %{{x:,.0f}} units<extra></extra>'))
fig.update_layout(barmode='stack')
tops = sm.sum(axis=1)
mix_title = (f"{tops.idxmax()} is {tops.max() / max(tops.sum(), 1):.0%} of {grp} units in the last 3 months"
             if tops.sum() > 0 else f'{grp} sold nothing in the last 3 months')
with c2:
    st.plotly_chart(style_fig(fig, mix_title, max(300, 34 * len(sm) + 90)))

# 6. Pareto
st.subheader('Option ranking')
r = op['Forecast daily rate']
cum = r.cumsum() / r.sum()
sell = r > 0
fig = go.Figure()
fig.add_trace(go.Scattergl(x=op.Rank[sell & ~carry], y=cum[sell & ~carry], mode='markers', name='Not carried',
                           marker=dict(color='#D9D3EA', size=5),
                           customdata=op.loc[sell & ~carry, ['Option', 'Group']],
                           hovertemplate='#%{x} %{customdata[0]} (%{customdata[1]})<br>cumulative %{y:.1%}<extra></extra>'))
fig.add_trace(go.Scattergl(x=op.Rank[carry], y=cum[carry], mode='markers', name='Carried',
                           marker=dict(color=ACCENT, size=5), customdata=op.loc[carry, ['Option', 'Group']],
                           hovertemplate='#%{x} %{customdata[0]} (%{customdata[1]})<br>cumulative %{y:.1%}<extra></extra>'))
fig.add_vline(x=info['option_cap'], line_dash='dot', line_color=INK)
fig.add_annotation(x=info['option_cap'], y=0.02, text=f"option cap {info['option_cap']:,}", showarrow=False,
                   xanchor='left', xshift=4, font=dict(color=INK))
fig.update_yaxes(tickformat='.0%', range=[0, 1.03], title='Cumulative share of forecast')
fig.update_xaxes(title='Option rank by forecast', range=[0, int(sell.sum() * 1.05) + 1])
cap_n = info['option_cap']
top_cap = cum.iloc[min(cap_n, len(cum)) - 1] if cap_n > 0 else 0
st.plotly_chart(style_fig(fig, f"The top {cap_n:,} options hold {top_cap:.0%} of demand; the {info['carried']:,} "
                               f"carried (picked per group) hold {info['demand_covered']:.0%}", 380))

# 7. Movement x pattern heatmap
st.subheader('Movement × sales pattern')
c1, c2 = st.columns([1, 3])
scope = c1.radio('Options', ['All options', 'Carried only'], key='hm_scope')
hm_src = op if scope == 'All options' else op[carry]
ucol = 'Last 3M units' if scope == 'All options' else 'Planned units'
cnt = hm_src.groupby(['Movement', 'Sales pattern']).size().unstack().reindex(index=pp.MOVEMENTS, columns=pp.PATTERNS).fillna(0)
uts = hm_src.groupby(['Movement', 'Sales pattern'])[ucol].sum().unstack().reindex(index=pp.MOVEMENTS, columns=pp.PATTERNS).fillna(0)
xs = [p.replace('Too new / too few sales', 'Too new / few') for p in pp.PATTERNS]
text = [[f'{int(cnt.iloc[i, j]):,} options<br>{int(uts.iloc[i, j]):,} units' if cnt.iloc[i, j] else ''
         for j in range(len(xs))] for i in range(len(pp.MOVEMENTS))]
fig = go.Figure(go.Heatmap(z=uts.values, x=xs, y=pp.MOVEMENTS, text=text, texttemplate='%{text}',
                           colorscale=[[0, '#FFF6EE'], [0.5, '#FFB59E'], [1, '#C93A1E']], showscale=False, xgap=2, ygap=2,
                           hoverinfo='skip'))
gx, gy = np.meshgrid(range(len(xs)), range(len(pp.MOVEMENTS)))
fig.add_trace(go.Scatter(x=[xs[i] for i in gx.ravel()], y=[pp.MOVEMENTS[i] for i in gy.ravel()], mode='markers',
                         marker=dict(size=70, symbol='square', color='white', opacity=0.02), showlegend=False,
                         selected=dict(marker=dict(opacity=0.02)), unselected=dict(marker=dict(opacity=0.02)),
                         customdata=cnt.values.ravel(),
                         hovertemplate='%{y} × %{x}: %{customdata:,} options — click to filter the table<extra></extra>'))
fig.update_yaxes(autorange='reversed', showgrid=False)
fig.update_xaxes(showgrid=False)
bi, bj = np.unravel_index(uts.values.argmax(), uts.shape)
hm_title = (f"{pp.MOVEMENTS[bi]} × {pp.PATTERNS[bj]} holds the most units: {int(uts.values[bi, bj]):,} of "
            f"{int(uts.values.sum()):,} " + ('sold in the last 3 months' if scope == 'All options' else 'planned'))
with c2:
    ev = st.plotly_chart(style_fig(fig, hm_title, 330, legend=False),
                         on_select='rerun', selection_mode='points', key=f'hm_{store}_{scope}')
cell = None
try:
    pts = ev.selection.points if ev else []
    if pts:
        cell = (pts[0]['y'], pp.PATTERNS[xs.index(pts[0]['x'])])
except Exception:
    cell = None
with c1:
    st.caption('Shade = units (last 3 months for all options, planned for carried). Click a cell to filter the option table; double-click to clear.')

# 8. Size curve
st.subheader('Size curve')
c1, c2 = st.columns([1, 3])
g2 = c1.selectbox('Group', groups_here, key='sc_group')
sts = sorted(op[op.Group == g2]['Style Type'].unique())
st2 = c1.selectbox('Style type', sts, key=f'sc_st_{g2}')
l6 = rows[months[-6:]].sum(axis=1)
sub = rows[(rows.Group == g2) & (rows['Style Type'] == st2)]
used_fallback = l6[sub.index].sum() == 0
if used_fallback:
    sub = rows[rows.Group == g2]
cv = l6[sub.index].groupby(sub.Size).sum()
cv = cv[cv.index.isin(sub.Size.unique())]
cv = cv.reindex(sorted(cv.index, key=pp.size_key))
share = cv / max(cv.sum(), 1)
colors = [ACCENT if s in ('LAR', 'XLR') else '#FFD3C4' for s in share.index]
fig = go.Figure(go.Bar(x=list(share.index), y=share.values, marker_color=colors,
                       text=[f'{v:.0%}' for v in share.values], textposition='outside', cliponaxis=False,
                       hovertemplate='%{x}: %{y:.1%} of units (last 6 months)<extra></extra>'))
fig.update_yaxes(tickformat='.0%', range=[0, max(share.max(), 0.01) * 1.2])
lxl = share.reindex(['LAR', 'XLR']).fillna(0).sum()
sc_title = (f"L and XL are {lxl:.0%} of {g2} · {st2} units in the last 6 months" if lxl > 0 else
            f"{share.idxmax() if len(share) else '–'} is the top size of {g2} · {st2} "
            f"({share.max() if len(share) else 0:.0%} of units, last 6 months)")
if used_fallback:
    sc_title += ' (group curve: no sales for this style type)'
with c2:
    st.plotly_chart(style_fig(fig, sc_title, 320, legend=False))

# 9. Option table
st.subheader('Option plan')
c1, c2, c3 = st.columns([2, 1, 1])
q = c1.text_input('Search option, style, colour, description or style type', key='q')
dec = c2.selectbox('Decision', ['All', 'Carry', 'Drop'], key='dec')
gsel = c3.selectbox('Group', ['All'] + groups_here, key='tbl_group')
t = op
if cell:
    t = t[(t.Movement == cell[0]) & (t['Sales pattern'] == cell[1])]
    if scope == 'Carried only':
        t = t[t.Decision == 'Carry']
    st.info(f'Filtered by heatmap cell: {cell[0]} × {cell[1]} ({scope.lower()}).')
if q:
    ql = q.lower()
    hay = (t.Option + ' ' + t.Description.astype(str) + ' ' + t['Style Type'] + ' ' + t.Group).str.lower()
    t = t[hay.str.contains(ql, regex=False)]
if dec != 'All':
    t = t[t.Decision == dec]
if gsel != 'All':
    t = t[t.Group == gsel]
cols = ['Rank', 'Group', 'Style Type', 'Option', 'Description', 'Sales pattern', 'Direction', 'Movement', 'Hero style',
        'Forecast daily rate', 'Days on hand', 'Planned units', 'Decision', 'Why', 'Sizes', 'Last 3M units',
        'Possible broken size', 'Valid option possible', 'Sleeve', 'Fit']
st.caption(f'{len(t):,} options shown. Select a row (or use the picker below) to see its SKU split by size. Click a column header to sort.')
tev = st.dataframe(t[cols], hide_index=True, width='stretch', height=420, on_select='rerun',
                   selection_mode='single-row', key='opt_table', column_config={
                       'Rank': st.column_config.NumberColumn(format='localized', width='small'),
                       'Forecast daily rate': st.column_config.NumberColumn('Forecast / day', format='%.3f'),
                       'Days on hand': st.column_config.NumberColumn(format='%.0f'),
                       'Planned units': st.column_config.NumberColumn(format='localized'),
                       'Last 3M units': st.column_config.NumberColumn(format='localized'),
                       'Description': st.column_config.TextColumn(width='medium'),
                       'Why': st.column_config.TextColumn(width='medium')})
try:
    sel_rows = tev.selection.rows
except Exception:
    sel_rows = []
if len(t):
    labels = [f'#{r} {o} ({d})' for r, o, d in zip(t.Rank, t.Option, t.Decision)]
    pick = st.selectbox('SKU split by size for', range(len(t)), format_func=lambda i: labels[i],
                        index=int(sel_rows[0]) if sel_rows else 0, key=f'sku_pick_{sel_rows[0] if sel_rows else "x"}')
    o = t.iloc[pick]
    opi = int(op.index[op.Rank == o.Rank][0])
    s = sk[sk.OptIdx == opi][['SKU', 'Size', 'Size share', 'Min units', 'Planned units', 'Last 3M units',
                             'Prior 6M units', 'Units all months']]
    st.markdown(f"**{o.Option}** · {o.Description} · {o.Group} / {o['Style Type']} · "
                f"{o.Decision} ({o.Why}) · {int(o['Planned units']):,} units over {len(s)} sizes")
    st.dataframe(s, hide_index=True, width='stretch', column_config={
        'Size share': st.column_config.NumberColumn(format='percent')})

# 10. Watchlists
st.subheader('Watchlist')
wcols = ['Rank', 'Group', 'Style Type', 'Option', 'Description', 'Movement', 'Sales pattern', 'Direction',
         'Forecast daily rate', 'Last 3M units', 'Prior 6M units', 'Planned units', 'Decision', 'Why']
lists = {
    'Possible broken size': op[op['Possible broken size'] == 'Yes'],
    'Stopped selling': op[op.Direction == 'Stopped selling'],
    'Eligible but no slot': op[(op.Eligible == 'Yes') & ~carry],
    'Fast + Erratic (hero candidates to check)': op[(op.Movement == 'Fast') & (op['Sales pattern'] == 'Erratic')]}
tabs = st.tabs([f'{k} ({len(v):,})' for k, v in lists.items()])
notes = {
    'Possible broken size': 'L/XL (or top-2 sizes) sold in the prior 6 months but not in the last 3 while other sizes sold: '
                            'likely out of stock, so the forecast was scaled up. Check stock at the store.',
    'Stopped selling': 'Sold before but nothing in the last 3 months. Not carried unless they start selling again.',
    'Eligible but no slot': 'Display would sell within the limit, but the group\'s slots were full. First in line if space opens.',
    'Fast + Erratic (hero candidates to check)': 'Big sellers with uneven months: check whether gaps were stock-outs.'}
for tab, (name, v) in zip(tabs, lists.items()):
    with tab:
        st.caption(notes[name])
        st.dataframe(v[wcols], hide_index=True, width='stretch', height=300, column_config={
            'Forecast daily rate': st.column_config.NumberColumn('Forecast / day', format='%.3f'),
            'Planned units': st.column_config.NumberColumn(format='localized')})

# 11. Download
st.download_button(f'Download {store} plan (Excel: summary, options, SKUs)', store_excel(key, store, pjson),
                   file_name=f'{store}_stock_plan_{months[-1].replace(" ", "_")}.xlsx',
                   mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', type='primary')
