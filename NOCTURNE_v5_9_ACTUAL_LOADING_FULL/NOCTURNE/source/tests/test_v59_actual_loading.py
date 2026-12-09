"""Production safeguards: actual bunker contents are separate from the catalog."""
import ast
import json
from copy import deepcopy
from pathlib import Path

import pytest

from actual_loading import (
    ActualLoadingError, blank, load, save, change, start_shift,
    initial_state, counts,
)
from catalog_store import CODES
from setup_planner import plan_setups


ROOT = Path(__file__).resolve().parents[1]


def test_all_34_start_unknown_and_planner_refuses_unknown():
    state=blank()
    assert set(state['bunkers']) == set(CODES)
    assert counts(state) == {'verified': 0, 'total': 34, 'loaded': 0, 'empty': 0, 'unchecked': 34}
    with pytest.raises(ActualLoadingError, match='M0101'):
        initial_state(state)


def test_operator_must_confirm_an_explicit_part_or_empty():
    state=blank()
    change(state,'M0101','Шайба 20',True)
    change(state,'M0102',None,True)
    assert state['bunkers']['M0101']['part'] == 'Шайба 20'
    assert state['bunkers']['M0101']['checked_at']
    assert counts(state)['loaded'] == 1
    assert counts(state)['empty'] == 1
    change(state,'M0101','Шайба 22',False)
    assert not state['bunkers']['M0101']['confirmed']
    assert state['bunkers']['M0101']['checked_at'] is None


def test_all_confirmed_initial_map_omits_verified_empty():
    state=blank()
    for code in CODES:
        change(state,code,None,True)
    change(state,'M0101','Болт A',True)
    change(state,'M0102','Гайка B',True)
    assert initial_state(state) == {'M0101':'Болт A','M0102':'Гайка B'}
    assert counts(state)['verified']==34
    assert counts(state)['empty']==32


def test_save_reload_and_backup_without_changing_catalog(tmp_path):
    path=tmp_path/'local'/'actual_loading.json'
    fake_workbook=tmp_path/'Бункеры_V2.xlsx'
    fake_workbook.write_bytes(b'catalog content stays untouched')
    original=fake_workbook.read_bytes()
    state=blank()
    change(state,'M1102','Шайба 20x8',True)
    save(state,path)
    assert load(path)['bunkers']['M1102']['part']=='Шайба 20x8'
    change(state,'M1102',None,True)
    save(state,path)
    assert load(path)['bunkers']['M1102']['part'] is None
    assert json.loads(path.with_suffix('.json.bak').read_text('utf-8'))['bunkers']['M1102']['part']=='Шайба 20x8'
    assert fake_workbook.read_bytes()==original


def test_new_shift_preserves_hints_but_revokes_all_confirmation():
    state=blank()
    for code in CODES:change(state,code,None,True)
    change(state,'M0101','Болт А',True)
    assert initial_state(state)['M0101']=='Болт А'
    start_shift(state)
    assert state['bunkers']['M0101']['part']=='Болт А'
    assert counts(state)['verified']==0
    with pytest.raises(ActualLoadingError):initial_state(state)


def test_corruption_is_not_silently_ignored(tmp_path):
    path=tmp_path/'actual_loading.json'
    path.write_text('{broken',encoding='utf8')
    with pytest.raises(ActualLoadingError):load(path)
    invalid=blank()
    invalid['bunkers'].pop('M1101')
    with pytest.raises(ActualLoadingError):save(invalid,path)
    assert path.read_text('utf8')=='{broken'


def test_unknown_bunker_refused():
    with pytest.raises(ActualLoadingError, match='Неизвестный бункер'):
        change(blank(),'M9999','Болт',True)


def test_planner_uses_confirmed_initial_fact_with_fixed_production_assignments():
    packages=[{'source':'test.pdf','model':'Карта A','package':1,'parts':[('Болт A',10)]}]
    candidates={'Болт A':{'M0101':0}}
    fixed={0:{'Болт A':'M0101'}}
    unconfirmed=plan_setups(packages,candidates,[0],fixed_assignments=fixed)
    with_fact=plan_setups(packages,candidates,[0],initial_state={'M0101':'Болт A'},fixed_assignments=fixed)
    assert unconfirmed['recommended']['loads']==1
    assert with_fact['recommended']['loads']==0
    assert with_fact['recommended']['replacements']==0
    assert with_fact['recommended']['steps'][0]['actions'][0]['action']=='сохранить'
    assert with_fact['recommended']['steps'][0]['actions'][0]['code']=='M0101'


def test_interface_wires_confirmations_and_badges_without_changing_engine():
    ui=(ROOT/'vampire_app.py').read_text('utf8')
    view=(ROOT/'visual_map.py').read_text('utf8')
    tree=ast.parse(ui)
    ast.parse(view)
    assert "QCheckBox('✓ Проверено оператором" in ui
    assert 'initial_state=initial_load,fixed_assignments=fixed' in ui
    assert 'self.map.set_actual_loading(self.actual_state)' in ui
    assert 'self.map.bunkerLoadingRequested.connect(self.open_actual_for_bunker)' in ui
    assert 'class ActualLoadingBadge' in view
    assert 'self.bunkerLoadingRequested.emit(item.parentItem().code)' in view
    assert 'setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations' not in view  # DXF lettering + marks scale with map
    assert len(json.loads((ROOT/'dxf_geometry.json').read_text('utf8'))['bunker_regions'])==34
