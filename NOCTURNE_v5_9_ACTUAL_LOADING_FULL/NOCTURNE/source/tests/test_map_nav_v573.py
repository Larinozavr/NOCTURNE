"""Regression tests for the v5.7.3 navigation fix, without installing Qt."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def method_from_source(name, env=None):
    file = ROOT / 'visual_map.py'
    tree = ast.parse(file.read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'BunkerView')
    fn = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)
    mod = ast.Module(body=[fn], type_ignores=[])
    ns = dict(env or {})
    exec(compile(ast.fix_missing_locations(mod), str(file), 'exec'), ns)
    return ns[name]


def test_new_dxf_coordinates_and_spirals_are_preserved():
    j = json.loads((ROOT / 'dxf_geometry.json').read_text(encoding='utf-8'))
    assert len(j['labels']) == 34
    assert len(j['paths']) >= 350
    assert j['bounds'][2] >= 20000
    assert j['manual_control']['closed']
    assert len(j['manual_control']['points']) >= 20
    # Geometry drawn via the ARC / ELLIPSE entities is still inside the map.
    assert sum(p.get('type') == 'ELLIPSE' for p in j['paths']) >= 20
    assert sum(p.get('type') == 'ARC' for p in j['paths']) >= 4


def test_zoom_relative_to_fit_scale_not_absolute_012():
    zoom = method_from_source('zoom')

    class View:
        _fit_scale = .050
        scale_factor = .050
        def __init__(self): self.current = .050
        def transform(self): return SimpleNamespace(m11=lambda: self.current)
        def scale(self, x, y): self.current *= x

    v = View()
    zoom(v, 1.2)
    assert .059 < v.current < .061  # previously blocked by target <0.12
    for _ in range(12): zoom(v, 1.2)
    assert v.current > .2
    for _ in range(100): zoom(v, 1.2)
    assert v.current <= v._fit_scale * 50.001
    for _ in range(150): zoom(v, 1/1.2)
    assert v.current >= v._fit_scale * .799


class Point:
    def __init__(self, x, y): self._x, self._y = x, y
    def __sub__(self, other): return Point(self._x-other._x, self._y-other._y)
    def manhattanLength(self): return abs(self._x) + abs(self._y)
    def x(self): return self._x
    def y(self): return self._y


class Event:
    def __init__(self, button, x, y):
        self._button = button
        self._point = Point(x, y)
        self.accepted = False
    def button(self): return self._button
    def position(self): return SimpleNamespace(toPoint=lambda: self._point)
    def accept(self): self.accepted = True


class Scrollbar:
    def __init__(self): self.value_ = 100
    def value(self): return self.value_
    def setValue(self, value): self.value_ = value


class BunkerHotspot:
    def __init__(self, code): self.code = code


class ManualAssemblyHotspot: pass


qt = SimpleNamespace(MouseButton=SimpleNamespace(LeftButton='left',MiddleButton='middle'), CursorShape=SimpleNamespace(ClosedHandCursor='hand'))
app = SimpleNamespace(startDragDistance=lambda: 6)


def make_state(item):
    state = SimpleNamespace()
    state._panning = False
    state._pan_armed = False
    state._panbutton = None
    state._press_item = None
    state._panpos = Point(0, 0)
    state._presspos = Point(0, 0)
    state._item = item
    state._hbar = Scrollbar()
    state._vbar = Scrollbar()
    state.itemAt = lambda pos: state._item
    state.horizontalScrollBar = lambda: state._hbar
    state.verticalScrollBar = lambda: state._vbar
    calls = []
    state.viewport = lambda: SimpleNamespace(
        setCursor=lambda value: calls.append(('cursor', value)),
        unsetCursor=lambda: calls.append(('unset',)),
    )
    selected, manual = [], []
    state.bunkerSelected = SimpleNamespace(emit=lambda val: selected.append(val))
    state.manualActivated = SimpleNamespace(emit=lambda: manual.append('manual'))
    return state, selected, manual


def test_drag_pan_over_bunker_and_click_still_selects():
    env = {'Qt': qt, 'QApplication': app, 'BunkerHotspot': BunkerHotspot,
           'ManualAssemblyHotspot': ManualAssemblyHotspot}
    press = method_from_source('mousePressEvent', env)
    move = method_from_source('mouseMoveEvent', env)
    release = method_from_source('mouseReleaseEvent', env)
    state, selected, _ = make_state(BunkerHotspot('M0101'))
    press(state, Event('left', 50, 50))
    move(state, Event('left', 70, 80))
    assert state._panning
    assert (state._hbar.value_, state._vbar.value_) == (80,70)
    release(state, Event('left', 70,80))
    assert not state._panning
    assert selected == []  # dragging must not select the bunker
    press(state, Event('left', 30, 30))
    release(state, Event('left', 30, 30))
    assert selected == ['M0101']


def test_click_manual_hotspot_after_navigation_change():
    env = {'Qt': qt, 'QApplication': app, 'BunkerHotspot': BunkerHotspot,
           'ManualAssemblyHotspot': ManualAssemblyHotspot}
    state, _, manual = make_state(ManualAssemblyHotspot())
    method_from_source('mousePressEvent',env)(state, Event('left', 45, 10))
    method_from_source('mouseReleaseEvent',env)(state, Event('left', 45, 10))
    assert manual == ['manual']


def test_screen_space_contrast_and_labels_are_configured():
    text = (ROOT / 'visual_map.py').read_text(encoding='utf-8')
    assert "QColor('#080808')" in text   # office drawing is nearly black
    assert 'self._office_pen.setCosmetic(True)' in text
    assert 'pen.setCosmetic(True)' in text
    # In v5.7.4 the labels belong to DXF geometry; no screen-space caption.
    assert "font.setPixelSize(75)" in text
    assert 'self._shape.addPath(self._body)' in text
    assert 'self._shape.addPath(self._plate)' in text
    assert 'self.hit_width = max(49.0, float(hit_width))' not in text
