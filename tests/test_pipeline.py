"""Checks on HSR-EBO with default settings and on the whole network.

The data file is read from $EBO_FILE, else data/ebo_master.xlsx, else ~/Downloads/EBO SKU x Store x Month*.xlsx.
Run:  pytest -q
"""
import glob
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pipeline as pp  # noqa: E402

STORE = 'HSR-EBO'


def _find_file():
    cands = [os.environ.get('EBO_FILE', ''),
             os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'ebo_master.xlsx')]
    cands += glob.glob(os.path.expanduser('~/Downloads/EBO SKU x Store x Month*.xlsx'))
    return next((c for c in cands if c and os.path.exists(c)), None)


@pytest.fixture(scope='module')
def prep():
    f = _find_file()
    if f is None:
        pytest.skip('EBO master file not found; set EBO_FILE')
    df = pd.read_pickle(f) if f.endswith('.pkl') else pd.read_excel(f, engine='calamine')
    return pp.prepare(df)


@pytest.fixture(scope='module')
def hsr(prep):
    return pp.plan_store(prep, STORE, pp.PARAMS)


def test_month_columns_detected(prep):
    m = prep.attrs['months']
    assert m[0] == 'Apr 2025' and m[-1] == 'Oct 2026' and len(m) == 19
    assert 'Never sold' not in set(prep.Status)


def test_hsr_counts(hsr):
    i = hsr.info
    assert i['n_options'] == 2321
    assert i['n_selling'] == 1139
    assert i['n_eligible'] == 795


def test_hsr_range(hsr):
    i = hsr.info
    assert i['area_source'] == 'implied'
    assert i['area'] == pytest.approx(2990, abs=15)
    assert i['option_cap'] == 654
    assert i['carried'] == 640
    assert i['slots']['Men Upper Wear'] == 261 and i['slots']['Men Bottom Wear'] == 180


def test_hsr_depth_and_check(hsr):
    i = hsr.info
    assert i['store_rate'] == pytest.approx(187, abs=1)
    assert i['planned_units'] == pytest.approx(9800, abs=50)
    assert i['days_on_hand'] == pytest.approx(52, abs=1)
    assert i['total_to_display'] == pytest.approx(1.9, abs=0.05)
    assert i['demand_covered'] == pytest.approx(0.86, abs=0.01)
    assert i['valid_pct'] == pytest.approx(0.90, abs=0.01)


def test_hsr_sku_split_rules(hsr):
    sk = hsr.skus
    carried = sk[sk.Decision == 'Carry']
    assert (carried['Planned units'] >= carried['Min units']).all()
    # options with L and XL: those two sizes get at least 2 units
    op_lxl = carried.groupby('OptIdx').Size.apply(lambda s: {'LAR', 'XLR'} <= set(s))
    lx = carried[carried.OptIdx.isin(op_lxl[op_lxl].index) & carried.Size.isin(['LAR', 'XLR'])]
    assert (lx['Planned units'] >= 2).all()
    assert (sk.loc[sk.Decision == 'Drop', 'Planned units'] == 0).all()


def test_hsr_company_rule(prep, hsr):
    pl = pp.plan_store(prep, STORE, {**pp.PARAMS, 'hero_doh': 90})
    assert pl.info['carried'] == hsr.info['carried'] == 640
    assert pl.info['planned_units'] == pytest.approx(13400, abs=150)
    assert pl.info['days_on_hand'] == pytest.approx(71, abs=1.5)


def test_rule_comparison(hsr):
    t = pp.compare_rules(hsr, pp.PARAMS).set_index('Rule')
    assert t.loc['Recommended (hero 60)', 'Selected']
    assert t.loc['Restock', 'Planned units'] < t.loc['Recommended (hero 60)', 'Planned units'] \
        < t.loc['Company (hero 90)', 'Planned units']
    assert (t['Options carried'] == 640).all()


def test_settings_change_plan(prep, hsr):
    pl = pp.plan_store(prep, STORE, {**pp.PARAMS, 'carpet_area': 2000})
    assert pl.info['area_source'] == 'measured' and pl.info['option_cap'] == int(2000 * 1.75 // 8)
    pl = pp.plan_store(prep, STORE, {**pp.PARAMS, 'group_targets': {'Women Upper Wear': 0.15}})
    assert pl.info['slots']['Women Upper Wear'] > hsr.info['slots']['Women Upper Wear']


def test_network(prep):
    summ, skipped, plans = pp.plan_network(prep, pp.PARAMS)
    assert len(summ) == 86
    assert len(skipped) == 2
    assert summ['Options carried'].median() == pytest.approx(400, abs=40)
    assert not summ.Store.str.contains('^-$').any()
