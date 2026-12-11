"""Theme-state regression tests that do not require Qt on the test machine."""
import ast
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).resolve().parents[1]


def method_from_source(file, class_name, name, env):
    tree = ast.parse((SOURCE / file).read_text(encoding='utf-8'))
    cls = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == class_name)
    fn = next(x for x in cls.body if isinstance(x, ast.FunctionDef) and x.name == name)
    module = ast.Module(body=[fn], type_ignores=[])
    ns = dict(env)
    exec(compile(ast.fix_missing_locations(module), str(SOURCE / file), 'exec'), ns)
    return ns[name]


class TextSink:
    def __init__(self):
        self.text = None

    def setText(self, value):
        self.text = value


class Settings:
    def __init__(self):
        self.saved = {}

    def setValue(self, key, value):
        self.saved[key] = value


def test_switch_and_save_gui_theme():
    class App:
        sheet = None
        def setStyleSheet(self, text):
            self.sheet = text

    app = App()
    mapped = []
    env = {
        'THEMES': {'vampire': 'Вампирская', 'office': 'Счётовод в гипсе', 'forest': 'Лесная'},
        'QApplication': SimpleNamespace(instance=lambda: app),
        'STYLE_OFFICE': 'OFFICE_STYLESHEET',
        'STYLE_FOREST': 'FOREST_STYLESHEET',
        'DEFAULT_THEME': 'forest',
        'STYLE_VAMPIRE': 'VAMPIRE_STYLESHEET',
    }
    apply_theme = method_from_source('vampire_app.py', 'MainWindow', 'apply_theme', env)
    state = SimpleNamespace(
        _theme='vampire',
        map=SimpleNamespace(set_theme=lambda value: mapped.append(value)),
        brand=TextSink(), version_text=TextSink(), settings=Settings(),
    )
    apply_theme(state, 'office')
    assert state._theme == 'office'
    assert app.sheet == 'OFFICE_STYLESHEET'
    assert mapped[-1] == 'office'
    assert state.settings.saved == {'ui_theme': 'office'}
    assert 'Комплектовка' in state.brand.text

    apply_theme(state, 'vampire', persist=False)
    assert state.settings.saved == {'ui_theme': 'office'}
    assert mapped[-1] == 'vampire'
    assert app.sheet == 'VAMPIRE_STYLESHEET'
    assert 'BLOOD MAP' in state.brand.text

    apply_theme(state, 'forest')
    assert state._theme == 'forest'
    assert app.sheet == 'FOREST_STYLESHEET'
    assert mapped[-1] == 'forest'
    assert state.settings.saved == {'ui_theme': 'forest'}

    apply_theme(state, 'invalid', persist=False)
    assert state._theme == 'forest'
    assert app.sheet == 'FOREST_STYLESHEET'


def test_recolor_map_does_not_change_layout_or_zoom():
    class Item:
        def __init__(self):
            self.office = False
            self.color = None
            self.text = None
            self.visible = None
            self.redraws = 0
            self.label_item = None
        def setPen(self, val):self.pen = val
        def setVisible(self, val):self.visible = val
        def setDefaultTextColor(self, val):self.color = val
        def setPlainText(self, val):self.text = val
        def update(self):self.redraws += 1

    class Map:
        setThemeMethod = method_from_source('visual_map.py', 'BunkerView', 'set_theme',
          {'QColor': str, 'QPen': lambda *args: args})
        def setBackgroundBrush(self, color):self.background = color

    state = Map()
    state.scale_factor = 0.35
    state._glow = Item()
    state._stroke = Item()
    state._silver_pen = 'silver'
    state._office_pen = 'black'
    state._forest_pen = 'olive'
    state.manual_caption = Item()
    state._banner = Item()
    state.manual_hotspot = Item()
    state.tiles = {'M0101': Item(), 'M1102': Item()}
    state.viewport = lambda: SimpleNamespace(update=lambda: None)
    state.setThemeMethod('office')
    assert state._glow.visible is False
    assert state._stroke.pen == ('black',)
    assert state._theme == 'office'
    assert all(tile.office for tile in state.tiles.values())
    assert state.manual_hotspot.office
    assert state.scale_factor == 0.35
    state.setThemeMethod('forest')
    assert state._theme == 'forest'
    assert state._glow.visible is False
    assert state._stroke.pen == ('olive',)
    assert all(tile.forest for tile in state.tiles.values())
    assert state.manual_hotspot.forest
    assert state.scale_factor == 0.35

    state.setThemeMethod('vampire')
    assert state._glow.visible is True
    assert all(not tile.office and not tile.forest for tile in state.tiles.values())
    assert not state.manual_hotspot.forest
    assert state.scale_factor == 0.35
