"""Offline documentation browser for the NOCTURNE desktop application."""

from dataclasses import dataclass
from pathlib import Path
import re

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QImage, QTextCursor, QTextDocument, QTextImageFormat
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QLineEdit, QListWidget, QSplitter,
    QTextBrowser, QTextEdit, QVBoxLayout,
)


@dataclass(frozen=True)
class HelpTopic:
    title: str
    source: Path
    text: str
    page: int | None = None


def markdown_topics(path, text):
    """Index Markdown by section, retaining all of the original content."""
    title = path.stem
    start = 0
    for heading in re.finditer(r'^#{1,6}[ \t]+([^\n]+)$', text, re.MULTILINE):
        section = text[start:heading.start()].strip()
        if section:
            yield HelpTopic(title, path, section)
        title = heading[1].strip()
        start = heading.start()
    section = text[start:].strip()
    if section:
        yield HelpTopic(title, path, section)


def load_topics(root):
    docs = root / 'Документация'
    operator_guide = docs / 'Оператор_v5_8_Быстрый_старт.md'
    paths = [
        operator_guide,
        *sorted(set(docs.glob('*.md')) - {operator_guide}),
        root / 'README.md',
        *sorted(docs.glob('*.pdf')),
        *sorted(root.glob('*.txt')),
    ]
    for path in paths:
        if not path.is_file():
            continue
        try:
            if path.suffix == '.pdf':
                with pymupdf.open(path) as document:
                    for page in document:
                        title = f'{path.stem.replace("_", " ")} · стр. {page.number + 1}'
                        yield HelpTopic(title, path, page.get_text(sort=True), page.number)
            else:
                text = path.read_text(encoding='utf-8-sig')
                if path.suffix == '.md':
                    yield from markdown_topics(path, text)
                else:
                    yield HelpTopic(path.stem, path, text)
        except (OSError, UnicodeError, ValueError, RuntimeError) as error:
            yield HelpTopic(path.name, path, f'Не удалось прочитать документ. {error}')


class HelpDialog(QDialog):
    def __init__(self, root, parent=None):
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
        self.summary.setText(f'Найдено разделов и страниц: {count}' if terms else f'Разделы и страницы: {count}')
        if count:
            self.contents.setCurrentRow(0)
        else:
            self.reader.setPlainText('Совпадений нет.' if self.topics else 'Документация недоступна.')
            self.reader.setExtraSelections([])

    def show_topic(self, row):
        if row < 0:
            return
        topic = self.results[row]
        if topic.page is not None:
            self.show_pdf_page(topic)
        elif topic.source.suffix == '.md':
            self.reader.setMarkdown(topic.text)
        else:
            self.reader.setPlainText(topic.text)
        self.highlight_terms()

    def show_pdf_page(self, topic):
        # Keep the original illustrations and a selectable, searchable transcript.
        self.reader.setPlainText(topic.text)
        try:
            with pymupdf.open(topic.source) as document:
                pixmap = document[topic.page].get_pixmap(colorspace=pymupdf.csRGB, alpha=False)
                image = QImage(
                    pixmap.samples, pixmap.width, pixmap.height, pixmap.stride, QImage.Format.Format_RGB888
                ).copy()
        except (OSError, ValueError, RuntimeError):
            return

        url = QUrl('help-page.png')
        self.reader.document().addResource(QTextDocument.ResourceType.ImageResource, url, image)
        cursor = QTextCursor(self.reader.document())
        page_format = QTextImageFormat()
        page_format.setName(url.toString())
        width = min(image.width(), max(320, self.reader.viewport().width() - 30))
        page_format.setWidth(width)
        page_format.setHeight(width * image.height() / image.width())
        cursor.insertImage(page_format)
        cursor.insertBlock()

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
