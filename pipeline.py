"""TechnoSport EBO store stock planning pipeline (steps 1-14), vectorised.

The rules are the ones in the reference `ref/pipeline_reference.py`; this module computes them
with grouped numpy/pandas operations instead of a Python loop per option, so a store takes
well under a second and every store together a few seconds.

Main entry points
    prepare(df)                     steps 1-3 for the whole file (once per upload)
    plan_store(prep, store, P)      steps 4-14 for one store -> StorePlan
    compare_rules(plan, P)          the same store under Company / Recommended / Restock depth
    plan_network(prep, P, settings) every store -> (summary table, skipped stores, plans)
"""
from __future__ import annotations

import calendar
import math
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

PARAMS = dict(display_units=8, depth_method='days',          # 'days' (days-on-hand rule) or 'restock'
              hero_doh=60, smooth_doh=30, erratic_doh=45,       # company rule uses hero_doh=90
              review_days=7, lead_days=3, buffer_days=0, z_fast=1.65, z_medium=1.28, z_slow=0.84,
              store_doh=60, max_display_days=120,
              carpet_area=None, display_density=1.75, total_density=3.75, max_options=None,
              hero_style_share=0.30, fast_share=0.60, medium_share=0.90,
              dir_band=0.25, sf_cap=(0.5, 2.0), sf_min_base=30, adi_cut=1.32, cv2_cut=0.49,
              group_targets=None)                                # {group: share 0-1} overrides sales share
SIZE_ORDER = {'XS': 0, 'SML': 1, 'MED': 2, 'LAR': 3, 'XLR': 4, '2XL': 5, '3XL': 6, '4XL': 7, '5XL': 8, 'BIG': 9, 'FSE': 10}
BOTTOM = {'Trackpants', 'Shorts', 'Joggers', 'Cargo Trackpants', 'Cargo Joggers', 'Trouser', 'Cargo Shorts',
          'Pintuck Pant', 'Pants', 'Fit & Flare Pants'}
INNER = {'Trunks', 'Innerwear Vest', 'Tights', 'Vest'}
GROUPS = ['Men Upper Wear', 'Men Bottom Wear', 'Men Innerwear', 'Women Upper Wear', 'Women Bottom Wear',
          'Women Innerwear', 'Kids Upper Wear', 'Kids Bottom Wear', 'Briefs', 'Caps', 'Accessories']
PATTERNS = ['Smooth', 'Erratic', 'Intermittent', 'Lumpy', 'Too new / too few sales']
MOVEMENTS = ['Fast', 'Medium', 'Slow', 'Not selling']
TOO_NEW = 'Too new / too few sales'
OPT_KEYS = ['Group', 'Style Type', 'Style', 'Colour']
DAYS_PER_MONTH = 30.4


class NoPlan(Exception):
    """The store has no sales in the last 3 months, so no plan can be made."""


# --------------------------------------------------------------------------- months
def month_cols(df):
    """Month columns by name pattern ('Mon YYYY'), in file order."""
    return [c for c in df.columns if re.fullmatch(r'[A-Z][a-z]{2} \d{4}', str(c))]


def month_days(label):
    mon, yr = str(label).split()
    return calendar.monthrange(int(yr), list(calendar.month_abbr).index(mon))[1]


# --------------------------------------------------------------------------- steps 2-3 (row rules, unchanged)
def group_of(r):
    c, p, q, d = r.Category, r.SKU[0], r.SKU[:2], str(r.Description).upper()
    if c == 'Cap': return 'Caps'
    if c == 'Briefs': return 'Briefs'
    if c in ('Socks', 'Shoes', 'NOT IN MASTER'): return 'Accessories'
    if p == 'B': return 'Kids Bottom Wear' if q in ('BP', 'BS') else 'Kids Upper Wear'
    if p == 'W':
        if q in ('WB', 'WV'): return 'Women Innerwear'
        if q in ('WP', 'WS') or c == 'Tights': return 'Women Bottom Wear'
        return 'Women Upper Wear'
    if c in INNER or 'INNERWEAR' in d: return 'Men Innerwear'
    if c in BOTTOM: return 'Men Bottom Wear'
    return 'Men Upper Wear'


def neck(r):
    s = str(r.Description).upper()
    if 'HOODIE' in s or 'HOODED' in s: return 'Hoodie'
    if 'POLO' in s: return 'Polo'
    if 'HENLEY' in s: return 'Henley'
    if 'MOCK' in s: return 'Mock Neck'
    if re.search(r'HI-?\s?NECK|HIGH NECK', s): return 'Hi-Neck'
    if re.search(r'\bT[- ]NECK', s): return 'T-Neck'
    if 'COLLAR' in s or r.Category == 'Shirt': return 'Collar (Shirt)'
    if 'V-NECK' in s or 'V NECK' in s: return 'V-Neck'
    if 'SCOOP' in s: return 'Scoop Neck'
    if 'CREW' in s or 'ROUND' in s or 'OVERSIZE' in s: return 'Crew / Round Neck'
    if 'GYMVEST' in s or 'GYM VEST' in s or 'SLEEVELESS' in s or r.Category == 'Gym Vest': return 'Vest / Sleeveless'
    if r.Category == 'Crop Top': return 'Crop Top'
    if r.Category == 'Jacket': return 'Jacket (other)'
    if r.Category == 'Cap': return 'Cap'
    return 'Other'


def bottom(r):
    s = str(r.Description).upper()
    if 'CARGO' in s and 'SHORT' in s: return 'Cargo Shorts'
    if 'SHORT TIGHT' in s: return 'Short Tights'
    if 'SHORT' in s: return 'Shorts'
    if 'CARGO' in s and 'JOGGER' in s: return 'Cargo Joggers'
    if 'CARGO' in s: return 'Cargo Pant'
    if 'JOGGER' in s: return 'Joggers'
    if 'FORMAL' in s or 'TROUSER' in s: return 'Formal Trouser'
    if 'FLARE' in s or r.Category == 'Fit & Flare Pants': return 'Flared Pants'
    if 'TIGHT' in s: return 'Tights / Leggings'
    if 'SWEATPANT' in s: return 'Sweatpant'
    if 'PINTUCK' in s: return 'Pintuck Pant'
    if 'TRACKPANT' in s: return 'Trackpant'
    return 'Other'


def inner(r):
    s = str(r.Description).upper()
    if 'BRIEF' in s: return 'Briefs'
    if 'TRUNK' in s: return 'Trunks'
    if 'SHORT TIGHT' in s: return 'Short Tights'
    if 'TIGHT' in s: return 'Tights'
    if 'BRA' in s: return 'Sports Bra'
    if 'SCOOP' in s: return 'Vest - Scoop Neck'
    return 'Vest - Round Neck'


def style_type(r):
    g = r.Group
    if g.endswith('Upper Wear'): return neck(r)
    if g.endswith('Bottom Wear'): return bottom(r)
    if g.endswith('Innerwear') or g == 'Briefs': return inner(r)
    if g == 'Caps': return 'Cap'
    return r.Category


def sleeve(s):
    s = str(s).upper()
    if 'H/S' in s or 'HALF' in s: return 'Half sleeve'
    if 'F/S' in s or 'L/S' in s or 'FULL' in s: return 'Full sleeve'
    if 'SLEEVELESS' in s or 'VEST' in s: return 'Sleeveless'
    return 'Not stated'


def fit(s):
    s = str(s).upper().replace('DROPSHOULDER', 'DROP SHOULDER')
    if 'OVERSIZE' in s: return 'Oversized'
    if 'DROP SHOULDER' in s: return 'Drop shoulder'
    if 'SLIM' in s: return 'Slim'
    return 'Regular'


def size_key(x):
    s = str(x).upper()
    if s in SIZE_ORDER: return SIZE_ORDER[s]
    n = re.sub(r'\D', '', s)
    return 20 + (float(n) if n else 99)


# --------------------------------------------------------------------------- steps 1-3 for the whole file
def prepare(df):
    """Steps 1-3 for every store at once: drop 'Never sold', clean sizes, group, style type, sleeve, fit.

    The row rules run once per distinct (SKU prefix, category, description), not once per row.
    Returns a frame with the month columns as float, plus L3 / P6 and a size sort key."""
    m = month_cols(df)
    if len(m) < 3:
        raise ValueError('The file needs at least 3 month columns named like "Oct 2026".')
    need = {'SKU', 'Status', 'Description', 'Store', 'Category', 'Style', 'Colour', 'Size'}
    miss = need - set(df.columns)
    if miss:
        raise ValueError(f'Missing columns: {", ".join(sorted(miss))}')
    d = df[(df.Status != 'Never sold') & (df.Store.astype(str) != '-')]
    # a row with no style or colour cannot form an option (the reference drops these too)
    d = d[d.Style.notna() & d.Colour.notna() & d.Store.notna()].copy()
    d = d[['SKU', 'Status', 'Description', 'Store', 'Category', 'Style', 'Colour', 'Size'] + m]
    d[m] = d[m].apply(pd.to_numeric, errors='coerce').fillna(0).astype(float)
    for c in ('SKU', 'Store', 'Category', 'Style', 'Colour'):
        d[c] = d[c].astype(str)
    d['Size'] = d['Size'].astype(str).str.upper()

    # step 2-3: apply the row rules to the distinct combinations only
    key = pd.DataFrame({'SKU': d.SKU.str[:2], 'Category': d.Category, 'Description': d.Description})
    u = key.drop_duplicates().reset_index(drop=True)
    u['Group'] = u.apply(group_of, axis=1)
    u['Style Type'] = u.apply(style_type, axis=1)
    up = u.Group.str.endswith('Upper Wear')
    u['Sleeve'] = np.where(up, u.Description.map(sleeve), '')
    u['Fit'] = np.where(up, u.Description.map(fit), '')
    cls = key.merge(u, on=['SKU', 'Category', 'Description'], how='left')
    for c in ('Group', 'Style Type', 'Sleeve', 'Fit'):
        d[c] = cls[c].to_numpy()

    L3, P6 = m[-3:], m[-9:-3]
    d['L3'] = d[L3].sum(axis=1)
    d['P6'] = d[P6].sum(axis=1)
    sizes = pd.Series(d.Size.unique())
    d['_k'] = d.Size.map(dict(zip(sizes, sizes.map(size_key))))
    d['Option'] = d['Style'] + ' ' + d['Colour']
    d = d.reset_index(drop=True)
    d.attrs['months'] = m
    return d


def stores(prep):
    return sorted(prep.Store.unique())


# --------------------------------------------------------------------------- steps 4-8 (options)
def _seasonal(d, m, P):
    """Step 7b: seasonal factor per group x style type, fallback group, then 1.0."""
    lo, hi = P['sf_cap']
    keys = d[['Group', 'Style Type']].drop_duplicates()
    if len(m) < 15:                                   # need last year's same and next 3 months
        return keys.assign(sf=1.0)
    LYN, LYS = m[-12:-9], m[-15:-12]                  # last year's next 3 months and same 3 months
    t = d[['Group', 'Style Type']].assign(n=d[LYN].sum(axis=1), s=d[LYS].sum(axis=1))
    st = t.groupby(['Group', 'Style Type'], sort=False)[['n', 's']].sum().reset_index()
    gr = t.groupby('Group', sort=False)[['n', 's']].sum().rename(columns={'n': 'gn', 's': 'gs'}).reset_index()
    st = st.merge(gr, on='Group', how='left')
    sf = np.where(st.s >= P['sf_min_base'], np.clip(st.n / st.s.where(st.s > 0, 1), lo, hi),
                  np.where(st.gs >= P['sf_min_base'], np.clip(st.gn / st.gs.where(st.gs > 0, 1), lo, hi), 1.0))
    return st[['Group', 'Style Type']].assign(sf=sf.astype(float))


def build_options(d, m, P=PARAMS):
    """Steps 4-8 for one store's rows. Returns (options in first-appearance order, rows with option id)."""
    d = d.copy()
    d['oid'] = d.groupby(OPT_KEYS, sort=False).ngroup()
    M = len(m)
    X = d.groupby('oid', sort=True)[m].sum().to_numpy()
    tot = X.sum(axis=1)
    keep = tot > 0                                     # options with sales history
    no = X.shape[0]
    pos = X > 0
    first = pos.argmax(axis=1)
    n = M - first                                      # active months
    nz = pos.sum(axis=1)
    cols = np.arange(M)[None, :]
    act = cols >= first[:, None]

    # step 6: pattern (ADI, CV2 of the months with a sale)
    nzc = np.maximum(nz, 1)
    mean_nz = np.where(pos, X, 0).sum(axis=1) / nzc
    var_nz = np.where(pos, (X - mean_nz[:, None]) ** 2, 0).sum(axis=1) / nzc
    with np.errstate(divide='ignore', invalid='ignore'):
        cv2 = var_nz / mean_nz ** 2
        adi = n / nzc
    too_new = (nz < 3) | (n < 4)
    low_adi = adi < P['adi_cut']
    low_cv = cv2 < P['cv2_cut']
    pat = np.where(too_new, TOO_NEW, np.where(low_adi, np.where(low_cv, 'Smooth', 'Erratic'),
                                              np.where(low_cv, 'Intermittent', 'Lumpy')))
    cv2_out = np.where(too_new, np.nan, cv2)

    # step 7a: direction (last 3 months vs the up-to-6 months before, inside the active window)
    l3m = X[:, -3:].mean(axis=1)
    pr_lo = np.maximum(first, M - 9)
    pr_mask = (cols >= pr_lo[:, None]) & (cols < M - 3)
    pr_len = pr_mask.sum(axis=1)
    p6m = np.where(pr_len > 0, np.where(pr_mask, X, 0).sum(axis=1) / np.maximum(pr_len, 1), 0)
    band = P['dir_band']
    with np.errstate(divide='ignore', invalid='ignore'):
        ratio = l3m / p6m
    dr = np.where(n < 6, 'New (under 6 months)',
         np.where(l3m == 0, 'Stopped selling',
         np.where(p6m == 0, 'Growing',
         np.where(ratio >= 1 + band, 'Growing', np.where(ratio <= 1 - band, 'Declining', 'Flat')))))

    # daily SD over the active window (population SD, as numpy .std())
    na = np.maximum(n, 1)
    mean_a = np.where(act, X, 0).sum(axis=1) / na
    sd_a = np.sqrt(np.where(act, (X - mean_a[:, None]) ** 2, 0).sum(axis=1) / na)
    sd_d = np.where(n > 1, sd_a / np.sqrt(DAYS_PER_MONTH), 0.0)

    # sizes per option
    sz = d[['oid', 'Size', '_k', 'P6', 'L3']]
    us = sz.drop_duplicates(['oid', 'Size']).sort_values(['oid', '_k'], kind='stable')
    sizes_str = us.groupby('oid', sort=True).Size.agg(', '.join).reindex(range(no)).to_numpy()
    nsizes = us.groupby('oid').size().reindex(range(no), fill_value=0).to_numpy()
    is_letter = us.Size.isin(SIZE_ORDER.keys())
    letter = is_letter.groupby(us.oid).all().reindex(range(no), fill_value=False).to_numpy()
    has = lambda s: us[us.Size == s].oid.drop_duplicates()
    flag = lambda ids: np.isin(np.arange(no), ids.to_numpy())
    hasL, hasXL, hasM, has2 = flag(has('LAR')), flag(has('XLR')), flag(has('MED')), flag(has('2XL'))
    lxl = hasL & hasXL
    valid = np.where(lxl & (hasM | has2) & (nsizes >= 3), 'Yes', np.where(letter, 'No (size range)', 'Not applicable'))

    # step 8: broken-size correction. Pivotal sizes: L & XL for letter-sized options with both,
    # otherwise the 2 sizes with most prior-6-month units (ties alphabetical, as the reference).
    sp = sz.groupby(['oid', 'Size'], sort=True).P6.sum().reset_index()
    sp = sp.sort_values(['oid', 'P6', 'Size'], ascending=[True, False, True], kind='stable')
    sp['r'] = sp.groupby('oid').cumcount()
    use_lxl = letter & lxl
    piv = sp[np.where(use_lxl[sp.oid.to_numpy()], sp.Size.isin(['LAR', 'XLR']), sp.r < 2)][['oid', 'Size']]
    piv = set(zip(piv.oid, piv.Size))
    is_piv = np.fromiter((k in piv for k in zip(sz.oid, sz.Size)), bool, len(sz))
    gone = is_piv & (sz.P6.to_numpy() >= 2) & (sz.L3.to_numpy() == 0)
    oid = sz.oid.to_numpy()
    gone_any = np.bincount(oid, weights=gone, minlength=no) > 0
    alive_l3 = np.bincount(oid, weights=np.where(gone, 0, sz.L3.to_numpy()), minlength=no)
    alive_p6 = np.bincount(oid, weights=np.where(gone, 0, sz.P6.to_numpy()), minlength=no)
    l3u = np.bincount(oid, weights=sz.L3.to_numpy(), minlength=no)
    p6u = np.bincount(oid, weights=sz.P6.to_numpy(), minlength=no)
    broken = gone_any & (alive_l3 > 0)
    days_l3 = sum(month_days(c) for c in m[-3:])
    days_p6 = sum(month_days(c) for c in m[-9:-3]) or 1
    rate_l3, rate_p6 = l3u / days_l3, p6u / days_p6
    share_alive = alive_p6 / np.maximum(p6u, 1)
    base = np.where(n <= 3, tot / (np.maximum(n, 1) * DAYS_PER_MONTH),
                    np.where(broken, np.minimum(rate_l3 / np.maximum(share_alive, 0.2), np.maximum(rate_p6, rate_l3)),
                             rate_l3))

    first_rows = d.drop_duplicates('oid').set_index('oid').sort_index()
    op = first_rows[OPT_KEYS + ['Description']].copy()
    op = op.merge(_seasonal(d, m, P), on=['Group', 'Style Type'], how='left').set_index(first_rows.index)
    s_f = op.sf.fillna(1.0).to_numpy()
    op = pd.DataFrame({
        'oid': np.arange(no), 'Group': op.Group.to_numpy(), 'Style Type': op['Style Type'].to_numpy(),
        'Style': op.Style.to_numpy(), 'Colour': op.Colour.to_numpy(),
        'Option': op.Style.to_numpy() + ' ' + op.Colour.to_numpy(), 'Description': op.Description.to_numpy(),
        'Sizes': sizes_str, 'nsizes': nsizes, 'Valid option possible': valid,
        'First sale month': np.array(m, dtype=object)[first], 'Active months': n,
        'Sales pattern': pat, 'ADI': np.round(adi, 2), 'CV2': np.round(cv2_out, 2), 'Direction': dr,
        'Possible broken size': np.where(broken, 'Yes', ''),
        'Units all months': tot.astype(int), 'Last 3M units': l3u.astype(int), 'Prior 6M units': p6u.astype(int),
        'Seasonal factor': np.round(s_f, 2), 'Forecast daily rate': np.round(base * s_f, 4),
        'Daily SD': np.round(sd_d * s_f, 4)})
    up = op.Group.str.endswith('Upper Wear')
    sl = d.drop_duplicates('oid').set_index('oid').sort_index()
    op['Sleeve'] = np.where(up, sl.Sleeve.to_numpy(), '')
    op['Fit'] = np.where(up, sl.Fit.to_numpy(), '')
    return op[keep].reset_index(drop=True), d


# --------------------------------------------------------------------------- step 9
def label_options(op, P=PARAMS):
    """Step 9: sort by forecast, movement by cumulative share, hero styles, rank."""
    op = op.sort_values('Forecast daily rate', ascending=False).reset_index(drop=True)
    r = op['Forecast daily rate']
    tot = r.sum()
    if tot <= 0:
        raise NoPlan('No sales in the last 3 months, so no plan can be made.')
    before = (r.cumsum() - r) / tot
    op['Movement'] = np.where(r <= 0, 'Not selling',
                     np.where(before < P['fast_share'], 'Fast', np.where(before < P['medium_share'], 'Medium', 'Slow')))
    sty = op.groupby('Style')['Forecast daily rate'].sum().sort_values(ascending=False)
    sty = sty[sty > 0]
    hero = set(sty.index[:math.ceil(len(sty) * P['hero_style_share'])])
    op['Hero style'] = np.where(op.Style.isin(hero), 'Yes', '')
    op['Rank'] = np.arange(1, len(op) + 1)
    return op


# --------------------------------------------------------------------------- steps 10-11
def planned_units(op, P):
    """Step 11: depth per option under the chosen method. Returns (units, days the rule aims at)."""
    r = op['Forecast daily rate'].to_numpy(); disp = P['display_units']
    if P['depth_method'] == 'restock':
        z = np.select([op.Movement == 'Fast', op.Movement == 'Medium'], [P['z_fast'], P['z_medium']], P['z_slow'])
        cyc = P['review_days'] + P['lead_days']
        u = r * (cyc + P['buffer_days']) + z * op['Daily SD'].to_numpy() * np.sqrt(cyc)
        doh = np.where(r > 0, u / np.where(r > 0, r, 1), 0)
    else:
        doh = np.where(op['Hero style'] == 'Yes', P['hero_doh'],
                       np.where(op['Sales pattern'].isin(['Smooth', 'Intermittent']), P['smooth_doh'], P['erratic_doh']))
        u = r * doh
    return np.where(r > 0, np.maximum(disp, np.ceil(np.round(u, 6))), 0), doh


def group_shares(op, P):
    """Share of forecast per group; typed target shares replace the sales share of their group and the
    other groups share what is left in proportion to their sales."""
    tot = op['Forecast daily rate'].sum()
    share = op.groupby('Group')['Forecast daily rate'].sum() / (tot if tot > 0 else 1)
    tg = {g: float(v) for g, v in (P.get('group_targets') or {}).items() if v is not None and g in share.index}
    if tg:
        rest = [g for g in share.index if g not in tg]
        left = max(0.0, 1 - sum(tg.values()))
        rs = share[rest].sum()
        share = pd.Series({g: tg[g] if g in tg else (share[g] / rs * left if rs > 0 else 0) for g in share.index})
    return share


def select_range(op, n, elig, P):
    """Step 10: split n option slots across groups by share, best eligible options first within each group."""
    share = group_shares(op, P)
    nelig = op[elig].groupby('Group').size()
    slots = {g: int(min(np.floor(n * sh + 0.5), nelig.get(g, 0))) for g, sh in share.items()}
    grank = pd.Series(np.where(elig, 1, 0), index=op.index).groupby(op.Group).cumsum()
    carry = elig & (grank.to_numpy() <= op.Group.map(slots).to_numpy())
    return carry, slots, grank, share


def plan_range_depth(op, P):
    """Steps 10-11. Option cap = carpet area x display density / display units.
    Area = measured carpet area if given, else implied: store_doh days of demand / total density."""
    r = op['Forecast daily rate'].to_numpy(); tot = r.sum(); disp = P['display_units']
    planned, doh = planned_units(op, P)
    elig = (r > 0) & (disp / np.where(r > 0, r, 1) <= P['max_display_days'])
    implied = P['store_doh'] * tot / P['total_density']
    if P.get('max_options'):
        n_cap, src, area = int(P['max_options']), 'option cap typed in', None
    elif P.get('carpet_area'):
        area = float(P['carpet_area']); n_cap, src = int(area * P['display_density'] // disp), 'measured'
    else:
        area = implied; n_cap, src = int(area * P['display_density'] // disp), 'implied'
    carry, slots, grank, share = select_range(op, n_cap, elig, P)
    op['Target days'] = np.round(doh, 1)
    op['Option units'] = planned
    op['Eligible'] = np.where(elig, 'Yes', 'No')
    op['Group rank'] = np.where(elig, grank, 0)
    op['Decision'] = np.where(carry, 'Carry', 'Drop')
    op['Final units'] = np.where(carry, planned, 0)
    return dict(option_cap=n_cap, area=area, area_source=src, implied_area=implied, slots=slots,
                group_share=share.to_dict())


# --------------------------------------------------------------------------- step 12
def size_curves(d, m):
    """Store x group x style type share by size over the last 6 months (and group-level fallback)."""
    l6 = d[m[-6:]].sum(axis=1)
    st = l6.groupby([d.Group, d['Style Type'], d.Size]).sum()
    g = l6.groupby([d.Group, d.Size]).sum()
    return st, g


def sku_base(d, op, m):
    """Step 12 inputs that do not depend on depth: each SKU row's size share and minimum units."""
    oi = pd.Series(np.arange(len(op)), index=op.oid.to_numpy())
    sk = d[d.oid.isin(oi.index)].copy()
    sk['OptIdx'] = oi.reindex(sk.oid).to_numpy()
    st, g = size_curves(d, m)
    w_st = pd.Series(st.to_numpy(), index=st.index).reindex(pd.MultiIndex.from_arrays(
        [sk.Group, sk['Style Type'], sk.Size])).fillna(0).to_numpy()
    w_g = pd.Series(g.to_numpy(), index=g.index).reindex(pd.MultiIndex.from_arrays(
        [sk.Group, sk.Size])).fillna(0).to_numpy()
    oidx = sk.OptIdx.to_numpy()
    k = len(op)
    s_st = np.bincount(oidx, weights=w_st, minlength=k)[oidx]
    s_g = np.bincount(oidx, weights=w_g, minlength=k)[oidx]
    w = np.where(s_st > 0, w_st, np.where(s_g > 0, w_g, 1.0))
    share = w / np.bincount(oidx, weights=w, minlength=k)[oidx]
    sk['Size share'] = np.round(share, 4)
    # pivotal sizes: L & XL if the option has both, else its 2 sizes with the largest share (ties: row order)
    sizes_by = sk.groupby('OptIdx').Size
    has_l = sizes_by.transform(lambda s: ('LAR' in s.values) and ('XLR' in s.values)).astype(bool).to_numpy()
    sk['_row'] = np.arange(len(sk))
    sk['_share'] = share
    top = sk.sort_values(['OptIdx', '_share', '_row'], ascending=[True, False, True], kind='stable')
    top2 = set(zip(*top.groupby('OptIdx').head(2)[['OptIdx', 'Size']].to_numpy().T))
    in_top2 = np.fromiter((p in top2 for p in zip(oidx, sk.Size)), bool, len(sk))
    piv = np.where(has_l, sk.Size.isin(['LAR', 'XLR']).to_numpy(), in_top2)
    sk['Min units'] = np.where(piv, 2, 1)
    sk['Units all months'] = sk[m].sum(axis=1).astype(int)
    sk['Last 3M units'] = sk.L3.astype(int)
    sk['Prior 6M units'] = sk.P6.astype(int)
    sk['Rank'] = op.Rank.to_numpy()[oidx]
    sk = sk.sort_values(['Rank', '_k'], kind='stable').reset_index(drop=True)
    return sk[['OptIdx', 'Rank', 'Group', 'Style Type', 'SKU', 'Style', 'Colour', 'Size', 'Size share', 'Min units',
               'Last 3M units', 'Prior 6M units', 'Units all months']]


def split_sizes(skb, final_units):
    """Step 12: spread each carried option's units over its sizes, at least 1 a size and 2 for the pivotal sizes."""
    fin = np.asarray(final_units)[skb.OptIdx.to_numpy()]
    return np.where(fin > 0, np.maximum(skb['Min units'].to_numpy(), np.round(fin * skb['Size share'].to_numpy())), 0
                    ).astype(int)


# --------------------------------------------------------------------------- steps 13-14
def store_check(op, sku_units, P, store_rate):
    """Steps 13-14: days on hand, total / display, demand covered, valid options %."""
    carry = (op.Decision == 'Carry').to_numpy()
    r = op['Forecast daily rate'].to_numpy()
    k = int(carry.sum())
    u = float(np.sum(sku_units))
    v = op.loc[carry, 'Valid option possible']
    letter_n = int((v != 'Not applicable').sum())
    disp = P['display_units']
    return dict(carried=k, planned_units=u, option_units=float(op.loc[carry, 'Option units'].sum()),
                days_on_hand=u / store_rate if store_rate else 0,
                total_to_display=u / (disp * k) if k else 0,
                demand_covered=r[carry].sum() / store_rate if store_rate else 0,
                display_units_total=disp * k,
                valid_pct=(v == 'Yes').sum() / letter_n if letter_n else float('nan'),
                valid_n=int((v == 'Yes').sum()), letter_n=letter_n,
                hero_carried=int(((op['Hero style'] == 'Yes') & carry).sum()),
                broken_carried=int(((op['Possible broken size'] == 'Yes') & carry).sum()))


# --------------------------------------------------------------------------- whole store
@dataclass
class StorePlan:
    store: str
    options: pd.DataFrame        # one row per option with history, ranked by forecast
    skus: pd.DataFrame           # one row per SKU of those options, with planned units
    rows: pd.DataFrame           # the store's SKU rows (with Group, Style Type, months)
    info: dict = field(default_factory=dict)
    sku_base: pd.DataFrame = None


def _decision_reason(op, info, P):
    carry = op.Decision == 'Carry'
    r = op['Forecast daily rate']
    slots = op.Group.map(info['slots']).fillna(0).astype(int)
    why = np.where(carry, 'Rank ' + op['Group rank'].astype(str) + ' of ' + slots.astype(str) + ' slots in group',
          np.where(r <= 0, 'No sales in the last 3 months',
          np.where(op.Eligible == 'No', 'Display of ' + str(P['display_units']) + ' would take over '
                   + str(P['max_display_days']) + ' days to sell',
                   'Eligible, group rank ' + op['Group rank'].astype(str) + ' but only ' + slots.astype(str) + ' slots')))
    return why


def finish_plan(op, d, skb, m, P, store):
    """Steps 10-14 on labelled options (cheap; reruns when depth or range settings change)."""
    op = op.copy()
    rng = plan_range_depth(op, P)
    units = split_sizes(skb, op['Final units'].to_numpy())
    skus = skb.copy()
    skus['Planned units'] = units
    skus['Decision'] = np.where(units > 0, 'Carry', 'Drop')
    opu = np.bincount(skb.OptIdx.to_numpy(), weights=units, minlength=len(op)).astype(int)
    op['Planned units'] = opu
    r = op['Forecast daily rate'].to_numpy()
    op['Days on hand'] = np.where((opu > 0) & (r > 0), np.round(opu / np.where(r > 0, r, 1), 1), np.nan)
    store_rate = float(r.sum())
    info = dict(store=store, months=m, latest_month=m[-1], sku_rows=len(d), store_rate=store_rate,
                l3_rate=float(d.L3.sum() / sum(month_days(c) for c in m[-3:])),
                n_options=len(op), n_selling=int((op['Last 3M units'] > 0).sum()),
                n_eligible=int((op.Eligible == 'Yes').sum()), depth_method=P['depth_method'],
                broken_all=int((op['Possible broken size'] == 'Yes').sum()), **rng)
    info.update(store_check(op, units, P, store_rate))
    op['Why'] = _decision_reason(op, info, P)
    return StorePlan(store, op, skus, d, info, skb)


def plan_store(prep, store, P=PARAMS):
    """Steps 1-14 for one store. `prep` is the output of prepare() (a raw frame also works).
    Raises NoPlan if the store sold nothing in the last 3 months."""
    P = {**PARAMS, **(P or {})}
    if 'Group' not in prep.columns:
        prep = prepare(prep)
    m = prep.attrs.get('months') or month_cols(prep)
    d = prep[prep.Store == store]
    if d.empty:
        raise NoPlan(f'{store}: no sold rows in the file.')
    op, d = build_options(d, m, P)
    if op.empty:
        raise NoPlan(f'{store}: no sales history.')
    op = label_options(op, P)
    skb = sku_base(d, op, m)
    return finish_plan(op, d, skb, m, P, store)


def replan(plan, P):
    """Re-run steps 9-14 on an existing plan with new settings (step 9 labels depend on the cut-offs)."""
    P = {**PARAMS, **(P or {})}
    base_cols = [c for c in plan.options.columns if c not in (
        'Movement', 'Hero style', 'Rank', 'Target days', 'Option units', 'Eligible', 'Group rank', 'Decision',
        'Final units', 'Planned units', 'Days on hand', 'Why')]
    op = plan.options.sort_values('oid')[base_cols].reset_index(drop=True)
    op = label_options(op, P)
    skb = sku_base(plan.rows, op, plan.info['months'])
    return finish_plan(op, plan.rows, skb, plan.info['months'], P, plan.store)


# --------------------------------------------------------------------------- rule comparison and network
RULES = {'Company (hero 90)': dict(depth_method='days', hero_doh=90),
         'Recommended (hero 60)': dict(depth_method='days', hero_doh=60),
         'Restock': dict(depth_method='restock')}


def current_rule(P):
    if P['depth_method'] == 'restock':
        return 'Restock'
    return {90: 'Company (hero 90)', 60: 'Recommended (hero 60)'}.get(P['hero_doh'], f"Days (hero {P['hero_doh']})")


def compare_rules(plan, P):
    """The same store and range under each depth rule. Range does not depend on depth, so only 11-14 rerun."""
    P = {**PARAMS, **(P or {})}
    rows = []
    rules = dict(RULES)
    cur = current_rule(P)
    if cur not in rules:
        rules[cur] = dict(depth_method='days', hero_doh=P['hero_doh'])
    for name, over in rules.items():
        Q = {**P, **over}
        op = plan.options.copy()
        plan_range_depth(op, Q)
        units = split_sizes(plan.sku_base, op['Final units'].to_numpy())
        c = store_check(op, units, Q, plan.info['store_rate'])
        rows.append({'Rule': name, 'Options carried': c['carried'], 'Planned units': int(c['planned_units']),
                     'Days on hand': c['days_on_hand'], 'Total ÷ display': c['total_to_display'],
                     'Demand covered': c['demand_covered'], 'Selected': name == cur})
    return pd.DataFrame(rows)


def plan_network(prep, P=PARAMS, settings=None):
    """Every store. settings: {store: {carpet_area, review_days, lead_days}} overrides per store.
    Returns (summary DataFrame, {store: reason} for skipped stores, {store: StorePlan})."""
    rows, skipped, plans = [], {}, {}
    for s in stores(prep):
        Q = {**PARAMS, **(P or {}), **store_overrides(settings, s)}
        try:
            pl = plan_store(prep, s, Q)
        except NoPlan as e:
            skipped[s] = str(e)
            continue
        plans[s] = pl
        rows.append(summary_row(pl))
    return pd.DataFrame(rows), skipped, plans


def summary_row(pl):
    i, op = pl.info, pl.options
    carried = op[op.Decision == 'Carry']
    gshare = pl.skus.assign(G=pl.skus.Group.str.split().str[0]).groupby('G')['Planned units'].sum()
    tot = max(gshare.sum(), 1)
    return {'Store': pl.store, 'Options carried': i['carried'], 'Option cap': i['option_cap'],
            'Area (sq ft)': i['area'], 'Area source': i['area_source'],
            'Planned units': int(i['planned_units']), 'Forecast per day': i['store_rate'],
            'Days on hand': i['days_on_hand'], 'Total ÷ display': i['total_to_display'],
            'Demand covered': i['demand_covered'], 'Valid-option %': i['valid_pct'],
            'Men share': gshare.get('Men', 0) / tot, 'Women share': gshare.get('Women', 0) / tot,
            'Kids share': gshare.get('Kids', 0) / tot, 'Broken-size options': i['broken_carried'],
            'Options with history': i['n_options'], 'Options selling': i['n_selling']}


def store_overrides(settings, store):
    """Per-store facts from store_settings.csv: measured area, restock and delivery days."""
    if settings is None or store not in settings:
        return {}
    s, out = settings[store], {}
    if s.get('carpet_area') not in (None, '') and not pd.isna(s.get('carpet_area')):
        out['carpet_area'] = float(s['carpet_area'])
    for k in ('review_days', 'lead_days'):
        if s.get(k) not in (None, '') and not pd.isna(s.get(k)):
            out[k] = float(s[k])
    return out


def load_store_settings(path):
    try:
        t = pd.read_csv(path)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return {}
    t = t.dropna(subset=['store'])
    return {r['store']: {k: r.get(k) for k in ('carpet_area', 'review_days', 'lead_days')} for _, r in t.iterrows()}


def save_store_settings(path, settings):
    rows = [{'store': s, **{k: v.get(k) for k in ('carpet_area', 'review_days', 'lead_days')}}
            for s, v in sorted(settings.items())]
    pd.DataFrame(rows, columns=['store', 'carpet_area', 'review_days', 'lead_days']).to_csv(path, index=False)


if __name__ == '__main__':
    import sys, time
    path = sys.argv[1]
    t0 = time.time()
    df = pd.read_pickle(path) if path.endswith('.pkl') else pd.read_excel(path, engine='calamine')
    prep = prepare(df)
    print(f'loaded + prepared in {time.time() - t0:.1f}s')
    for store in sys.argv[2:]:
        for name, over in RULES.items():
            pl = plan_store(prep, store, {**PARAMS, **over})
            i = pl.info
            print(f"{store:24s} {name:22s} cap {i['option_cap']} ({i['area_source']}, {i['area'] or 0:,.0f} sq ft) "
                  f"carried {i['carried']} units {int(i['planned_units'])} days {i['days_on_hand']:.1f} "
                  f"t/d {i['total_to_display']:.2f}x covered {i['demand_covered']:.1%} rate {i['store_rate']:.1f} "
                  f"valid {i['valid_pct']:.0%} hist {i['n_options']} selling {i['n_selling']} elig {i['n_eligible']}")
