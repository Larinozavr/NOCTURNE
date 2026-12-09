"""Operator features that can be verified without Windows or PySide6."""
from pathlib import Path
import ast
import sys
import tempfile
import pytest

SOURCE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SOURCE))
from engine import gather_packages, source_pdfs, diagnose
from setup_planner import assign_for_state, evaluate_order, plan_setups


def package(model, parts, i=1):
    return {'source':f'{model}.pdf','model':model,'package':i,'date':None,
            'parts':[(p,1) for p in parts]}


def test_planner_reorders_aba_and_reports_actions():
    pkgs=[package('A1',['A']),package('B',['B']),package('A2',['A'])]
    candidates={'A':{'M0101':0},'B':{'M0101':0}}
    result=plan_setups(pkgs,candidates)
    baseline=result['baseline'];better=result['recommended']
    assert baseline['replacements']==2
    assert better['replacements']==1
    assert better['loads']==1
    assert better['order'] in ([0,2,1],[1,0,2],[2,0,1],[2,1,0])
    assert sum(len(s['actions']) for s in better['steps'])==3


def test_assignment_keeps_preloaded_bunker_over_rank_preference():
    options={'A':{'M0101':0,'M0102':50},'B':{'M0101':0,'M0103':0}}
    pkg=package('AB',['A','B'])
    assigned=assign_for_state(pkg,options,{'M0102':'A','M0103':'B'})
    assert assigned=={'A':'M0102','B':'M0103'}
    assert all(a['action']=='сохранить' for a in evaluate_order([pkg],options,[0],
                    {'M0102':'A','M0103':'B'})['steps'][0]['actions'])


def test_matcher_never_double_loads_same_code_and_rejects_conflicts():
    options={'A':{'M0101':0,'M0102':0},'B':{'M0101':0,'M0102':0}}
    chosen=assign_for_state(package('P',['A','B']),options,{})
    assert len(set(chosen.values()))==2
    with pytest.raises(ValueError):
        assign_for_state(package('X',['A','B']),{'A':{'M0101':0},'B':{'M0101':0}}, {})


def test_sequencing_never_worsens_baseline():
    names=['A','B','C','B','A','D','C','A','D']
    pkgs=[package(f'Model{i}',[val]) for i,val in enumerate(names)]
    opts={name:{'M0101':0} for name in set(names)}
    result=plan_setups(pkgs,opts)
    base=result['baseline'];best=result['recommended']
    assert (best['replacements'],best['operations'])<=(base['replacements'],base['operations'])
    assert set(best['order'])==set(range(len(pkgs)))


def test_explicit_multifile_source_contains_only_chosen_pdfs():
    import fitz
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        pdfs=[]
        for name in ('one.pdf','two.pdf','not_selected.pdf'):
            doc=fitz.open();doc.new_page();path=root/name;doc.save(path);doc.close()
            pdfs.append(path)
        items=list(source_pdfs([str(pdfs[0]),str(pdfs[1])]))
        assert len(items)==2
        assert all(Path(p).resolve() in {pdfs[0],pdfs[1]} for p,_ in items)
        assert all(data.startswith(b'%PDF') for _,data in items)
        with pytest.raises(ValueError):
            list(source_pdfs([str(root)]))


def test_source_and_gui_integration_symbols():
    app=(SOURCE/'vampire_app.py').read_text(encoding='utf8')
    view=(SOURCE/'visual_map.py').read_text(encoding='utf8')
    tree=ast.parse(app)
    class_methods={n.name for cl in tree.body if isinstance(cl,ast.ClassDef) and cl.name=='MainWindow'
                   for n in cl.body if isinstance(n,ast.FunctionDef)}
    for name in ('browse_multiple_pdfs','show_planner','show_plan_result',
                 'export_setup_csv','toggle_service','toggle_sidebar','transfer_part','show_help'):
        assert name in class_methods
    assert 'self.map.partTransferred.connect(self.transfer_part)' in app
    assert 'zone.transferred.connect(self.partTransferred.emit)' in view
    assert 'QListWidget' in app
    assert 'QComboBox' in app
    assert 'parts_combo=QComboBox()' not in app
    assert 'self.new_part=QLineEdit()' not in app
    assert 'self.worker=ExportWorker(self.active_source(),' in app


def test_design_regions_unchanged_from_supplied_dxf():
    import json
    geo=json.loads((SOURCE/'dxf_geometry.json').read_text(encoding='utf8'))
    assert len(geo['bunker_regions'])==34
    assert geo['spirals_restored']==34
    assert all(len(v['spiral_path_ids'])==1 for v in geo['bunker_regions'].values())


def test_transfer_part_is_transactional_and_supports_multibunker_copy_move():
    from catalog_store import load_catalog, CatalogError
    from catalog_actions import copy_or_move_part
    cat=load_catalog(SOURCE.parent/'Бункеры_V2.xlsx')
    part=cat.bunkers['M0105'].parts[0]
    # Destination may already have this part; select a valid unoccupied target.
    destination=next(code for code,bunker in cat.bunkers.items()
                     if code!='M0105' and not any(p==part for p in bunker.parts))
    original=cat.bunkers['M0105'].parts.copy()
    draft,modified=copy_or_move_part(cat,part,'M0105',destination,move=False)
    assert modified
    assert cat.bunkers['M0105'].parts==original   # original never mutated
    assert any(p==part for p in draft.bunkers[destination].parts)
    assert any(p==part for p in draft.bunkers['M0105'].parts)
    moved,modified=copy_or_move_part(draft,part,'M0105',destination,move=True)
    assert modified
    assert not any(p==part for p in moved.bunkers['M0105'].parts)
    assert any(p==part for p in moved.bunkers[destination].parts)
    assert any(p==part for p in draft.bunkers['M0105'].parts)  # original still intact
    with pytest.raises(CatalogError):
        copy_or_move_part(cat,'НЕСУЩЕСТВУЮЩАЯ ДЕТАЛЬ','M0105',destination)
    assert cat.bunkers['M0105'].parts==original


def test_planning_cannot_change_production_excel_bunker_assignments():
    from catalog_store import load_catalog
    from engine import diagnose, partition_manual
    cat=load_catalog(SOURCE.parent/'Бункеры_V2.xlsx')
    # Choose two distinct parts with allowed bunkers in production catalog.
    a=cat.bunkers['M0105'].parts[0]
    b=cat.bunkers['M0110'].parts[0]
    pkgs=[package('A',[a]),package('B',[b]),package('Aagain',[a])]
    checked=diagnose(cat,pkgs)
    assert not checked['issues']
    machine,_=partition_manual(pkgs,cat.manual)
    fixed={i:ass for i,ass in enumerate(checked['assignments'])}
    proposed=plan_setups(machine,checked['candidates'],fixed_assignments=fixed)
    for step in proposed['recommended']['steps']:
        assert {a['part']:a['code'] for a in step['actions']}==fixed[step['index']]
    bad={i:dict(ass) for i,ass in fixed.items()}
    bad[0][a]='M9999'
    with pytest.raises(ValueError):
        plan_setups(machine,checked['candidates'],fixed_assignments=bad)
