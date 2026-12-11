#!/usr/bin/env python3
"""NOCTURNE v5.6 · PDF source diagnostics and native combobox arrows."""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import html,sys,traceback,tempfile,zipfile,csv
from PySide6.QtCore import Qt, QSettings, QThread, Signal, QMimeData, QTimer, QUrl, QMargins, QSize
from PySide6.QtGui import QDrag, QFont, QColor, QBrush, QDesktopServices
from PySide6.QtWidgets import (QApplication,QMainWindow,QDialog,QFileDialog,QLabel,QLineEdit,
    QPushButton,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QFrame,QTextEdit,QListWidget,
    QListWidgetItem,QComboBox,QSplitter,QMessageBox,QAbstractItemView,QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView, QCheckBox)
from catalog_store import (CODES,load_catalog,ensure_editable,save_catalog,
                           split_names,diff_catalog,CatalogError)
from engine import gather_packages,diagnose,execute,normalize,CatalogGapError,_fix_zip_name,partition_manual
from visual_map import BunkerView
from source_status import describe_sources, package_problem_index
from setup_planner import plan_setups
from catalog_actions import copy_or_move_part
from actual_loading import (ActualLoadingError, blank as blank_actual, load as load_actual,
                            save as save_actual, change as change_actual,
                            start_shift as start_actual_shift, counts as actual_counts,
                            initial_state as actual_initial_state, default_file as actual_file)

ROOT=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent.parent
STYLE_VAMPIRE='''
* {font-family:"Segoe UI",Arial; font-size:12px; color:#EFDDE6;}
QWidget,QMainWindow,QDialog {background:#100B10;}
QFrame#Card {background:#21131E; border:1px solid #573047; border-radius:11px;}
QLabel#Brand {font-family:Georgia; font-size:26px; font-weight:bold; color:#F5D8E3;}
QLabel#Section {font-weight:bold; font-size:14px; color:#F2C5D4;}
QLabel#Muted {color:#AF8A9B;}
QLabel#Status {color:#F1B6C8; font-weight:bold;}
QLineEdit,QTextEdit,QListWidget,QComboBox {background:#180F19; border:1px solid #593349; border-radius:7px; padding:6px; selection-background-color:#9D3558;}
QLineEdit:focus,QListWidget:focus {border-color:#B9476D;}
QPushButton {background:#402036; border:1px solid #81465F; border-radius:7px; padding:8px 10px; font-weight:600;}
QPushButton:hover {background:#672941; border-color:#D06D8A;}
QPushButton:disabled {color:#7A6670; background:#211720; border-color:#392832;}
QPushButton#Primary {background:#A32B51; color:#FFFFFF; border:1px solid #E56B8E; font-weight:bold;}
QPushButton#Primary:hover {background:#BA375E;}
QScrollBar:vertical {width:9px; background:#160E16;}
QScrollBar::handle:vertical {background:#704058;border-radius:3px;}
QScrollBar:horizontal {height:10px; background:#160E16;}
QScrollBar::handle:horizontal {background:#704058;border-radius:3px;}
QSplitter::handle {background:#392132; width:6px;}
QComboBox QAbstractItemView {background:#21131E; selection-background-color:#71354D;}
QToolTip {background:#FFFFFF; color:#101214; border:1px solid #9DA5B1; padding:6px;}
QTabWidget#SideTabs::pane {border:1px solid #573047; background:#21131E; border-radius:8px;}
QTabBar::tab {background:#241421; color:#CFAFBE; padding:11px 8px; border:1px solid #573047; border-bottom:0; min-width:78px;}
QTabBar::tab:selected {background:#71334D; color:#FFFFFF; font-weight:bold;}
QTabBar::tab:hover {background:#50253B;}
QListWidget::item {padding:5px 4px; color:#EFDDE6;}
QListWidget::item:selected {background:#71334D; color:#FFFFFF;}
'''

# Windows 11 inspired modern light surface; office key remains for saved preferences.
STYLE_OFFICE = """
* {font-family: "Segoe UI", Arial; font-size: 12px; color: #253248;}
QWidget, QMainWindow, QDialog {background: #F2F5FA; color: #253248;}
QFrame#Card {background: #FFFFFF; border: 1px solid #D7DFE9; border-radius: 12px;}
QLabel#Brand {font-family: "Segoe UI"; font-size: 22px; font-weight: 700; color: #233954;}
QLabel#Section {font-weight: 700; font-size: 13px; color: #315170;}
QLabel#Muted {color: #69778D;}
QLabel#Status {color: #315170; font-weight: 700; border-radius: 9px; padding: 8px 12px;}
QLineEdit, QTextEdit, QListWidget, QComboBox, QTableWidget {
    background: #FFFFFF; color: #243247; border: 1px solid #CED8E5;
    border-radius: 8px; padding: 6px; selection-background-color: #CDE1FA;
    selection-color: #1C2C42;
}
QLineEdit:focus, QListWidget:focus, QComboBox:focus, QTableWidget:focus {border-color: #2C72C5;}
QPushButton {background: #E8EEF7; color: #274465; border: 1px solid #CBDAEA;
    border-radius: 8px; padding: 8px 10px; font-weight: 600;}
QPushButton:hover {background: #D8E8FA; border-color: #8FB7E6;}
QPushButton:pressed {background: #C5DDF5;}
QPushButton:disabled {color: #9BA7B6; background: #EDF0F4; border-color: #DEE3E9;}
QPushButton#Primary {background: #2368AF; color: #FFFFFF; border-color: #1D5F9F; font-weight: 700;}
QPushButton#Primary:hover {background: #1A5797;}
QScrollBar:vertical {width: 11px; background: #F2F5FA;}
QScrollBar::handle:vertical {background: #ADBFD4; border-radius: 5px;}
QScrollBar:horizontal {height: 11px; background: #F2F5FA;}
QScrollBar::handle:horizontal {background: #ADBFD4; border-radius: 5px;}
QSplitter::handle {background: #DBE5F0; width: 7px;}
QComboBox QAbstractItemView {background: #FFFFFF; selection-background-color: #D4E6FA;}
QToolTip {background: #FFFFFF; color: #233247; border: 1px solid #9AB4D3; padding: 6px;}
QTabWidget#SideTabs::pane {border:1px solid #D7DFE9; background:#FFFFFF; border-radius:9px;}
QTabBar::tab {background:#E9EFF7; color:#36516E; padding:12px 9px; border:1px solid #CDD8E6;
    border-bottom:0; min-width:78px;}
QTabBar::tab:selected {background:#FFFFFF; color:#1665B5; font-weight:700;}
QTabBar::tab:hover {background:#DCEAF9;}
QListWidget::item {padding: 6px 4px; color:#253248;}
QListWidget::item:selected {background:#D5E6FA; color:#1D3655;}
QTableWidget {gridline-color:#E0E7F0;}
QHeaderView::section {background:#ECF2F9; color:#2B4868; padding:7px; border:0; font-weight:700;}
"""
# Small Win11 touches for the dark identity too, without replacing its look.
STYLE_VAMPIRE += """
QLabel#Status {border-radius:9px; padding:8px 12px;}
QTableWidget {background:#180F19; border:1px solid #593349; border-radius:8px;
    gridline-color:#533248; selection-background-color:#813750;}
QHeaderView::section {background:#402036; padding:7px; border:0;}
"""
STYLE_FOREST = STYLE_OFFICE + """
* {color:#26382A;}
QWidget, QMainWindow, QDialog {background:#F0EEE1; color:#26382A;}
QFrame#Card {background:#FAF8EE; border-color:#CCC5AA;}
QLabel#Brand {font-family: Georgia, serif; color:#234B35;}
QLabel#Section, QLabel#Status {color:#31563A;}
QLabel#Muted {color:#596450;}
QLineEdit, QTextEdit, QListWidget, QComboBox, QTableWidget {
    background:#FFFDF4; color:#26382A; border-color:#C3C7AF;
    selection-background-color:#D5E4C5; selection-color:#213D29;
}
QLineEdit:focus, QListWidget:focus, QComboBox:focus, QTableWidget:focus {border-color:#527B50;}
QPushButton {background:#E9DEC8; color:#4D3B29; border-color:#C9B48F;}
QPushButton:hover {background:#DFD1B5; border-color:#9A7D54;}
QPushButton:pressed {background:#D2BE9D;}
QPushButton:disabled {color:#676A5A; background:#EBE9DE; border-color:#D6D3C3;}
QPushButton#Primary {background:#315B3D; color:#FFFFFF; border-color:#24482F;}
QPushButton#Primary:hover {background:#264A32;}
QPushButton#Primary:pressed {background:#1D3B28;}
QScrollBar:vertical, QScrollBar:horizontal {background:#EAE7D9;}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {background:#A3AB88;}
QSplitter::handle {background:#D8D3BF;}
QComboBox QAbstractItemView {background:#FFFDF4; selection-background-color:#D5E4C5;}
QToolTip {background:#FFF8E5; color:#433520; border-color:#BCA47A;}
QTabWidget#SideTabs::pane {background:#FAF8EE; border-color:#CCC5AA;}
QTabBar::tab {background:#E7DECA; color:#4D3B29; border-color:#C9B48F;}
QTabBar::tab:hover {background:#DED4B9;}
QTabBar::tab:selected {background:#D6E4C7; color:#234B35; border-color:#A9B899;}
QListWidget::item {color:#26382A;}
QListWidget::item:selected {background:#D5E4C5; color:#213D29;}
QTableWidget {gridline-color:#DFDECE;}
QHeaderView::section {background:#E5E9D6; color:#31563A;}
"""

THEMES = {
    'vampire': 'Вампирская',
    'office': 'Светлая · Windows 11',
    'forest': 'Лесная',
}


def label(text,kind='Muted'):
    l=QLabel(text);l.setObjectName(kind);l.setWordWrap(True);return l

def button(text,callback,primary=False):
    b=QPushButton(text);b.setObjectName('Primary' if primary else '')
    b.clicked.connect(callback);return b

class UnplacedList(QListWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self._drag_active=False
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setDragEnabled(True);self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setAlternatingRowColors(False)
    def startDrag(self,actions):
        item=self.currentItem()
        if item is None:return
        part=item.data(Qt.ItemDataRole.UserRole)
        if not part:return
        mime=QMimeData();mime.setData('application/x-nocturne-part',str(part).encode('utf-8'))
        d=QDrag(self);d.setMimeData(mime)
        self._drag_active=True
        try:
            d.exec(Qt.DropAction.CopyAction)
        finally:
            self._drag_active=False

class BunkerPartsList(QListWidget):
    """Visible bunker details; copy-drag by default, Shift-drop moves.

    Qt's built-in row-moving is intentionally disabled: the catalog must be
    modified only through one validated draft transaction.
    """
    transferRequested = Signal(str, str, str, bool)

    def __init__(self, code, parent=None):
        super().__init__(parent)
        self.bunker_code = code
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.setAlternatingRowColors(False)

    def fill(self, parts):
        selected = self.currentItem().data(Qt.ItemDataRole.UserRole) if self.currentItem() else None
        self.clear()
        for part in parts:
            item = QListWidgetItem(part)
            item.setData(Qt.ItemDataRole.UserRole, part)
            self.addItem(item)
        if selected:
            for ix in range(self.count()):
                if self.item(ix).data(Qt.ItemDataRole.UserRole) == selected:
                    self.setCurrentRow(ix)
                    break

    def startDrag(self, actions):
        item = self.currentItem()
        if item is None:
            return
        part = item.data(Qt.ItemDataRole.UserRole)
        if not part:
            return
        mime = QMimeData()
        mime.setData('application/x-nocturne-part', str(part).encode('utf-8'))
        mime.setData('application/x-nocturne-source-code', self.bunker_code.encode('utf-8'))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction,
                  Qt.DropAction.CopyAction)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat('application/x-nocturne-part'):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat('application/x-nocturne-part'):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        try:
            part = bytes(event.mimeData().data('application/x-nocturne-part')).decode('utf-8').strip()
            source = bytes(event.mimeData().data('application/x-nocturne-source-code')).decode('utf-8').strip()
        except UnicodeError:
            event.ignore()
            return
        if part and source and source != self.bunker_code:
            move = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self.transferRequested.emit(part, source, self.bunker_code, move)
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

class ManualDialog(QDialog):
    def __init__(self,items,parent=None):
        super().__init__(parent)
        self.setWindowTitle('Ручная докомплектовка')
        self.resize(560,420)
        lay=QVBoxLayout(self)
        lay.addWidget(label('РУЧНАЯ ДОКОМПЛЕКТОВКА','Section'))
        lay.addWidget(label('Эти позиции хранятся в справочнике отдельным списком и не участвуют в автоматическом распределении по бункерам.', 'Muted'))
        self.list=QListWidget(); self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        for val in items:
            it=QListWidgetItem(val); it.setFlags(it.flags()|Qt.ItemFlag.ItemIsEditable); self.list.addItem(it)
        lay.addWidget(self.list,1)
        row=QHBoxLayout(); self.entry=QLineEdit(); self.entry.setPlaceholderText('Название детали для ручной докомплектовки')
        row.addWidget(self.entry,1); row.addWidget(button('+ Добавить',self.add_item)); row.addWidget(button('Удалить выбранную',self.remove_item)); lay.addLayout(row)
        controls=QHBoxLayout(); controls.addStretch(); controls.addWidget(button('Отмена',self.reject)); controls.addWidget(button('Принять',self.accept,True)); lay.addLayout(controls)
    def add_item(self):
        name=self.entry.text().strip()
        if not name:return
        for i in range(self.list.count()):
            if normalize(self.list.item(i).text())==normalize(name):
                self.entry.clear(); return
        it=QListWidgetItem(name); it.setFlags(it.flags()|Qt.ItemFlag.ItemIsEditable); self.list.addItem(it); self.entry.clear()
    def remove_item(self):
        row=self.list.currentRow()
        if row>=0:self.list.takeItem(row)
    def values(self):
        vals=[]; seen=set()
        for i in range(self.list.count()):
            text=self.list.item(i).text().strip()
            key=normalize(text)
            if text and key not in seen:
                vals.append(text); seen.add(key)
        return vals

class NoPositionDialog(QDialog):
    """Non-modal drag source for status-100 parts (main map remains active)."""
    addRequested = Signal(str)
    removeRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setModal(False)
        self.setWindowTitle('NOCTURNE · Нет позиции (№ 100)')
        self.resize(480, 480)
        lay = QVBoxLayout(self)
        lay.addWidget(label('ДЕТАЛИ БЕЗ БУНКЕРА · № 100', 'Section'))
        lay.addWidget(label('Зажми ЛКМ на детали и перетащи её на нужный бункер карты. '
                            'Окно не блокирует карту. Недавно назначенные можно '
                            'перетаскивать ещё раз в другие бункеры.', 'Muted'))
        self.counter = label('Нет позиций', 'Muted')
        lay.addWidget(self.counter)
        self.items = UnplacedList()
        self.items.setMinimumHeight(210)
        lay.addWidget(self.items, 1)
        row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setPlaceholderText('Название детали без бункера')
        self.entry.returnPressed.connect(self._add)
        row.addWidget(self.entry, 1)
        row.addWidget(button('+ Добавить', self._add))
        lay.addLayout(row)
        bottom = QHBoxLayout()
        bottom.addWidget(button('Удалить выбранную из «нет позиции»', self._remove))
        bottom.addStretch()
        bottom.addWidget(button('Закрыть', self.close))
        lay.addLayout(bottom)

    def _add(self):
        name = self.entry.text().strip()
        if name:
            self.addRequested.emit(name)
            self.entry.clear()

    def _remove(self):
        item = self.items.currentItem()
        if item:
            self.removeRequested.emit(str(item.data(Qt.ItemDataRole.UserRole)))

    def fill(self, unassigned, recent):
        """Only status-100 positions count as unassigned; recent are drag-only."""
        fill_no_position_items(self.items, unassigned, recent)
        self.counter.setText(f'Без бункера: {len(unassigned)} · недавно назначены: {len(recent)}')


def fill_no_position_items(view, unassigned, recent):
    """Populate any drag-enabled list with live no-position and recent parts."""
    current = view.currentItem()
    selected = str(current.data(Qt.ItemDataRole.UserRole)) if current else None
    scroll = view.verticalScrollBar().value()
    view.blockSignals(True)
    view.clear()
    for part in unassigned:
        item = QListWidgetItem('●  ' + part)
        item.setData(Qt.ItemDataRole.UserRole, part)
        item.setToolTip('Без бункера (№ 100). Перетащи на карту для назначения.')
        view.addItem(item)
    if recent:
        # This is not status 100. The assignment is already in the draft.
        for part in recent:
            item = QListWidgetItem('↗  ' + part)
            item.setData(Qt.ItemDataRole.UserRole, part)
            item.setToolTip('Уже назначена в бункер. Перетащи ещё раз, если нужна в другом.')
            item.setForeground(QBrush(QColor('#73D69D' if getattr(view, 'vampire', True) else '#247247')))
            view.addItem(item)
    if selected:
        for row in range(view.count()):
            if str(view.item(row).data(Qt.ItemDataRole.UserRole)) == selected:
                view.setCurrentRow(row)
                break
    view.verticalScrollBar().setValue(scroll)
    view.blockSignals(False)


class PinnedBunkerPopup(QDialog):
    def __init__(self, code, parts, parent=None):
        super().__init__(parent, Qt.WindowType.Tool)
        self.code=code
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowTitle(f'Сравнение · {code}')
        self.resize(420,360)
        lay=QVBoxLayout(self)
        head=QHBoxLayout(); self.title=label(f'Бункер {code}','Section'); head.addWidget(self.title,1)
        self.toggle_btn=button('Свернуть', self.toggle_body); self.close_btn=button('Закрыть', self.close)
        head.addWidget(self.toggle_btn); head.addWidget(self.close_btn); lay.addLayout(head)
        self.body=BunkerPartsList(code)
        lay.addWidget(self.body,1)
        lay.addWidget(label('Перетащи деталь в другой бункер или на карту. Shift при отпускании — переместить, без Shift — добавить копию.', 'Muted'))
        self.set_parts(parts)
    def set_parts(self,parts):
        self.title.setText(f'Бункер {self.code} ({len(parts)} поз.)')
        self.body.fill(parts)
    def toggle_body(self):
        visible=not self.body.isVisible()
        self.body.setVisible(visible)
        self.toggle_btn.setText('Свернуть' if visible else 'Развернуть')

class ExportWorker(QThread):
    message=Signal(str);done=Signal(object);failure=Signal(str)
    def __init__(self,src,cat,out):
        super().__init__();self.src=src;self.cat=cat;self.out=out
    def run(self):
        try:self.done.emit(execute(self.src,self.cat,self.out,log=self.message.emit))
        except Exception:self.failure.emit(traceback.format_exc())

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('NOCTURNE v5.9 — Фактическая загрузка')
        self.resize(1580,930);self.setMinimumSize(1100,690)
        self.settings=QSettings('GachiCAM','NOCTURNE_V5')
        self._theme=str(self.settings.value('ui_theme', 'vampire'))
        if self._theme not in THEMES: self._theme='vampire'
        self.base=None;self.draft=None;self.catalog_file=None
        self.packages=[];self.problems=[];self.preview=None
        self.selected='M0101';self.current_issues=[];self.worker=None
        self._loading_parts=False
        self.pdf_source_rows=[]
        self._opened_pdf_dir=None
        self.analyzed_input=None
        self.part_focus=''
        self.frozen_popups={}
        self.no_position_dialog=None
        self._recent_no_position=[]  # assigned during this session; available for additional drops
        self._no_position_refresh_timer=QTimer(self)
        self._no_position_refresh_timer.setSingleShot(True)
        self._no_position_refresh_timer.timeout.connect(self._render_no_position_lists)
        self.source_files=[]  # explicit PDFs chosen by operator; no unrelated subfolders
        self._right_sizes=None
        self._recheck_timer=QTimer(self)
        self._recheck_timer.setSingleShot(True)
        self._recheck_timer.timeout.connect(self._delayed_recheck)
        self.actual_loading_error = ''
        self._actual_ui_lock = False
        try:
            self.actual_state = load_actual()
        except (ActualLoadingError, OSError) as exc:
            # Never silently overwrite corrupted observations with an empty plan.
            self.actual_state = blank_actual()
            self.actual_loading_error = str(exc)
        self._build()
        self.apply_theme(self._theme, persist=False)
        path=self.settings.value('catalog',str(ROOT/'Бункеры_V2.xlsx'))
        if not Path(path).exists():
            path=str(ROOT/'Бункеры_V2.xlsx')
            if not Path(path).exists() and getattr(sys,'frozen',False):
                bundled=Path(getattr(sys,'_MEIPASS',ROOT))/'Бункеры_V2.xlsx'
                if bundled.is_file():
                    import shutil
                    try:shutil.copy2(bundled,path)
                    except OSError:pass
        self.path_catalog.setText(path)
        self.path_input.setText(self.settings.value('input',''))
        self.path_output.setText(self.settings.value('output',str(Path.home()/'Documents')))
        try:self.load_registry()
        except Exception as e:self.note('Справочник пока не загружен: '+str(e))
        self.refresh_actual_ui()
        if self.actual_loading_error:
            QMessageBox.critical(self, 'База фактической загрузки недоступна',
                'Не удалось прочитать сохранённую раскладку. Её НЕ перезаписывали.\n\n'
                +self.actual_loading_error + '\n\nПроверь файл: '+str(actual_file()))
        if bool(self.settings.value('service_expanded',False,type=bool)) or not self.path_input.text():
            self.toggle_service()
        QTimer.singleShot(0,self.map.fit_all)

    def _build(self):
        center=QWidget();self.setCentralWidget(center)
        outer=QVBoxLayout(center);outer.setContentsMargins(16,12,16,12);outer.setSpacing(9)
        top=QHBoxLayout();outer.addLayout(top)
        self.brand=label('◈  N O C T U R N E  /  BLOOD MAP','Brand');top.addWidget(self.brand,1)
        self.version_text=label('v5.9 · 34 бункера');self.version_text.setWordWrap(False);top.addWidget(self.version_text)
        top.addWidget(label('ТЕМА:'))
        self.theme_selector=QComboBox()
        self.theme_selector.setMinimumWidth(185)
        for key,name in THEMES.items():self.theme_selector.addItem(name,key)
        idx=self.theme_selector.findData(self._theme)
        self.theme_selector.setCurrentIndex(max(idx,0))
        self.theme_selector.currentIndexChanged.connect(self.change_theme)
        top.addWidget(self.theme_selector)
        top.addWidget(button('❔ Справка', self.show_help))

        self.service_toggle=button('▸  ФАЙЛЫ И НАСТРОЙКИ', self.toggle_service)
        self.service_toggle.setMaximumWidth(280)
        outer.addWidget(self.service_toggle,0,Qt.AlignmentFlag.AlignLeft)
        paths=QFrame();paths.setObjectName('Card');pv=QGridLayout(paths);pv.setContentsMargins(13,11,13,11)
        self.path_input=QLineEdit();self.path_input.setPlaceholderText('PDF, ZIP или папка PDF')
        self.path_input.textEdited.connect(self.clear_multi_selection)
        self.path_catalog=QLineEdit();self.path_catalog.setPlaceholderText('Рабочий справочник XLSX')
        self.path_output=QLineEdit();self.path_output.setPlaceholderText('Папка для программ')
        for row,(title,edit,kind) in enumerate([('СПЕЦИФИКАЦИИ',self.path_input,'src'),('СПРАВОЧНИК',self.path_catalog,'cat'),('РЕЗУЛЬТАТЫ',self.path_output,'out')]):
            pv.addWidget(label(title,'Section'),row,0)
            pv.addWidget(edit,row,1)
            pv.addWidget(button('Обзор',lambda _=False,k=kind:self.browse(k)),row,2)
            if kind=='src':
                src_buttons=QHBoxLayout()
                src_buttons.addWidget(button('Несколько PDF',self.browse_multiple_pdfs))
                src_buttons.addWidget(button('Папка',self.browse_pdf_dir))
                pv.addLayout(src_buttons,row,3)
            if kind=='cat':pv.addWidget(button('Загрузить',self.load_registry),row,3)
        pv.setColumnStretch(1,1)
        self.service_paths=paths
        outer.addWidget(paths)
        self.service_paths.setVisible(False)

        actions=QHBoxLayout();outer.addLayout(actions)
        self.analyze_btn=button('01  АНАЛИЗ PDF',self.analyze,True);actions.addWidget(self.analyze_btn)
        self.save_btn=button('02  СОХРАНИТЬ ЧЕРНОВИК',self.save_draft);actions.addWidget(self.save_btn)
        self.export_btn=button('03  СОЗДАТЬ EXCEL',self.export,True);actions.addWidget(self.export_btn)
        self.plan_btn=button('04  ПЛАН ПЕРЕНАЛАДОК',self.show_planner);actions.addWidget(self.plan_btn)
        actions.addStretch()
        self.status=label('●  ГОТОВ К РАБОТЕ','Status');self.status.setWordWrap(False);actions.addWidget(self.status)


        split=QSplitter(Qt.Orientation.Horizontal);outer.addWidget(split,1)
        left=QFrame();left.setObjectName('Card');ll=QVBoxLayout(left);ll.setContentsMargins(10,10,10,10);ll.setSpacing(8)
        line=QHBoxLayout();line.addWidget(label('КАРТА БУНКЕРОВ','Section'))
        line.addStretch()
        self.package_select=QComboBox(left);self.package_select.setMinimumWidth(195)
        self.package_select.addItem('Все бункеры')
        self.package_select.setToolTip('Выбери пакет машинной сборки для просмотра занятых и конфликтующих бункеров. Стрелка справа открывает список.')
        self.package_select.currentIndexChanged.connect(self.refresh_map)
        # Legacy selection state is retained for PDF diagnostics but has no
        # visible widget and takes no space in the map toolbar.
        self.package_select.hide()
        line.addWidget(button('−',lambda:self.map.zoom(1/1.25)))
        line.addWidget(button('+',lambda:self.map.zoom(1.25)))
        line.addWidget(button('Вся схема',self.map_fit))
        self.actual_map_btn=button('☑ ФАКТ ЗАГРУЗКИ 0/34',self.show_actual_tab)
        self.actual_map_btn.setToolTip('Открыть подтверждение фактического содержимого 34 бункеров')
        line.addWidget(self.actual_map_btn)
        self.side_toggle=button('◧ Скрыть панель',self.toggle_sidebar)
        line.addWidget(self.side_toggle)
        ll.addLayout(line)
        self.map=BunkerView();ll.addWidget(self.map,1)
        self.map.bunkerSelected.connect(self.select_bunker)
        self.map.bunkerLoadingRequested.connect(self.open_actual_for_bunker)
        self.map.bunkerInspect.connect(self.open_pinned_popup)
        self.map.partDropped.connect(self.drop_part)
        self.map.partTransferred.connect(self.transfer_part)
        self.map.manualActivated.connect(self.edit_manual)
        ll.addWidget(label('Колесо или +/− — масштаб  ·  зажми ЛКМ/СКМ и потяни в любом месте — сдвиг  ·  короткий щелчок — выбрать бункер  ·  ПКМ — карточка'))
        split.addWidget(left)

        right=QTabWidget();self.sidebar=right;self.main_split=split
        right.setObjectName('SideTabs');right.setMinimumWidth(345);right.setDocumentMode(False)
        unbox=QFrame();unbox.setObjectName('Card');uv=QVBoxLayout(unbox);uv.setContentsMargins(12,12,12,12)
        hdr=QHBoxLayout();hdr.addWidget(label('НЕРАЗМЕЩЁННЫЕ','Section'));hdr.addStretch()
        self.filter=QComboBox();self.filter.addItems(['Все','Неизвестные','Без бункера','Конфликты'])
        self.filter.currentIndexChanged.connect(self.refresh_issues)
        hdr.addWidget(self.filter);uv.addLayout(hdr)
        self.unassigned_btn=button('БЕЗ БУНКЕРА · 0    ▸ Открыть окно',self.edit_unassigned)
        uv.addWidget(self.unassigned_btn)
        uv.addWidget(label('БЕЗ БУНКЕРА — перетащи детали на карту', 'Muted'))
        self.no_position_shortlist=UnplacedList()
        self.no_position_shortlist.setMinimumHeight(72)
        self.no_position_shortlist.setMaximumHeight(150)
        self.no_position_shortlist.setToolTip('Позиции № 100 и недавно назначенные. Перетащи на бункер.')
        self.no_position_shortlist.hide()
        uv.addWidget(self.no_position_shortlist)
        self.no_position_recent_hint=label('↗ — недавно назначено, можно добавить в другой бункер', 'Muted')
        self.no_position_recent_hint.setVisible(False)
        uv.addWidget(self.no_position_recent_hint)
        self.issue_counter=label('Сначала выполни анализ PDF');uv.addWidget(self.issue_counter)
        self.sources_btn=button('ИСХОДНЫЕ PDF',self.show_pdf_sources);self.sources_btn.setMinimumHeight(36);uv.addWidget(self.sources_btn)
        self.issues=UnplacedList();self.issues.setMinimumHeight(120)
        uv.addWidget(self.issues,1)
        uv.addWidget(button('⇢  В РУЧНУЮ ДОКОМПЛЕКТОВКУ  (выбранная деталь)',self.add_selected_to_manual))
        right.addTab(unbox, 'НЕРАЗМЕЩЁННЫЕ')

        editbox=QFrame();editbox.setObjectName('Card');ev=QVBoxLayout(editbox);ev.setContentsMargins(12,12,12,12);ev.setSpacing(7)
        ec=QHBoxLayout();self.current_title=label('БУНКЕР M0101','Section');ec.addWidget(self.current_title,1)
        ec.addWidget(button('POP-UP',self.show_bunker_popup));ev.addLayout(ec)
        self.parts_search=QLineEdit();self.parts_search.setPlaceholderText('Поиск по допустимым деталям…')
        self.parts_search.textChanged.connect(self.refresh_parts);ev.addWidget(self.parts_search)
        self.parts_list=BunkerPartsList(self.selected)
        self.parts_list.currentItemChanged.connect(self.part_selected)
        self.parts_list.transferRequested.connect(self.transfer_part)
        ev.addWidget(self.parts_list,1)
        ev.addWidget(label('Все допустимые детали видны постоянно. Перенос из бункера: Shift+перетаскивание. Обычное — добавить также в другой.', 'Muted'))
        ev.addWidget(button('Удалить выбранную из бункера',self.remove_part))
        right.addTab(editbox, 'БУНКЕР')

        factbox=QFrame();factbox.setObjectName('Card')
        fv=QVBoxLayout(factbox);fv.setContentsMargins(12,12,12,12);fv.setSpacing(8)
        fv.addWidget(label('ФАКТИЧЕСКАЯ ЗАГРУЗКА', 'Section'))
        self.actual_summary=label('Проверено: 0/34','Muted');fv.addWidget(self.actual_summary)
        self.actual_selected_label=label('БУНКЕР M0101', 'Section');fv.addWidget(self.actual_selected_label)
        fv.addWidget(label('СЕЙЧАС ЗАГРУЖЕНО (фактически на станке):', 'Muted'))
        self.actual_part_combo=QComboBox()
        self.actual_part_combo.setMinimumHeight(36)
        self.actual_part_combo.currentIndexChanged.connect(self.actual_choice_changed)
        fv.addWidget(self.actual_part_combo)
        self.actual_confirm=QCheckBox('✓ Проверено оператором — состояние соответствует действительности')
        self.actual_confirm.toggled.connect(self.actual_confirmation_changed)
        fv.addWidget(self.actual_confirm)
        self.actual_checked_time=label('Статус: ещё не проверено','Muted')
        fv.addWidget(self.actual_checked_time)
        fv.addWidget(label('Нажми значок на бункере, чтобы открыть его факт. ✓ — загружено, ∅ — подтверждён пустым, ? — не проверен. Смена выбранной детали сбрасывает галочку.', 'Muted'))
        fv.addWidget(label('БЫСТРЫЙ ОБЗОР ВСЕХ БУНКЕРОВ', 'Section'))
        self.actual_list=QListWidget()
        self.actual_list.currentRowChanged.connect(self.actual_row_selected)
        fv.addWidget(self.actual_list,1)
        self.actual_start_btn=button('↻ НАЧАТЬ ПРОВЕРКУ НОВОЙ СМЕНЫ',self.reset_actual_confirmations)
        fv.addWidget(self.actual_start_btn)
        self.actual_store_hint=label('Факт хранится отдельно от справочника. Планирование не изменяет загрузку.', 'Muted')
        self.actual_store_hint.setToolTip(str(actual_file()))
        fv.addWidget(self.actual_store_hint)
        self.actual_tab_index=right.addTab(factbox, 'ФАКТ ЗАГРУЗКИ')

        draftbox=QFrame();draftbox.setObjectName('Card');dv=QVBoxLayout(draftbox);dv.setContentsMargins(12,11,12,11)
        dv.addWidget(label('ЧЕРНОВИК ИЗМЕНЕНИЙ','Section'))
        drafthead=QHBoxLayout();drafthead.addWidget(button('Отменить правку',self.undo_one));drafthead.addWidget(button('Отменить всё',self.discard_draft));dv.addLayout(drafthead)
        self.draft_counter=label('Без изменений');dv.addWidget(self.draft_counter)
        self.draft_list=QListWidget();self.draft_list.setMinimumHeight(100);self.draft_list.itemDoubleClicked.connect(lambda *_:self.undo_one())
        dv.addWidget(self.draft_list,1);right.addTab(draftbox, 'ЧЕРНОВИК')
        split.addWidget(right);split.setSizes([1030,470]);split.setStretchFactor(0,3)
        self._right_sizes=[1030,470]
        logline=QHBoxLayout();logline.addWidget(label('ЖУРНАЛ','Section'));logline.addStretch()
        logline.addWidget(button('Очистить',lambda:self.log.clear()))
        outer.addLayout(logline)
        self.log=QTextEdit();self.log.setReadOnly(True);self.log.setFixedHeight(92)
        outer.addWidget(self.log)
        self.note('NOCTURNE v5.9: оператор подтверждает фактическую загрузку всех 34 бункеров перед расчётом переналадок.')

    def change_theme(self, *_):
        theme=self.theme_selector.currentData()
        self.apply_theme(theme)

    def apply_theme(self, theme, persist=True):
        if theme not in THEMES:theme='vampire'
        self._theme=theme
        if theme == 'forest':
            stylesheet = STYLE_FOREST
        elif theme == 'office':
            stylesheet = STYLE_OFFICE
        else:
            stylesheet = STYLE_VAMPIRE
        QApplication.instance().setStyleSheet(stylesheet)
        self.map.set_theme(theme)
        if getattr(self,'draft',None) and hasattr(self,'no_position_shortlist'):
            self.update_no_position_lists()
        if hasattr(self,'status'):
            self.set_status(self.status.text(), getattr(self, '_status_state', 'idle'))
        if hasattr(self, 'actual_list'):
            self.refresh_actual_ui()
        if theme in ('office', 'forest'):
            self.brand.setText('NOCTURNE  |  Комплектовка')
            self.version_text.setText('v5.9 · 34 бункера')
        else:
            self.brand.setText('◈  N O C T U R N E  /  BLOOD MAP')
            self.version_text.setText('v5.9 · DXF · 34 бункера')
        if persist:self.settings.setValue('ui_theme',theme)
        if hasattr(self,'sources_btn') and self.packages: self.refresh_source_status()

    def map_fit(self):self.map.fit_all()
    def toggle_service(self):
        expanded=not self.service_paths.isVisible()
        self.service_paths.setVisible(expanded)
        self.service_toggle.setText(('▾' if expanded else '▸')+'  ФАЙЛЫ И НАСТРОЙКИ')
        self.settings.setValue('service_expanded', expanded)

    def toggle_sidebar(self):
        if self.sidebar.isVisible():
            sizes=self.main_split.sizes()
            if len(sizes)==2 and sizes[1]>0:self._right_sizes=sizes
            self.sidebar.hide()
            self.side_toggle.setText('◨ Показать панель')
        else:
            self.sidebar.show()
            self.main_split.setSizes(self._right_sizes or [1030,470])
            self.side_toggle.setText('◧ Скрыть панель')

    def invalidate_analysis(self):
        self._recheck_timer.stop()
        self.packages=[];self.preview=None;self.problems=[]
        self.analyzed_input=None;self.pdf_source_rows=[]
        self.package_select.blockSignals(True)
        self.package_select.clear();self.package_select.addItem('Все бункеры')
        self.package_select.blockSignals(False)
        self.refresh_issues();self.refresh_source_status();self.refresh_map()
        self.export_btn.setEnabled(False)
        self.set_status('●  НУЖЕН АНАЛИЗ', 'idle')

    def clear_multi_selection(self, *_):
        self.source_files=[]
        self.invalidate_analysis()

    def browse_multiple_pdfs(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Выбери нужные PDF (Ctrl/Shift — несколько)',
            str(Path.home()),'PDF-спецификации (*.pdf)')
        if not paths:return
        self.source_files=list(dict.fromkeys(str(Path(s).resolve()) for s in paths))
        self.path_input.setText(f'Выбрано PDF: {len(self.source_files)}')
        self.path_input.setToolTip('\n'.join(self.source_files))
        self.settings.setValue('input','')
        self.invalidate_analysis()

    def active_source(self):
        return list(self.source_files) if self.source_files else self.path_input.text().strip().strip('"')

    def set_status(self, message, state='idle'):
        colors={
            'vampire':{'ok':('#133721','#70E2A0'),'error':('#491A2C','#FF9AA9'),
                       'busy':('#4F381B','#FFE0A2'),'idle':('#321D2B','#F1C1D0')},
            'office':{'ok':('#DDF5E7','#176A39'),'error':('#FDE5E5','#A02A35'),
                      'busy':('#FFF1D8','#865A0A'),'idle':('#E1ECF9','#29547F')},
            'forest': {'ok':('#DCEAD1','#245136'),'error':('#F4DED3','#8B352A'),
                       'busy':('#F3E4C5','#67451E'),'idle':('#E5E9D6','#31563A')},
        }
        bg,fg=colors[self._theme].get(state, colors[self._theme]['idle'])
        self._status_state = state
        self.status.setText(message)
        self.status.setStyleSheet(f'QLabel#Status {{background:{bg};color:{fg};'
                                  'border-radius:9px;padding:8px 12px;font-weight:700;}')

    def show_help(self):
        dlg=QDialog(self)
        dlg.setWindowTitle('NOCTURNE · Быстрый старт')
        dlg.resize(790,570)
        lay=QVBoxLayout(dlg)
        lay.addWidget(label('КАК РАБОТАТЬ С NOCTURNE','Section'))
        help_text=QTextEdit();help_text.setReadOnly(True)
        help_text.setPlainText(
            '1. Открой «ФАЙЛЫ И НАСТРОЙКИ». Выбери XLSX справочник, нужные PDF '
            '(кнопка «Несколько PDF», Ctrl/Shift) и папку результатов.\n\n'
            '2. Нажми «01 АНАЛИЗ PDF». Красный статус — конфликт бункеров, '
            'жёлтый — неизвестные детали. По кнопке «ИСХОДНЫЕ PDF» доступны источники.\n\n'
            '3. Во вкладке «НЕРАЗМЕЩЁННЫЕ» перетаскивай детали прямо на карту. '
            'Под кнопкой «БЕЗ БУНКЕРА» сразу видны детали № 100. '
            'Нажатие кнопки откроет немодальное окно: из него тоже можно '
            'перетаскивать детали на карту. После назначения строка отмечается ↗ '
            'и остаётся доступной для назначения в другие бункеры.\n\n'
            '4. Нажми бункер на схеме — справа во вкладке «БУНКЕР» всегда виден '
            'полный список деталей. ПКМ по бункеру открывает отдельное окно. '
            'Перетащи из списка или окна в другой бункер: обычный drag добавит '
            'разрешённое назначение, Shift+drag перенесёт его из исходного.\n\n'
            '5. Во вкладке «ФАКТ ЗАГРУЗКИ» выбери бункер, укажи, что физически лежит '
            'в нём (или «ПУСТО»), и поставь галочку «Проверено оператором». '
            'Повтори для 34 бункеров. Зелёная галочка на карте означает подтверждённую деталь, '
            'синее ∅ — проверенный пустой бункер, ? — не проверено. '
            'В новую смену нажми «НАЧАТЬ ПРОВЕРКУ НОВОЙ СМЕНЫ».\n\n'
            '6. Проверь «ЧЕРНОВИК» и нажми «02 СОХРАНИТЬ ЧЕРНОВИК». '
            'До сохранения производственный Excel заблокирован.\n\n'
            '7. Устрани все конфликты и неизвестные позиции. Только после полной '
            'проверки создавай производственные файлы кнопкой «03 СОЗДАТЬ EXCEL».\n\n'
            '8. «04 ПЛАН ПЕРЕНАЛАДОК» — после проверки всех 34 бункеров выбери карты и получи предложенный '
            'порядок загрузки бункеров с CSV-отчётом. Назначения точно совпадают с программами Excel; план рекомендательный; '
            'начальная загрузка берётся из подтверждённого факта.\n\n'
            'СХЕМА: колесо — масштаб; удерживать ЛКМ и двигать — панорама; '
            'ПКМ по бункеру — список; «Вся схема» — исходный масштаб.\n\n'
            'ПОМНИ: перед выпуском Excel сверь реальные загрузки бункеров '
            'с производством. Планировщик не заменяет проверку станка.')
        lay.addWidget(help_text,1)
        manual_pdf=ROOT/'Документация'/'Руководство_оператора_v5_7_1.pdf'
        foot=QHBoxLayout()
        if manual_pdf.is_file():
            foot.addWidget(button('Открыть подробное руководство (предыдущий интерфейс)',
                   lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(manual_pdf.resolve())))))
        foot.addStretch()
        foot.addWidget(button('Закрыть',dlg.accept))
        lay.addLayout(foot)
        dlg.exec()

    def browse(self,kind):
        if kind=='src':
            path,_=QFileDialog.getOpenFileName(self,'Выбери PDF либо ZIP',str(Path.home()),'PDF и ZIP (*.pdf *.zip);;Все файлы (*)')
            if path:self.source_files=[];self.path_input.setText(path);self.invalidate_analysis()
        elif kind=='cat':
            path,_=QFileDialog.getOpenFileName(self,'Выбери справочник',str(Path.home()),'Excel (*.xlsx *.xls)')
            if path:self.path_catalog.setText(path)
        elif kind=='out':
            path=QFileDialog.getExistingDirectory(self,'Папка результатов',self.path_output.text() or str(Path.home()))
            if path:self.path_output.setText(path)
    def browse_pdf_dir(self):
        path=QFileDialog.getExistingDirectory(self,'Папка со спецификациями',self.path_input.text() if Path(self.path_input.text()).is_dir() else str(Path.home()))
        if path:self.source_files=[];self.path_input.setText(path);self.invalidate_analysis()
    def note(self,message):
        from datetime import datetime
        stamp='#666666' if self._theme=='office' else '#B45778'
        self.log.append(f'<span style="color:{stamp}">[{datetime.now():%H:%M:%S}]</span>  '+html.escape(str(message)))
    def _delayed_recheck(self):
        if self.draft and self.packages:
            self.recheck()

    def mark_diagnostics_dirty(self):
        if self.packages:
            self.set_status('●  ПРОВЕРКА ЧЕРНОВИКА', 'busy')
            self.export_btn.setEnabled(False)
            self._recheck_timer.start(4000)

    def changes(self):
        if not self.base or not self.draft:return []
        return diff_catalog(self.base,self.draft)
    def load_registry(self):
        raw=self.path_catalog.text().strip().strip('"')
        if not raw:return
        if self.changes():
            if QMessageBox.question(self,'Несохранённые изменения','Отменить текущий черновик и загрузить другой справочник?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        try:
            filepath,migrated=ensure_editable(raw)
            cat=load_catalog(filepath)
        except Exception as e:QMessageBox.critical(self,'Ошибка справочника',str(e));return
        self.catalog_file=filepath;self.path_catalog.setText(str(filepath))
        self.base=cat;self.draft=deepcopy(cat)
        self._recent_no_position.clear()
        if self.no_position_dialog is not None:
            self.no_position_dialog.close()
        self.settings.setValue('catalog',str(filepath))
        self.note(('Справочник мигрирован в построчную базу (оригинал сохранён): ' if migrated else 'Загружен справочник: ')+str(filepath))
        self.note(f'Записи: {sum(len(b.parts) for b in cat.bunkers.values())} в физических бункерах · {len(cat.manual)} вручную · {len(cat.unassigned)} без бункера')
        self.refresh_all()
        self.refresh_actual_ui()
        if self.packages:self.recheck()
    def open_actual_for_bunker(self, code):
        self.select_bunker(code)
        self.show_actual_tab()

    def show_actual_tab(self):
        """Make actual-state entry unmistakable even when the sidebar is hidden."""
        if not self.sidebar.isVisible():
            self.toggle_sidebar()
        self.sidebar.setCurrentIndex(self.actual_tab_index)
        self.refresh_actual_editor()

    def _persist_actual(self, edited_state):
        if self.actual_loading_error:
            QMessageBox.critical(self,'Факт загрузки',
                'Локальная база повреждена и доступна только для чтения.\n'+self.actual_loading_error)
            return False
        try:
            save_actual(edited_state)
        except (OSError, ActualLoadingError) as exc:
            QMessageBox.critical(self,'Ошибка записи фактической загрузки',str(exc))
            self.refresh_actual_ui()
            return False
        self.actual_state=edited_state
        self.refresh_actual_ui()
        return True

    def actual_choice_changed(self, *_):
        if self._actual_ui_lock or self.actual_loading_error:
            return
        datum=self.actual_part_combo.currentData()
        if datum == '__choose__':
            return
        part=None if datum == '__empty__' else datum
        updated=deepcopy(self.actual_state)
        change_actual(updated,self.selected,part,False)
        if self._persist_actual(updated):
            self.note(f'ФАКТ {self.selected}: выбор {part or "ПУСТО"}, нужно подтвердить')

    def actual_confirmation_changed(self, checked):
        if self._actual_ui_lock or self.actual_loading_error:
            return
        datum=self.actual_part_combo.currentData()
        if checked and datum == '__choose__':
            self._actual_ui_lock=True
            self.actual_confirm.setChecked(False)
            self._actual_ui_lock=False
            QMessageBox.information(self, 'Факт загрузки',
                'Сначала выбери физически загруженную деталь или «ПУСТО».')
            return
        if datum == '__choose__':
            # There is no confirmed part to uncheck in this case.
            return
        part=None if datum == '__empty__' else datum
        updated=deepcopy(self.actual_state)
        change_actual(updated,self.selected,part,checked)
        if self._persist_actual(updated):
            self.note(f'ФАКТ {self.selected}: '+ ('ПОДТВЕРЖДЕНО — '+str(part or 'ПУСТО') if checked else 'подтверждение снято'))

    def actual_row_selected(self,row):
        if self._actual_ui_lock or row<0 or row>=len(CODES):
            return
        self.select_bunker(CODES[row])

    def refresh_actual_editor(self):
        if not hasattr(self, 'actual_part_combo'):
            return
        self._actual_ui_lock=True
        try:
            code=self.selected
            item=self.actual_state['bunkers'][code]
            self.actual_selected_label.setText(f'БУНКЕР {CODES.index(code)+1:02d} · {code}')
            self.actual_part_combo.clear()
            self.actual_part_combo.addItem('— Выбери фактическую загрузку —','__choose__')
            self.actual_part_combo.addItem('ПУСТО — подтвердить галочкой','__empty__')
            parts=self.draft.bunkers[code].parts if self.draft else []
            saved=item['part']
            if saved and all(normalize(saved)!=normalize(part) for part in parts):
                self.actual_part_combo.addItem('⚠ Не в справочнике: '+saved,saved)
            for part in parts:
                self.actual_part_combo.addItem(part,part)
            index=0
            if item['confirmed'] or saved is not None:
                target='__empty__' if saved is None else saved
                idx=self.actual_part_combo.findData(target)
                if idx>=0:index=idx
            self.actual_part_combo.setCurrentIndex(index)
            self.actual_confirm.setChecked(bool(item['confirmed']))
            self.actual_confirm.setEnabled(not self.actual_loading_error)
            self.actual_part_combo.setEnabled(not self.actual_loading_error)
            status=('Подтверждено: '+ ('ПУСТО' if not saved else saved) +
                   ' · '+str(item.get('checked_at') or '')) if item['confirmed'] else (
                   'Не проверено на эту смену' + (' · предыдущая запись: '+saved if saved else ''))
            self.actual_checked_time.setText(status)
            self.actual_list.blockSignals(True)
            self.actual_list.setCurrentRow(CODES.index(code))
            self.actual_list.blockSignals(False)
        finally:
            self._actual_ui_lock=False

    def refresh_actual_ui(self):
        if not hasattr(self,'actual_list'):
            return
        summary=actual_counts(self.actual_state)
        self.actual_summary.setText(
            f'Проверено: {summary["verified"]}/{summary["total"]}   ·   '
            f'загружено: {summary["loaded"]}   ·   пусто: {summary["empty"]}')
        self.actual_map_btn.setText(f'☑ ФАКТ {summary["verified"]}/{summary["total"]}')
        self.actual_list.blockSignals(True)
        selected_row=CODES.index(self.selected)
        self.actual_list.clear()
        for code in CODES:
            entry=self.actual_state['bunkers'][code]
            if entry['confirmed']:
                glyph='✓' if entry['part'] else '∅'
                value=entry['part'] or 'ПУСТО'
                color='#187B42' if entry['part'] else '#3978B3'
            else:
                glyph='?'
                value=(entry['part']+' · не проверено') if entry['part'] else 'не проверено'
                color = {'office': '#768092', 'forest': '#55634B', 'vampire': '#B6A1AE'}[self._theme]
            row=QListWidgetItem(f'{glyph}  {code}  ·  {value}')
            row.setForeground(QBrush(QColor(color)))
            self.actual_list.addItem(row)
        self.actual_list.setCurrentRow(selected_row)
        self.actual_list.blockSignals(False)
        self.map.set_actual_loading(self.actual_state)
        self.refresh_actual_editor()

    def reset_actual_confirmations(self):
        if self.actual_loading_error:return
        if QMessageBox.question(self,'Проверка новой смены',
                'Снять ВСЕ 34 подтверждения фактической загрузки?\n\n'
                'Названия деталей останутся как подсказки, но перед следующим расчётом каждый бункер нужно будет проверить снова.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            return
        updated=deepcopy(self.actual_state)
        start_actual_shift(updated)
        if self._persist_actual(updated):
            self.note('ФАКТ: начата новая проверка смены — все 34 подтверждения сняты')

    def select_bunker(self,code):
        if code not in CODES:return
        self.selected=code;self.refresh_parts();self.refresh_map()
        self.refresh_actual_editor()
    def refresh_parts(self):
        if not self.draft:return
        b=self.draft.bunkers[self.selected]
        self.current_title.setText(f'БУНКЕР {CODES.index(self.selected)+1:02d} · {self.selected} ({len(b.parts)} поз.)')
        search=normalize(self.parts_search.text().strip())
        self.parts_list.bunker_code=self.selected
        self.parts_list.fill([p for p in b.parts if not search or search in normalize(p)])
        self.part_selected()

    def part_selected(self,*_):
        item=self.parts_list.currentItem()
        self.part_focus=str(item.data(Qt.ItemDataRole.UserRole)) if item else ''
        self.refresh_map()

    def show_bunker_popup(self):
        self.open_pinned_popup(self.selected)

    def open_pinned_popup(self,code=None):
        if not self.draft:return
        code=code or self.selected
        existing=self.frozen_popups.get(code)
        if existing is not None:
            existing.raise_(); existing.activateWindow(); return
        dlg=PinnedBunkerPopup(code,self.draft.bunkers[code].parts,self)
        dlg.body.transferRequested.connect(self.transfer_part)
        self.frozen_popups[code]=dlg
        def _cleanup(*_):
            if self.frozen_popups.get(code) is dlg:
                self.frozen_popups.pop(code,None)
        dlg.destroyed.connect(_cleanup)
        offset=34*(len(self.frozen_popups)-1)
        dlg.move(self.x()+160+offset,self.y()+120+offset)
        dlg.show()

    def add_to(self,name,code):
        if not self.draft:return
        name=name.strip()
        if not name or code not in self.draft.bunkers:return
        key=normalize(name)
        b=self.draft.bunkers[code]
        exists=any(normalize(name)==normalize(x) for x in b.parts)
        from_no_position=any(key==normalize(x) for x in self.draft.unassigned)
        if exists and not from_no_position:
            self.note(f'{code}: деталь уже есть в справочнике — {name}');return
        # Transactional edit: status 100 is removed only in the same draft that
        # receives its physical assignment. Other assignments stay untouched.
        updated=deepcopy(self.draft)
        if not exists:updated.bunkers[code].parts.append(name)
        updated.unassigned=[x for x in updated.unassigned if normalize(x)!=key]
        try:updated.validate()
        except CatalogError as exc:
            QMessageBox.warning(self,'Назначение отменено',str(exc));return
        self.draft=updated
        if from_no_position and key not in {normalize(x) for x in self._recent_no_position}:
            self._recent_no_position.append(name)
        self.selected=code;self.parts_search.clear()
        self.refresh_all();self.mark_diagnostics_dirty()
        self.note(f'ЧЕРНОВИК: {name} → {code}')
    def drop_part(self,name,code):self.add_to(name,code)
    def transfer_part(self, name, source, target, move=False):
        if not self.draft:
            return
        try:
            new_draft, changed=copy_or_move_part(self.draft,name,source,target,move)
        except CatalogError as exc:
            QMessageBox.warning(self,'Перенос отменён',str(exc))
            return
        if not changed:
            self.note(f'{target}: такое назначение уже существует — {name}')
            return
        self.draft=new_draft
        self.selected=target
        self.parts_search.clear()
        self.refresh_all()
        self.mark_diagnostics_dirty()
        self.note(f'ЧЕРНОВИК: {source} → {target}: {name} ({"перенос" if move else "копия"})')

    def remove_part(self):
        if not self.draft:return
        item=self.parts_list.currentItem()
        name=str(item.data(Qt.ItemDataRole.UserRole)).strip() if item else ''
        if not name:return
        b=self.draft.bunkers[self.selected]
        b.parts=[x for x in b.parts if normalize(x)!=normalize(name)]
        self.part_focus=''
        self.refresh_all();self.mark_diagnostics_dirty()
        self.note(f'ЧЕРНОВИК: удалено из {self.selected}: {name}')
    def add_selected_to_manual(self):
        if not self.draft:return
        item=self.issues.currentItem()
        if item is None:
            QMessageBox.information(self,'Неразмещённая деталь','Сначала выбери позицию в списке неразмещённых.')
            return
        name=str(item.data(Qt.ItemDataRole.UserRole)).strip()
        if not name:return
        if any(normalize(name)==normalize(x) for x in self.draft.manual):
            self.note('Эта деталь уже предусмотрена для ручной докомплектовки.')
            return
        self.draft.manual.append(name)
        self.draft.unassigned=[x for x in self.draft.unassigned if normalize(x)!=normalize(name)]
        self.note(f'ЧЕРНОВИК · РУЧНАЯ ДОКОМПЛЕКТОВКА: {name}')
        self.refresh_all();self.mark_diagnostics_dirty()

    def edit_manual(self):
        if not self.draft:return
        dlg=ManualDialog(self.draft.manual,self)
        if dlg.exec():
            self.draft.manual=dlg.values()
            used={normalize(x) for x in self.draft.manual}
            self.draft.unassigned=[x for x in self.draft.unassigned if normalize(x) not in used]
            self.note(f'ЧЕРНОВИК: ручная докомплектовка обновлена, позиций: {len(self.draft.manual)}')
            self.refresh_all();self.mark_diagnostics_dirty()

    def edit_unassigned(self):
        """Non-modal list: drag to the map while this window stays open."""
        if not self.draft:return
        dlg=self.no_position_dialog
        if dlg is not None:
            dlg.raise_();dlg.activateWindow();return
        dlg=NoPositionDialog(self)
        self.no_position_dialog=dlg
        dlg.addRequested.connect(self.add_no_position)
        dlg.removeRequested.connect(self.remove_no_position)
        def clear_ref(*_):
            if self.no_position_dialog is dlg:self.no_position_dialog=None
        dlg.destroyed.connect(clear_ref)
        # Place the tool above the right part of the window, not over the map.
        dlg.move(self.x()+max(0,self.width()-dlg.width()-45),self.y()+110)
        dlg.fill(self.draft.unassigned,self._recent_no_position)
        self.update_no_position_lists()
        dlg.show()

    def add_no_position(self, name):
        if not self.draft:return
        name=name.strip();key=normalize(name)
        if not key:return
        if any(normalize(x)==key for x in self.draft.unassigned):return
        updated=deepcopy(self.draft)
        updated.unassigned.append(name)
        try:updated.validate()
        except CatalogError as exc:
            QMessageBox.warning(self,'Нельзя добавить в «нет позиции»',str(exc));return
        self.draft=updated
        self.refresh_all();self.mark_diagnostics_dirty()
        self.note(f'ЧЕРНОВИК: добавлено в «нет позиции»: {name}')

    def remove_no_position(self, name):
        if not self.draft:return
        key=normalize(name)
        if not any(normalize(x)==key for x in self.draft.unassigned):
            QMessageBox.information(self,'Уже распределено',
                'Эта деталь уже назначена в бункер. Удалить назначение можно '
                'во вкладке «Бункер» или через черновик.')
            return
        updated=deepcopy(self.draft)
        updated.unassigned=[x for x in updated.unassigned if normalize(x)!=key]
        try:updated.validate()
        except CatalogError as exc:
            QMessageBox.warning(self,'Не удалось удалить',str(exc));return
        self.draft=updated
        self.refresh_all();self.mark_diagnostics_dirty()
        self.note(f'ЧЕРНОВИК: удалено из «нет позиции»: {name}')

    def update_no_position_lists(self):
        """Defer UI rebuild until after a QDrag has returned to the event loop."""
        if self.draft:
            self._no_position_refresh_timer.start(120)

    def _render_no_position_lists(self):
        if not self.draft:return
        dlg=self.no_position_dialog
        if (getattr(self.no_position_shortlist,'_drag_active',False)
                or (dlg is not None and getattr(dlg.items,'_drag_active',False))):
            # QDrag.exec runs a nested event loop. A timer alone is NOT enough:
            # the operator may hold the drag longer than its delay.
            self._no_position_refresh_timer.start(100)
            return
        assigned_keys={normalize(x) for b in self.draft.bunkers.values() for x in b.parts}
        unassigned_keys={normalize(x) for x in self.draft.unassigned}
        recent=[name for name in self._recent_no_position
                if normalize(name) in assigned_keys and normalize(name) not in unassigned_keys]
        self._recent_no_position=recent
        self.no_position_shortlist.vampire=self._theme=='vampire'
        fill_no_position_items(self.no_position_shortlist,self.draft.unassigned,recent)
        self.no_position_shortlist.setVisible(bool(self.draft.unassigned or recent))
        self.no_position_recent_hint.setVisible(bool(recent))
        dlg=self.no_position_dialog
        if dlg is not None:
            dlg.items.vampire=self._theme=='vampire'
            dlg.fill(self.draft.unassigned,recent)

    def refresh_draft(self):
        changes=self.changes()
        self.draft_list.clear()
        for sign,code,part in changes:
            item=QListWidgetItem(f'{sign}  {code}   {part}');item.setData(Qt.ItemDataRole.UserRole,(sign,code,part));self.draft_list.addItem(item)
        self.draft_counter.setText(f'Изменений: {len(changes)}  ·  ручных позиций: {len(self.draft.manual)}  ·  не сохранены в Excel' if changes else f'Без изменений — ручная докомплектовка: {len(self.draft.manual)}')
        self.save_btn.setEnabled(bool(changes))
        self.export_btn.setEnabled(not bool(changes) and bool(self.packages) and not bool(self.problems))
        self.unassigned_btn.setText(f'БЕЗ БУНКЕРА · {len(self.draft.unassigned)}    ▸ Открыть окно')
        self.update_no_position_lists()
        self.refresh_map()
    def refresh_all(self):
        if not self.draft:return
        self.refresh_parts();self.refresh_draft();self.map.refresh_tooltips(self.draft)
        for code,dlg in list(self.frozen_popups.items()):
            if dlg is not None: dlg.set_parts(self.draft.bunkers[code].parts)
    def undo_one(self):
        if not self.draft:return
        item=self.draft_list.currentItem()
        if item is None:return
        sign,code,part=item.data(Qt.ItemDataRole.UserRole)
        if code=='[БЕЗ БУНКЕРА]':
            if sign=='+':self.draft.unassigned=[s for s in self.draft.unassigned if normalize(s)!=normalize(part)]
            elif sign=='-' and not any(normalize(s)==normalize(part) for s in self.draft.unassigned):self.draft.unassigned.append(part)
        elif code=='[РУЧНАЯ]':
            if sign=='+': self.draft.manual=[s for s in self.draft.manual if normalize(s)!=normalize(part)]
            elif sign=='-' and not any(normalize(s)==normalize(part) for s in self.draft.manual): self.draft.manual.append(part)
        else:
            old=self.base.bunkers[code]
            target=self.draft.bunkers[code]
            if sign=='+':target.parts=[s for s in target.parts if normalize(s)!=normalize(part)]
            elif sign=='-' and not any(normalize(s)==normalize(part) for s in target.parts):target.parts.append(part)
            elif sign=='~':target.comment=old.comment
        self.note(f'ОТМЕНА ПРАВКИ: {sign} {code} {part}')
        self.refresh_all();self.mark_diagnostics_dirty()

    def discard_draft(self):
        if not self.changes():return
        if QMessageBox.question(self,'Отменить изменения','Удалить все несохранённые правки?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.draft=deepcopy(self.base);self.refresh_all();self.recheck();self.note('Черновик очищен.')
    def save_draft(self):
        if not self.draft or not self.changes():return
        try:self.draft.validate()
        except Exception as e:QMessageBox.critical(self,'Некорректный черновик',str(e));return
        changes=self.changes()
        lines='\n'.join(f'{s} {code}  {part}' for s,code,part in changes[:40])
        if len(changes)>40:lines+=f'\n... и ещё {len(changes)-40}'
        if QMessageBox.question(self,'Подтвердить запись в Excel',
                f'Сохранить {len(changes)} изменений в:\n{self.catalog_file}\n\n{lines}\n\nБудет создана резервная копия.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        try:
            save_catalog(self.draft,self.catalog_file,backup=True)
            self.base=deepcopy(self.draft);self.note('Сохранено в Excel. Резервная копия создана.')
            self.refresh_all();self.recheck()
        except Exception as e:QMessageBox.critical(self,'Ошибка записи Excel',str(e))
    def analyze(self):
        src=self.active_source()
        if not self.draft:QMessageBox.warning(self,'Справочник','Загрузи справочник.');return
        if not src or (isinstance(src,str) and not Path(src).exists()) or (isinstance(src,list) and not all(Path(p).is_file() for p in src)):
            QMessageBox.warning(self,'Спецификации','Не удалось найти выбранные PDF/ZIP/папку.');return
        self.settings.setValue('input',src if isinstance(src,str) else '')
        self.set_status('●  АНАЛИЗ...', 'busy');QApplication.processEvents()
        try:
            self.packages,count=gather_packages(src,self.note)
            self.analyzed_input=src
            self.note(f'Прочитано {count} PDF; пакетов машинной сборки: {len(self.packages)}')
            self.package_select.blockSignals(True);self.package_select.clear();self.package_select.addItem('Все бункеры')
            for p in self.packages:
                short=p['model'][:44]+' · пакет '+str(p['package'])
                self.package_select.addItem(short)
            self.package_select.blockSignals(False)
            self.recheck()
        except Exception as e:
            self.packages=[];self.preview=None;self.problems=[];self.analyzed_input=None;self.refresh_issues();self.refresh_source_status()
            self.set_status('●  ОШИБКА','error');QMessageBox.critical(self,'Ошибка чтения PDF',str(e))
    def recheck(self):
        if not self.draft or not self.packages:return
        try:
            self.preview=diagnose(self.draft,self.packages)
            self.problems=self.preview['issues']
            self.refresh_issues();self.refresh_map();self.refresh_source_status()
            self.set_status('●  ПРОБЛЕМ: '+str(len(self.problems)) if self.problems else '●  ВСЁ РАСПРЕДЕЛЕНО',
                            'error' if self.problems else 'ok')
            self.export_btn.setEnabled(not self.problems and not self.changes())
        except Exception as e:self.note('Ошибка повторной проверки: '+str(e))
    def refresh_source_status(self):
        """Build a per-source report and mark individual packages in the selector."""
        self.pdf_source_rows=describe_sources(self.packages,self.problems)
        conflicts=sum(r['status']=='conflict' for r in self.pdf_source_rows)
        unknown=sum(r['status']=='unknown' for r in self.pdf_source_rows)
        total=len(self.pdf_source_rows)
        if not total:
            self.sources_btn.setText('ИСХОДНЫЕ PDF · нет анализа')
            self.sources_btn.setToolTip('После анализа здесь появится список исходников.')
        else:
            self.sources_btn.setText(f'ИСХОДНЫЕ PDF · {total}  |  ⚠ {conflicts}  |  ? {unknown}')
            self.sources_btn.setToolTip('Открыть список PDF, цветовые статусы и детали проблем по каждому пакету')
        self.sources_btn.setStyleSheet('QPushButton {font-weight: 700; border: 1px solid #D95B72;}' if conflicts else '')
        index=package_problem_index(self.packages,self.problems)
        self.package_select.blockSignals(True)
        for ix,p in enumerate(self.packages,1):
            num_conf,num_unknown=index.get((p['source'],p['model'],p['package']),(0,0))
            if num_conf:prefix='●  КОНФЛИКТ'
            elif num_unknown:prefix='●  НЕИЗВЕСТНО'
            else:prefix='✓'
            self.package_select.setItemText(ix,f'{prefix} · {p["model"][:34]} · пакет {p["package"]}')
            color=('#E96A79' if self._theme=='vampire' else '#A00000') if num_conf else (
                ('#EEC181' if self._theme=='vampire' else '#805100') if num_unknown else
                ('#A6DAB8' if self._theme=='vampire' else '#126F34'))
            self.package_select.setItemData(ix,QBrush(QColor(color)),Qt.ItemDataRole.ForegroundRole)
            self.package_select.setItemData(ix,f'Исходник: {p["source"]}\nКонфликты: {num_conf}\nНет назначения: {num_unknown}',Qt.ItemDataRole.ToolTipRole)
        self.package_select.blockSignals(False)

    def show_pdf_sources(self):
        if not self.pdf_source_rows:
            QMessageBox.information(self,'Исходные PDF','Сначала загрузи и проанализируй PDF или ZIP.')
            return
        dlg=QDialog(self)
        dlg.setWindowTitle('NOCTURNE · Состояние исходных PDF')
        dlg.resize(800,550)
        layout=QVBoxLayout(dlg)
        layout.addWidget(label('ИСТОЧНИКИ СПЕЦИФИКАЦИЙ','Section'))
        layout.addWidget(label('Красный — конфликты бункеров · жёлтый — неизвестные детали · зелёный — размещено. Двойной клик — исходный PDF.','Muted'))
        pdf_list=QListWidget()
        pdf_list.setAlternatingRowColors(True)
        layout.addWidget(pdf_list,2)
        details=QTextEdit();details.setReadOnly(True);details.setMinimumHeight(140)
        layout.addWidget(details,1)
        for row in self.pdf_source_rows:
            if row['status']=='conflict':indicator='● КОНФЛИКТ';fg='#E96675' if self._theme=='vampire' else '#A00000'
            elif row['status']=='unknown':indicator='● ТРЕБУЕТ НАЗНАЧЕНИЯ';fg='#E5C180' if self._theme=='vampire' else '#805100'
            else:indicator='✓ ГОТОВО';fg='#97D3A7' if self._theme=='vampire' else '#126F34'
            item=QListWidgetItem(f'{indicator}  ·  {row["source"]}    [пакетов: {len(row["packages"])}]')
            item.setData(Qt.ItemDataRole.UserRole,row)
            item.setForeground(QBrush(QColor(fg)))
            pdf_list.addItem(item)
        def on_select():
            item=pdf_list.currentItem()
            if not item:return
            row=item.data(Qt.ItemDataRole.UserRole)
            lines=[f'Файл: {row["source"]}',f'Машинных пакетов: {len(row["packages"])}',
                   f'Конфликтов: {row["conflicts"]}, неизвестных/без бункера: {row["unknown"]}']
            for issue in row['issues']:
                lines.append(f'\nПакет {issue["package"]} · {issue["model"]}\n  [{issue["reason"]}] {issue["part"]} · {issue["qty"]} шт.\n  {issue["description"]}')
            if not row['issues']:lines.append('Все детали выбранных пакетов распределены.')
            details.setPlainText('\n'.join(lines))
        def open_selected():
            item=pdf_list.currentItem()
            if item:self.open_source_pdf(item.data(Qt.ItemDataRole.UserRole)['source'])
        pdf_list.currentItemChanged.connect(lambda *_:on_select())
        pdf_list.itemDoubleClicked.connect(lambda *_:open_selected())
        buttons=QHBoxLayout()
        buttons.addWidget(button('Открыть выбранный PDF',open_selected))
        buttons.addStretch()
        buttons.addWidget(button('Закрыть',dlg.accept))
        layout.addLayout(buttons)
        pdf_list.setCurrentRow(0)
        dlg.exec()

    def open_source_pdf(self,source_name):
        current=self.analyzed_input or self.active_source()
        src=Path(current) if isinstance(current,str) else None
        target=None
        try:
            if isinstance(current,list):
                target=Path(source_name)
                if target.resolve() not in {Path(s).resolve() for s in current}:
                    raise FileNotFoundError('PDF отсутствует в выбранном списке')
            elif src.is_dir():
                target=Path(source_name)
                if not target.is_file():target=src/source_name
            elif src.is_file() and src.suffix.lower()=='.pdf':
                target=src
            elif src.is_file() and src.suffix.lower()=='.zip':
                if self._opened_pdf_dir is None:
                    self._opened_pdf_dir=tempfile.TemporaryDirectory(prefix='NOCTURNE_PDF_')
                with zipfile.ZipFile(src) as z:
                    hits=[i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith('.pdf') and Path(_fix_zip_name(i.filename).replace('\\','/')).name==Path(source_name).name]
                    if len(hits)!=1:
                        raise ValueError(f'Не удалось однозначно найти PDF в архиве ({len(hits)} совпадений): {source_name}')
                    info=hits[0]
                    if info.file_size>90_000_000:raise ValueError('Слишком большой PDF для открытия')
                    target=Path(self._opened_pdf_dir.name)/Path(source_name).name
                    target.write_bytes(z.read(info))
            if target is None or not target.is_file():raise FileNotFoundError('Оригинальный PDF не найден')
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.resolve()))):
                raise OSError('Операционная система не смогла открыть PDF')
        except Exception as exc:
            QMessageBox.warning(self,'Не удалось открыть исходный PDF',str(exc))

    def refresh_issues(self):
        filt=self.filter.currentText()
        self.issues.clear()
        for rec in self.problems:
            if filt=='Неизвестные' and rec['reason']!='Неизвестная':continue
            if filt=='Без бункера' and rec['reason']!='Без бункера':continue
            if filt=='Конфликты' and rec['reason']!='Конфликт':continue
            text=f'{rec["part"]}\n{rec["reason"]}  ·  {rec["qty"]} шт.  ·  {len(rec["packages"])} пакет(ов)'
            item=QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole,rec['part'])
            item.setToolTip(rec['description']+'\n'+'\n'.join(f'{x["model"]} / пакет {x["package"]} · {x["qty"]} шт.' for x in rec['packages']))
            item.setSizeHint(item.sizeHint().grownBy(QMargins(0,7,0,15)))
            self.issues.addItem(item)
        self.issue_counter.setText(f'Неразмещённых разновидностей: {len(self.problems)}  ·  перетащи на схему; можно назначить сразу в несколько бункеров')
    def refresh_map(self,*_):
        if not hasattr(self,'map'):return
        modified={code for _,code,_ in self.changes() if code in CODES}
        occupied={}; conflicted=set(); matched=set()
        ix=self.package_select.currentIndex() if hasattr(self,'package_select') else 0
        if self.preview and ix>0 and ix<=len(self.packages):
            p=self.packages[ix-1]
            ass=self.preview['assignments'][ix-1]
            occupied={code:part for part,code in ass.items()}
            for rec in self.problems:
                if rec['reason']=='Конфликт' and any(x['model']==p['model'] and x['package']==p['package'] for x in rec['packages']):
                    conflicted.update(self.preview['candidates'].get(rec['part'],{}))
        if self.draft and self.part_focus:
            key=normalize(self.part_focus)
            matched={code for code,b in self.draft.bunkers.items() if any(normalize(x)==key for x in b.parts)}
        self.map.mark(self.selected,modified,occupied,conflicted,matched)
        if self.draft:
            self.map.refresh_tooltips(self.draft)
            self.map.set_manual_count(len(self.draft.manual))
    def show_planner(self):
        """Read-only advisory planning for the selected machine package cards."""
        if not self.draft:
            QMessageBox.warning(self,'Планировщик','Сначала загрузи справочник.')
            return
        if self.changes():
            QMessageBox.warning(self,'Планировщик','Сначала сохрани черновик назначений. План не должен использовать непроверенные правки.')
            return
        if not self.packages:
            QMessageBox.information(self,'Планировщик','Сначала выбери PDF и нажми «01 АНАЛИЗ PDF».')
            return
        if self.actual_loading_error:
            QMessageBox.critical(self,'Фактическая загрузка недоступна',self.actual_loading_error)
            return
        try:
            initial_load=actual_initial_state(self.actual_state)
        except ActualLoadingError as exc:
            QMessageBox.warning(self,'Планировщик · проверь бункеры',
                'Перед расчётом проверь фактическое состояние всех 34 бункеров.\n'
                'Выбери «ПУСТО», если бункер действительно пуст.\n\n'+str(exc))
            self.show_actual_tab()
            return
        dlg=QDialog(self)
        dlg.setWindowTitle('План загрузки бункеров · выбор карт')
        dlg.resize(780,590)
        lay=QVBoxLayout(dlg)
        lay.addWidget(label('ВЫБЕРИ КАРТЫ КОМПЛЕКТОВКИ','Section'))
        lay.addWidget(label('Отметь карты, которые предстоит выполнять. Предложенный порядок — рекомендательный; исходный порядок PDF не изменяется.'))
        choices=QListWidget()
        for ix,pkg in enumerate(self.packages):
            display=f'{ix+1:02d}. {pkg["model"]} / пакет {pkg["package"]}  ·  {Path(pkg["source"]).name}'
            item=QListWidgetItem(display)
            item.setData(Qt.ItemDataRole.UserRole,ix)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            choices.addItem(item)
        lay.addWidget(choices,1)
        controls=QHBoxLayout()
        def check_all(state):
            for i in range(choices.count()):choices.item(i).setCheckState(state)
        controls.addWidget(button('Выбрать все',lambda:check_all(Qt.CheckState.Checked)))
        controls.addWidget(button('Снять выбор',lambda:check_all(Qt.CheckState.Unchecked)))
        controls.addStretch()
        controls.addWidget(button('Отмена',dlg.reject))
        controls.addWidget(button('Рассчитать порядок',dlg.accept,True))
        lay.addLayout(controls)
        if not dlg.exec():return
        indices=[int(choices.item(i).data(Qt.ItemDataRole.UserRole))
                 for i in range(choices.count())
                 if choices.item(i).checkState()==Qt.CheckState.Checked]
        if not indices:
            QMessageBox.warning(self,'Планировщик','Ни одна карта не выбрана.')
            return
        if len(indices)>80:
            QMessageBox.warning(self,'Планировщик','Для интерактивного плана выбери не более 80 карт за один расчёт.')
            return
        selected_packages=[self.packages[i] for i in indices]
        current=diagnose(self.draft, selected_packages)
        if current['issues']:
            text='\n'.join('• '+r['part']+' — '+r['reason'] for r in current['issues'][:15])
            QMessageBox.warning(self,'Планировщик · нет допустимых назначений',
                'Не все выбранные карты можно укомплектовать по текущему справочнику.\n'
                'Исправь назначение и повтори проверку.\n\n'+text)
            return
        machine,manual=partition_manual(self.packages,self.draft.manual)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            fixed={source_ix:dict(current['assignments'][pos]) for pos,source_ix in enumerate(indices)}
            plan=plan_setups(machine,current['candidates'],indices,
                             initial_state=initial_load,fixed_assignments=fixed)
        except Exception as exc:
            QMessageBox.critical(self,'Ошибка планирования',str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.show_plan_result(plan)

    def show_plan_result(self, plan):
        """Display action-by-action bunker loading plan; export CSV for Excel."""
        baseline=plan['baseline'];best=plan['recommended']
        dlg=QDialog(self)
        dlg.setWindowTitle('NOCTURNE · Рекомендуемый порядок переналадок')
        dlg.resize(1050,700)
        lay=QVBoxLayout(dlg)
        lay.addWidget(label('ПОРЯДОК КАРТ И ЗАГРУЗКА БУНКЕРОВ','Section'))
        message=(f'Карт: {len(best["steps"])}   ·   '
                 f'До оптимизации: {baseline["replacements"]} замен, {baseline["loads"]} первичных загрузок   ·   '
                 f'Предложено: {best["replacements"]} замен, {best["loads"]} первичных загрузок')
        summary=label(message,'Section')
        lay.addWidget(summary)
        lay.addWidget(label('Стартовое состояние: оператор подтвердил фактическую загрузку всех 34 бункеров. '
                                'План носит рекомендательный характер; назначения фиксированы по движку. '
                                'Нет норм времени переналадки — оптимизация по числу замен.'))
        table=QTableWidget(len(best['steps']),6)
        table.setHorizontalHeaderLabels(['Шаг','Модель','Пакет','Загрузить впервые','Заменить','Оставить'])
        table.verticalHeader().hide()
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        for ix,step in enumerate(best['steps']):
            values=[str(ix+1),str(step['model']),str(step['package']),
                    str(step['new_loads']),str(step['replacements']),
                    str(sum(action['action']=='сохранить' for action in step['actions']))]
            for col,val in enumerate(values):
                table.setItem(ix,col,QTableWidgetItem(val))
        lay.addWidget(table,3)
        details=QTextEdit();details.setReadOnly(True)
        lay.addWidget(details,2)
        def show_step():
            ix=table.currentRow()
            if ix<0 or ix>=len(best['steps']):return
            step=best['steps'][ix]
            lines=[f'ШАГ {ix+1} · {step["model"]} · ПАКЕТ {step["package"]}',
                   f'Исходник: {step["source"]}',
                   '']
            for action in step['actions']:
                kind=action['action']
                if kind=='заменить':
                    line=f'ЗАМЕНИТЬ {action["code"]}: {action["old"]}  →  {action["part"]}'
                elif kind=='загрузить':
                    line=f'ЗАГРУЗИТЬ {action["code"]}: {action["part"]}'
                else:
                    line=f'ОСТАВИТЬ {action["code"]}: {action["part"]}'
                lines.append(line+f'   ({action["qty"]} шт. в пакете)')
            if not step['actions']:lines.append('В выбранной карте только ручные позиции.')
            details.setPlainText('\n'.join(lines))
        table.itemSelectionChanged.connect(show_step)
        if best['steps']:table.selectRow(0)
        buttons=QHBoxLayout()
        buttons.addWidget(button('Экспорт плана в CSV (Excel)',lambda:self.export_setup_csv(best,baseline,dlg)))
        buttons.addStretch()
        buttons.addWidget(button('Закрыть',dlg.accept))
        lay.addLayout(buttons)
        dlg.exec()

    def export_setup_csv(self, recommended, baseline, parent=None):
        suggested=Path(self.path_output.text().strip().strip('"'))/'NOCTURNE_План_переналадок.csv'
        path,_=QFileDialog.getSaveFileName(parent or self,'Сохранить план переналадок',str(suggested),
                                            'CSV для Excel (*.csv)')
        if not path:return
        if not path.lower().endswith('.csv'):path+='.csv'
        try:
            with open(path,'w',newline='',encoding='utf-8-sig') as file:
                writer=csv.writer(file,delimiter=';')
                writer.writerow(['NOCTURNE · рекомендованный порядок переналадок'])
                writer.writerow(['Исходный порядок: замен',baseline['replacements'],
                                 'первичных загрузок',baseline['loads']])
                writer.writerow(['Предложенный порядок: замен',recommended['replacements'],
                                 'первичных загрузок',recommended['loads']])
                writer.writerow(['Стартовые бункеры: 34 подтверждения фактического состояния; неиспользуемые сохраняют содержимое; '
                                 'время и реальные остатки не учитываются. Назначения бункеров фиксированы по движку. План требует сверки на производстве.'])
                writer.writerow([])
                writer.writerow(['Порядок','Модель','Пакет','Исходный PDF','Действие','Бункер',
                                 'Предыдущее содержимое','Содержимое для карты','Количество, шт.'])
                for number,step in enumerate(recommended['steps'],1):
                    if not step['actions']:
                        writer.writerow([number,step['model'],step['package'],step['source'],
                                         'РУЧНЫЕ ПОЗИЦИИ','','','',''])
                    for a in step['actions']:
                        writer.writerow([number,step['model'],step['package'],step['source'],
                                         a['action'].upper(),a['code'],a['old'],a['part'],a['qty']])
            self.note('Сохранён рекомендованный план: '+path)
            QMessageBox.information(parent or self,'План сохранён',path)
        except OSError as exc:
            QMessageBox.critical(parent or self,'Не удалось сохранить план',str(exc))

    def export(self):
        if not self.catalog_file or not self.draft:QMessageBox.warning(self,'Справочник','Загрузи эталон.');return
        if self.changes():QMessageBox.warning(self,'Черновик не сохранён','Сначала нажми «СОХРАНИТЬ ЧЕРНОВИК». Excel не должен создаваться из несохранённых назначений.');return
        if not self.packages:self.analyze()
        if not self.packages:return
        self.recheck()
        if self.problems:
            QMessageBox.warning(self,'Комплектовка заблокирована',f'Неразмещённых позиций: {len(self.problems)}.\nИсправь справочник через drag-and-drop и сохрани черновик. Никакие Excel-программы не созданы.')
            return
        out=self.path_output.text().strip().strip('"')
        if not Path(out).is_dir():QMessageBox.warning(self,'Выходная папка','Выбери существующую папку результатов.');return
        self.settings.setValue('output',out)
        self.set_status('●  ЭКСПОРТ...', 'busy')
        for b in (self.analyze_btn,self.export_btn,self.save_btn):b.setEnabled(False)
        self.worker=ExportWorker(self.active_source(),str(self.catalog_file),out)
        self.worker.message.connect(self.note)
        self.worker.done.connect(self.export_ok)
        self.worker.failure.connect(self.export_failed)
        self.worker.finished.connect(self.export_idle)
        self.worker.start()
    def export_idle(self):
        self.analyze_btn.setEnabled(True);self.export_btn.setEnabled(not self.problems and not self.changes());self.save_btn.setEnabled(bool(self.changes()))
    def export_ok(self,report):
        self.set_status('●  ГОТОВО','ok')
        self.note('Создано программ: '+str(report['package_count']))
        dialog=QMessageBox(self);dialog.setWindowTitle('NOCTURNE · экспорт завершён')
        dialog.setText(f'Создано {report["package_count"]} Excel-программ.')
        dialog.setInformativeText(report['output_dir']+'\n\nПеред производством проверь фактическую загрузку бункеров.')
        show=dialog.addButton('Открыть папку',QMessageBox.ButtonRole.ActionRole)
        dialog.addButton('Закрыть',QMessageBox.ButtonRole.RejectRole);dialog.exec()
        if dialog.clickedButton()==show:QDesktopServices.openUrl(QUrl.fromLocalFile(report['output_dir']))
    def export_failed(self,error):
        self.set_status('●  ОШИБКА','error')
        self.note('Экспорт не выполнен: '+error.splitlines()[-1])
        box=QMessageBox(self);box.setWindowTitle('Ошибка экспорта')
        box.setText('Excel не создан.');box.setDetailedText(error)
        box.setInformativeText(error.splitlines()[-1]);box.exec()
    def closeEvent(self,event):
        if self.changes():
            choice=QMessageBox.question(self,'Несохранённый черновик','Черновик не сохранён. Закрыть без записи в Excel?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if choice!=QMessageBox.StandardButton.Yes:event.ignore();return
        if self.worker and self.worker.isRunning():
            QMessageBox.warning(self,'Экспорт выполняется','Дождись завершения текущего экспорта.');event.ignore();return
        super().closeEvent(event)

def main():
    app=QApplication(sys.argv);app.setStyle('Fusion');app.setStyleSheet(STYLE_VAMPIRE)
    app.setFont(QFont('Segoe UI',10))
    w=MainWindow();w.show();sys.exit(app.exec())
if __name__=='__main__':main()
