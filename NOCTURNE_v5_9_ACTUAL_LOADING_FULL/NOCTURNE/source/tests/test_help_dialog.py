"""Regression checks for offline help and the initial theme."""

from pathlib import Path
import sys

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from help_dialog import HelpDialog
from vampire_app import MainWindow


def test_help_searches_guide_pdf_and_release_notes(monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    app = QApplication.instance() or QApplication([])
    dialog = HelpDialog(SOURCE.parent)
    assert sum(topic.page is not None for topic in dialog.topics) == 10
    assert any(topic.source.name == 'UPDATE_v5_9.txt' for topic in dialog.topics)

    dialog.search.setText('ПРОВЕРКУ СМЕНЫ')
    result = next(
        i for i, topic in enumerate(dialog.results)
        if topic.source.suffix == '.md' and 'Фактическая загрузка' in topic.title
    )
    dialog.contents.setCurrentRow(result)
    assert 'НАЧАТЬ ПРОВЕРКУ НОВОЙ СМЕНЫ' in dialog.reader.toPlainText()
    assert dialog.reader.extraSelections()

    dialog.search.setText('учебные реконструкции')
    pdf = next(i for i, topic in enumerate(dialog.results) if topic.page == 0)
    dialog.contents.setCurrentRow(pdf)
    document = dialog.reader.document()
    assert document.begin().begin().fragment().charFormat().isImageFormat()
    assert 'учебные реконструкции' in dialog.reader.toPlainText()

    dialog.search.setText('qz-nocturne-no-match')
    assert dialog.contents.count() == 0
    assert dialog.reader.toPlainText() == 'Совпадений нет.'
    dialog.search.clear()
    assert dialog.contents.count() == len(dialog.topics)
    dialog.close()
    app.processEvents()


def test_forest_default_and_explicit_theme_survives_restart(tmp_path, monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    monkeypatch.setattr('actual_loading.default_file', lambda: tmp_path / 'actual_loading.json')
    app = QApplication.instance() or QApplication([])
    settings_path = tmp_path / 'settings.ini'
    monkeypatch.setattr(
        'vampire_app.QSettings', lambda *_: QSettings(str(settings_path), QSettings.Format.IniFormat)
    )
    window = MainWindow()
    assert window.theme_selector.currentData() == 'forest'
    assert window.map._theme == 'forest'
    assert not window.settings.contains('ui_theme')

    window.theme_selector.setCurrentIndex(window.theme_selector.findData('office'))
    window.settings.sync()
    window.close()

    reopened = MainWindow()
    assert reopened.theme_selector.currentData() == 'office'
    assert reopened.map._theme == 'office'
    reopened.close()
    app.processEvents()
