"""Offline documentation browser for the NOCTURNE desktop application."""

from dataclasses import dataclass
from pathlib import Path
import re

from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QTextCursor, QTextLength
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QLineEdit, QListWidget, QSplitter,
    QTextBrowser, QTextEdit, QVBoxLayout,
)


@dataclass(frozen=True)
class HelpTopic:
    title: str
    source: Path
    text: str
    anchor: str = ''


def markdown_topics(path, text):
    """Index Markdown by section, retaining all of the original content."""
    headings = list(re.finditer(
        r'^(#{1,2})[ \t]+([^\n]+)$(?:\n<a name="([a-z-]+)"></a>)?',
        text, re.MULTILINE,
    ))
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        body = heading[0].splitlines()[0] + text[heading.end():end]
        yield HelpTopic(heading[2], path, body.strip(), heading[3] or '')


def load_topics(root):
    docs = root / 'Документация'
    for name in ('Руководство оператора.md', 'История обновлений.md'):
        path = docs / name
        try:
            yield from markdown_topics(path, path.read_text(encoding='utf-8-sig'))
        except (OSError, UnicodeError):
            yield HelpTopic(path.stem, path, 'Не удалось открыть этот документ.')


class HelpDialog(QDialog):
    def __init__(self, root, parent=None, section='guide'):
        super().__init__(parent)
        self.setWindowTitle('NOCTURNE · Справка')
        self.resize(1040, 730)
        self.topics = list(load_topics(root))

        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Поиск по справке')
        self.search.setAccessibleName('Поиск по справке')
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)

        split = QSplitter()
        self.contents = QListWidget()
        self.contents.setAccessibleName('Разделы справки')
        self.reader = QTextBrowser()
        self.reader.setAccessibleName('Текст справки')
        self.reader.setOpenLinks(False)
        self.reader.anchorClicked.connect(self.follow_link)
        split.addWidget(self.contents)
        split.addWidget(self.reader)
        split.setSizes([300, 740])
        layout.addWidget(split, 1)

        self.summary = QLabel()
        layout.addWidget(self.summary)
        buttons = QDialogButtonBox()
        buttons.addButton('Закрыть', QDialogButtonBox.ButtonRole.RejectRole)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.search.textChanged.connect(self.filter_topics)
        self.contents.currentRowChanged.connect(self.show_topic)
        self.filter_topics('')
        self.open_section(section)
        self.search.setFocus()

    def filter_topics(self, query):
        self.terms = query.split()
        terms = [term.casefold() for term in self.terms]
        self.results = [
            topic for topic in self.topics
            if all(term in f'{topic.title} {topic.source.stem} {topic.text}'.casefold() for term in terms)
        ]
        self.contents.blockSignals(True)
        self.contents.clear()
        self.contents.addItems([topic.title for topic in self.results])
        for index, topic in enumerate(self.results):
            self.contents.item(index).setToolTip(topic.source.name)
        self.contents.blockSignals(False)

        count = len(self.results)
        self.summary.setText(f'Найдено разделов: {count}' if terms else f'Разделов: {count}')
        if count:
            self.contents.setCurrentRow(0)
        else:
            self.reader.setPlainText('Совпадений нет.' if self.topics else 'Документация недоступна.')
            self.reader.setExtraSelections([])

    def show_topic(self, row):
        if row < 0:
            return
        topic = self.results[row]
        document = self.reader.document()
        document.setBaseUrl(QUrl.fromLocalFile(str(topic.source.resolve())))
        self.reader.setMarkdown(topic.text)
        self.fit_images()
        self.highlight_terms()

    def fit_images(self):
        document = self.reader.document()
        cursor = QTextCursor(document)
        block = document.begin()
        while block.isValid():
            for fragment in block:
                image = fragment.fragment().charFormat()
                if not image.isImageFormat():
                    continue
                image = image.toImageFormat()
                image.setMaximumWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
                position = fragment.fragment().position()
                cursor.setPosition(position)
                cursor.setPosition(position + 1, QTextCursor.MoveMode.KeepAnchor)
                cursor.setCharFormat(image)
            block = block.next()

    def follow_link(self, url):
        if url.fragment():
            self.open_section(url.fragment())

    def open_section(self, section):
        if not any(topic.anchor == section for topic in self.topics):
            return
        if not any(topic.anchor == section for topic in self.results):
            self.search.clear()
        for index, topic in enumerate(self.results):
            if topic.anchor == section:
                self.contents.setCurrentRow(index)
                break

    def highlight_terms(self):
        document = self.reader.document()
        selections = []
        for term in self.terms:
            cursor = QTextCursor(document)
            while True:
                cursor = document.find(term, cursor)
                if cursor.isNull():
                    break
                selection = QTextEdit.ExtraSelection()
                selection.cursor = cursor
                selection.format.setBackground(QColor('#F2D78F'))
                selection.format.setForeground(QColor('#302715'))
                selections.append(selection)
        self.reader.setExtraSelections(selections)
        if selections:
            cursor = selections[0].cursor
            cursor.clearSelection()
        else:
            cursor = QTextCursor(document)
        self.reader.setTextCursor(cursor)
        self.reader.ensureCursorVisible()
