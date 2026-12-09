"""Regression for status 100 drag sources without importing Qt on CI."""
from __future__ import annotations
import ast
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys

SOURCE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SOURCE))
from catalog_store import Catalog, CatalogError
from engine import normalize


def extract_method(class_name,method_name,env):
    tree=ast.parse((SOURCE/'vampire_app.py').read_text('utf8'))
    cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name==class_name)
    f=next(x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name==method_name)
    ns=dict(env)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[f],type_ignores=[])),'app snippet','exec'),ns)
    return ns[method_name]


def test_assign_from_status100_to_multiple_bunkers_transactional():
    original=Catalog()
    name='ТЕСТ 582 — шайба из категории без бункера'
    original.unassigned.append(name)
    messages=[]
    app=SimpleNamespace(draft=deepcopy(original), _recent_no_position=[], selected='M0101',
        parts_search=SimpleNamespace(clear=lambda:None),
        refresh_all=lambda:None,mark_diagnostics_dirty=lambda:None,
        note=messages.append)
    add_to=extract_method('MainWindow','add_to',{
        'normalize':normalize,'deepcopy':deepcopy,'CatalogError':CatalogError,
        'QMessageBox':SimpleNamespace(warning=lambda *args:(_ for _ in ()).throw(AssertionError(args))),
    })
    add_to(app,name,'M0101')
    assert app.draft.unassigned==[]
    assert app.draft.bunkers['M0101'].parts==[name]
    assert app._recent_no_position==[name]
    assert original.unassigned==[name]  # original not mutated
    add_to(app,name,'M0102')
    assert app.draft.bunkers['M0101'].parts==[name]
    assert app.draft.bunkers['M0102'].parts==[name]
    assert app._recent_no_position==[name]  # recent is not duplicated
    assert not app.draft.unassigned
    app.draft.validate()
    add_to(app,name,'M0102')
    assert app.draft.bunkers['M0102'].parts==[name]  # no duplicate


def test_popup_is_modeless_and_has_drag_enabled_source():
    text=(SOURCE/'vampire_app.py').read_text('utf8')
    tree=ast.parse(text)
    classes={c.name:c for c in tree.body if isinstance(c,ast.ClassDef)}
    assert 'NoPositionDialog' in classes
    assert 'fill_no_position_items' in [n.name for n in tree.body if isinstance(n,ast.FunctionDef)]
    clazz=classes['NoPositionDialog']
    init=next(n for n in clazz.body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
    src=ast.get_source_segment(text,init)
    assert 'self.setModal(False)' in src
    assert 'self.items = UnplacedList()' in src
    edit=next(n for n in classes['MainWindow'].body if isinstance(n,ast.FunctionDef) and n.name=='edit_unassigned')
    edit_src=ast.get_source_segment(text,edit)
    assert 'dlg.show()' in edit_src
    assert '.exec()' not in edit_src
    assert 'self.no_position_dialog' in edit_src
    build=next(n for n in classes['MainWindow'].body if isinstance(n,ast.FunctionDef) and n.name=='_build')
    build_src=ast.get_source_segment(text,build)
    assert 'self.no_position_shortlist=UnplacedList()' in build_src
    assert 'uv.addWidget(self.no_position_shortlist)' in build_src


def test_shortlist_shows_distinct_status_and_recent_draggable_original_names():
    tree=ast.parse((SOURCE/'vampire_app.py').read_text('utf8'))
    f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='fill_no_position_items')
    class Item:
        def __init__(self,text):self.text=text;self._data={};self.color=None;self.tooltip=None
        def setData(self,key,value):self._data[key]=value
        def data(self,key):return self._data[key]
        def setToolTip(self,val):self.tooltip=val
        def setForeground(self,val):self.color=val
    class Scroll:
        def __init__(self):self.n=0
        def value(self):return self.n
        def setValue(self,val):self.n=val
    class View:
        def __init__(self):self.items=[];self.selected=-1;self.sb=Scroll();self.vampire=True
        def currentItem(self):return self.item(self.selected) if self.selected>=0 else None
        def verticalScrollBar(self):return self.sb
        def blockSignals(self,x):pass
        def clear(self):self.items=[];self.selected=-1
        def addItem(self,item):self.items.append(item)
        def count(self):return len(self.items)
        def item(self,i):return self.items[i]
        def setCurrentRow(self,row):self.selected=row
    ns={'QListWidgetItem':Item,'Qt':SimpleNamespace(ItemDataRole=SimpleNamespace(UserRole=1)),
        'QBrush':lambda x:x,'QColor':lambda x:x}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[f],type_ignores=[])),'test snippet','exec'),ns)
    view=View()
    ns['fill_no_position_items'](view,['Шайба А','Проставка Б'],['Болт В'])
    assert [x.data(1) for x in view.items]==['Шайба А','Проставка Б','Болт В']
    assert view.items[0].text.startswith('●') and view.items[2].text.startswith('↗')
    view.setCurrentRow(1)
    ns['fill_no_position_items'](view,['Проставка Б'],['Шайба А','Болт В'])
    assert view.currentItem().data(1)=='Проставка Б'
    assert len(view.items)==3


def test_drag_sources_are_not_rebuilt_while_drag_is_active():
    s=(SOURCE/'vampire_app.py').read_text('utf8')
    assert 'self._drag_active=True' in s
    assert 'self._drag_active=False' in s
    assert "getattr(self.no_position_shortlist,'_drag_active',False)" in s
    assert "getattr(dlg.items,'_drag_active',False)" in s
    assert 'self._no_position_refresh_timer.start(100)' in s
