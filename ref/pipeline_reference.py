"""TechnoSport EBO store stock planning pipeline (steps 1-14).
plan_store(df, store) -> (options DataFrame, skus DataFrame, store dict)
"""
import re, math
import numpy as np, pandas as pd

PARAMS = dict(display_units=8, depth_method='days',          # 'days' (days-on-hand rule) or 'restock'
              hero_doh=60, smooth_doh=30, erratic_doh=45,       # company rule uses hero_doh=90
              review_days=7, lead_days=3, buffer_days=0, z_fast=1.65, z_medium=1.28, z_slow=0.84,
              store_doh=60, max_display_days=120,
              carpet_area=None, display_density=1.75, total_density=3.75, max_options=None,
              hero_style_share=0.30, fast_share=0.60, medium_share=0.90,
              dir_band=0.25, sf_cap=(0.5, 2.0), sf_min_base=30, adi_cut=1.32, cv2_cut=0.49)
SIZE_ORDER = {'XS': 0, 'SML': 1, 'MED': 2, 'LAR': 3, 'XLR': 4, '2XL': 5, '3XL': 6, '4XL': 7, '5XL': 8, 'BIG': 9, 'FSE': 10}
BOTTOM = {'Trackpants', 'Shorts', 'Joggers', 'Cargo Trackpants', 'Cargo Joggers', 'Trouser', 'Cargo Shorts',
          'Pintuck Pant', 'Pants', 'Fit & Flare Pants'}
INNER = {'Trunks', 'Innerwear Vest', 'Tights', 'Vest'}


def month_cols(df):
    return [c for c in df.columns if re.fullmatch(r'[A-Z][a-z]{2} \d{4}', str(c))]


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


def pattern(a, P=PARAMS):
    """a = monthly units from first sale onward"""
    n, nz = len(a), int((a > 0).sum())
    if nz < 3 or n < 4: return 'Too new / too few sales', n / max(nz, 1), float('nan')
    nzv = a[a > 0]; adi = n / nz; cv2 = float((nzv.std() / nzv.mean()) ** 2)
    if adi < P['adi_cut']: return ('Smooth' if cv2 < P['cv2_cut'] else 'Erratic'), adi, cv2
    return ('Intermittent' if cv2 < P['cv2_cut'] else 'Lumpy'), adi, cv2


def direction(a, P=PARAMS):
    n = len(a)
    if n < 6: return 'New (under 6 months)'
    l3 = a[-3:].mean(); pr = a[max(0, n - 9):n - 3]; p6 = pr.mean() if len(pr) else 0
    if l3 == 0 and p6 > 0: return 'Stopped selling'
    if p6 == 0: return 'Growing'
    r = l3 / p6
    return 'Growing' if r >= 1 + P['dir_band'] else 'Declining' if r <= 1 - P['dir_band'] else 'Flat'


def plan_store(df, store, P=PARAMS):
    m = month_cols(df)
    d = df[(df.Store == store) & (df.Status != 'Never sold')].copy()
    d[m] = d[m].fillna(0).astype(float)
    d['Size'] = d['Size'].astype(str).str.upper()
    d['Group'] = d.apply(group_of, axis=1)
    d['Style Type'] = d.apply(style_type, axis=1)
    up = d.Group.str.endswith('Upper Wear')
    d['Sleeve'] = np.where(up, d.Description.map(sleeve), '')
    d['Fit'] = np.where(up, d.Description.map(fit), '')
    L3, P6 = m[-3:], m[-9:-3]
    LYN, LYS = m[-12:-9], m[-15:-12]   # last year's next 3 months (Nov-Jan) and same 3 months (Aug-Oct)
    d['L3'] = d[L3].sum(axis=1); d['P6'] = d[P6].sum(axis=1)
    d['Option'] = d['Style'].astype(str) + ' ' + d['Colour'].astype(str)
    days_l3, days_p6 = 92, 181

    # seasonal factors (store x group x style type, fallback group)
    def sf_table(keys):
        t = d.groupby(keys)[LYN + LYS].sum()
        return t[LYN].sum(axis=1), t[LYS].sum(axis=1)
    sn, ss = sf_table(['Group', 'Style Type']); gn, gs = sf_table(['Group'])

    def sf(g, st):
        lo, hi = P['sf_cap']
        if ss.get((g, st), 0) >= P['sf_min_base']: return float(np.clip(sn[(g, st)] / ss[(g, st)], lo, hi))
        if gs.get(g, 0) >= P['sf_min_base']: return float(np.clip(gn[g] / gs[g], lo, hi))
        return 1.0

    # size curves (store x group x style type, last 6 months, fallback group)
    curve_st = d.groupby(['Group', 'Style Type', 'Size'])[m[-6:]].sum().sum(axis=1)
    curve_g = d.groupby(['Group', 'Size'])[m[-6:]].sum().sum(axis=1)

    rows = []
    for (g, st, style, col), o in d.groupby(['Group', 'Style Type', 'Style', 'Colour'], sort=False):
        x = o[m].sum().to_numpy()
        if x.sum() == 0: continue
        f = int((x > 0).argmax()); a = x[f:]
        pat, adi, cv2 = pattern(a, P); dr = direction(a, P)
        sizes = sorted(o.Size.unique(), key=size_key)
        letter = all(s in SIZE_ORDER for s in sizes)
        if letter and {'LAR', 'XLR'} <= set(sizes): piv = ['LAR', 'XLR']
        else: piv = list(o.groupby('Size').P6.sum().sort_values(ascending=False).index[:2])
        # broken size: a pivotal size sold in the prior 6 months, sold nothing in the last 3,
        # while the option's other sizes kept selling -> scale up by the share those other sizes used to have
        gone = o.Size.isin(piv) & (o.P6 >= 2) & (o.L3 == 0)
        alive = ~gone
        rate_l3 = o.L3.sum() / days_l3; rate_p6 = o.P6.sum() / days_p6
        broken = bool(gone.any()) and o.loc[alive, 'L3'].sum() > 0
        if len(a) <= 3: base = a.sum() / (len(a) * 30.4)
        elif broken:
            share_alive = o.loc[alive, 'P6'].sum() / max(o.P6.sum(), 1)
            base = min(rate_l3 / max(share_alive, 0.2), max(rate_p6, rate_l3))
        else: base = rate_l3
        s_f = sf(g, st)
        can_valid = ('Yes' if {'LAR', 'XLR'} <= set(sizes) and ({'MED', '2XL'} & set(sizes)) and len(sizes) >= 3
                     else 'No (size range)' if letter else 'Not applicable')
        sd_d = float(a.std() / np.sqrt(30.4)) if len(a) > 1 else 0.0
        rows.append(dict(Group=g, **{'Style Type': st}, Style=style, Colour=col, Option=f'{style} {col}',
                         Description=o.Description.iloc[0], Sizes=', '.join(sizes), nsizes=len(sizes),
                         **{'Valid option possible': can_valid, 'First sale month': m[f], 'Active months': len(a),
                            'Sales pattern': pat, 'ADI': round(adi, 2), 'CV2': (round(cv2, 2) if cv2 == cv2 else ''),
                            'Direction': dr, 'Possible broken size': 'Yes' if broken else '',
                            'Units 19M': int(x.sum()), 'Last 3M units': int(o.L3.sum()), 'Prior 6M units': int(o.P6.sum()),
                            'Seasonal factor': round(s_f, 2), 'Forecast daily rate': round(base * s_f, 4),
                            'Daily SD': round(sd_d * s_f, 4)}))
    op = pd.DataFrame(rows).sort_values('Forecast daily rate', ascending=False).reset_index(drop=True)
    tot = op['Forecast daily rate'].sum()
    if tot <= 0: raise ValueError(f'{store}: no sales in the last 3 months, so no plan can be made')
    before = (op['Forecast daily rate'].cumsum() - op['Forecast daily rate']) / tot
    op['Movement'] = np.where(op['Forecast daily rate'] <= 0, 'Not selling',
                     np.where(before < P['fast_share'], 'Fast', np.where(before < P['medium_share'], 'Medium', 'Slow')))
    sty = op.groupby('Style')['Forecast daily rate'].sum().sort_values(ascending=False)
    sty = sty[sty > 0]; hero = set(sty.index[:math.ceil(len(sty) * P['hero_style_share'])])
    op['Hero style'] = np.where(op.Style.isin(hero), 'Yes', '')
    op['Rank'] = np.arange(1, len(op) + 1)

    plan_range_depth(op, P)

    # SKU split
    opt_idx = {(a, b, c, e): i for i, (a, b, c, e) in enumerate(zip(op.Group, op['Style Type'], op.Style, op.Colour))}
    sk = []
    for (g, st, style, col), o in d.groupby(['Group', 'Style Type', 'Style', 'Colour'], sort=False):
        i = opt_idx.get((g, st, style, col))
        if i is None: continue
        sizes = list(o.Size)
        w = np.array([curve_st.get((g, st, s), 0) for s in sizes], float)
        if w.sum() == 0: w = np.array([curve_g.get((g, s), 0) for s in sizes], float)
        if w.sum() == 0: w = np.ones(len(sizes))
        share = w / w.sum()
        piv = {'LAR', 'XLR'} if {'LAR', 'XLR'} <= set(sizes) else set(pd.Series(share, index=sizes).sort_values(ascending=False).index[:2])
        for (_, rr), sh in zip(o.iterrows(), share):
            sk.append(dict(OptIdx=i, Rank=op.Rank[i], Group=g, **{'Style Type': st}, SKU=rr.SKU, Style=style, Colour=col,
                           Size=rr.Size, **{'Size share': round(float(sh), 4), 'Min units': 2 if rr.Size in piv else 1,
                                            'Last 3M units': int(rr.L3), 'Prior 6M units': int(rr.P6),
                                            'Units 19M': int(rr[m].sum())}, _k=size_key(rr.Size)))
    skus = pd.DataFrame(sk).sort_values(['Rank', '_k']).drop(columns='_k').reset_index(drop=True)
    fin = op['Final units'].to_numpy()
    skus['Planned units'] = [max(mn, round(fin[i] * s)) if fin[i] > 0 else 0
                             for i, s, mn in zip(skus.OptIdx, skus['Size share'], skus['Min units'])]
    info = dict(store=store, store_rate=tot, months=m, sku_rows=len(d), **op.attrs)
    return op, skus, d, info


def planned_units(op, P):
    """Step 11: depth per option under the chosen method."""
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


def select_range(op, n, planned, elig):
    """Step 10: split n option slots across groups by forecast share, best options first within each group."""
    tot = op['Forecast daily rate'].sum()
    share = op.groupby('Group')['Forecast daily rate'].sum() / (tot if tot > 0 else 1)
    nelig = op[elig].groupby('Group').size()
    slots = {g: int(min(np.floor(n * sh + 0.5), nelig.get(g, 0))) for g, sh in share.items()}
    grank = pd.Series(np.where(elig, 1, 0), index=op.index).groupby(op.Group).cumsum()
    carry = elig & (grank.to_numpy() <= op.Group.map(slots).to_numpy())
    return carry, slots, grank


def plan_range_depth(op, P):
    """Steps 10-11 + KPIs. Option cap = carpet area x display density / display units.
    Area = measured carpet area if given, else implied: store_doh days of demand / total density."""
    r = op['Forecast daily rate'].to_numpy(); tot = r.sum(); disp = P['display_units']
    planned, doh = planned_units(op, P)
    elig = (r > 0) & (disp / np.where(r > 0, r, 1) <= P['max_display_days'])
    if P.get('max_options'):
        n_cap, how, area = int(P['max_options']), 'set by hand', None
    elif P.get('carpet_area'):
        area = float(P['carpet_area']); n_cap, how = int(area * P['display_density'] // disp), 'from carpet area'
    else:   # area implied by the company's own targets: store_doh days of stock at total density
        area = P['store_doh'] * tot / P['total_density']
        n_cap, how = int(area * P['display_density'] // disp), 'from implied area (60 days of stock at 3.75/sq ft)'
    carry, slots, grank = select_range(op, n_cap, planned, elig)
    op['Days on hand'] = np.round(doh, 1); op['Planned units'] = planned
    op['Eligible'] = np.where(elig, 'Yes', 'No'); op['Group rank'] = np.where(elig, grank, 0)
    op['Decision'] = np.where(carry, 'Carry', 'Drop'); op['Final units'] = np.where(carry, planned, 0)
    k = int(carry.sum()); u = float(planned[carry].sum())
    op.attrs.update(option_cap=n_cap, cap_method=how, area=area, slots=slots, carried=k, planned_units=u,
                    days_on_hand=u / tot if tot else 0, total_to_display=u / (disp * k) if k else 0,
                    demand_covered=r[carry].sum() / tot if tot else 0, display_units_total=disp * k)


if __name__ == '__main__':
    import sys
    df = pd.read_pickle(sys.argv[1]) if sys.argv[1].endswith('.pkl') else pd.read_excel(sys.argv[1], engine='calamine')
    for store in sys.argv[2:]:
        for method in ('days', 'restock'):
            op, skus, d, info = plan_store(df, store, dict(PARAMS, depth_method=method))
            print(f"{store:24s} {method:8s} cap {info['option_cap']} ({info['cap_method']}) carried {info['carried']} "
                  f"units {int(info['planned_units'])} sku units {int(skus['Planned units'].sum())} days {info['days_on_hand']:.0f} "
                  f"total/display {info['total_to_display']:.1f}x covered {info['demand_covered']:.0%} rate {info['store_rate']:.1f}")
