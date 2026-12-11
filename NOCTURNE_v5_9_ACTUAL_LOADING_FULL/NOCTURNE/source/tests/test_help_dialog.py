"""Regression checks for offline help and the initial theme."""

from pathlib import Path
import sys

from PySide6.QtCore import QSettings, QUrl
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QApplication

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from help_dialog import HelpDialog
from vampire_app import MainWindow


def test_help_searches_two_documents_and_opens_links_and_images(monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    app = QApplication.instance() or QApplication([])
    dialog = HelpDialog(SOURCE.parent)
    assert {topic.source.name for topic in dialog.topics} == {
        'Руководство оператора.md', 'История обновлений.md'
    }
    assert len([topic for topic in dialog.topics if topic.title.startswith('v')]) == 17

    dialog.search.setText('ПРОВЕРКУ СМЕНЫ')
    result = next(i for i, topic in enumerate(dialog.results) if topic.anchor == 'actual')
    dialog.contents.setCurrentRow(result)
    assert 'НАЧАТЬ ПРОВЕРКУ НОВОЙ СМЕНЫ' in dialog.reader.toPlainText()
    assert dialog.reader.extraSelections()

    dialog.reader.anchorClicked.emit(QUrl('#map'))
    assert not dialog.search.text()
    assert dialog.results[dialog.contents.currentRow()].anchor == 'map'
    document = dialog.reader.document()
    image_url = QUrl('Скриншоты/Карта.png')
    assert document.resource(QTextDocument.ResourceType.ImageResource, image_url) is not None

    dialog.reader.anchorClicked.emit(QUrl('#changes'))
    assert dialog.results[dialog.contents.currentRow()].source.name == 'История обновлений.md'
    dialog.search.setText('SILVER OUTLINE')
    assert any(topic.title == 'v5.2' for topic in dialog.results)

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
