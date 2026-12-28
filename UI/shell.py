"""
The window everything is shown in. Nothing in the UI may open a second window: gamescope (the Steam Deck's game mode)
shows one window at a time, so dialogs, menus, lists and tooltips are drawn inside this one instead.
"""
from typing import Optional

from PySide6.QtCore import QEventLoop, QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QProgressBar, QPushButton, QScrollArea,
    QVBoxLayout, QWidget
)

from Module import platformutils
from UI.navigation import Navigator

HELP_BAR_HEIGHT = 56


def _glyph(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("cssClass", "glyph")
    label.setAlignment(Qt.AlignCenter)
    return label


class HelpBar(QWidget):
    """Describes whatever is focused, in place of tooltips, and shows what the controller buttons do."""

    def __init__(self, show_details):
        super().__init__()
        self.setObjectName("helpBar")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setFixedHeight(HELP_BAR_HEIGHT)
        self.title = ""
        self.text = ""
        self.controller = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 4, 20, 4)
        layout.setSpacing(16)
        self.label = QLabel()
        self.label.setObjectName("helpText")
        self.label.setTextFormat(Qt.PlainText)
        self.label.setWordWrap(True)
        self.label.setMinimumWidth(100)
        layout.addWidget(self.label, stretch=1)

        self.more = QPushButton("More")
        self.more.setFocusPolicy(Qt.NoFocus)
        self.more.clicked.connect(show_details)
        self.more.hide()
        layout.addWidget(self.more)

        self.prompts: dict[str, list[QWidget]] = {}
        self.mode = "page"
        for mode, prompts in {
            "page": [("A", "Change"), ("B", "Menu"), ("L1 R1", "Section"), ("L2 R2", "Tab"), ("X", "Generate")],
            "panel": [("A", "Choose"), ("B", "Back")],
            "edit": [("\u25c4 \u25ba", "Adjust"), ("A", "Done")],
        }.items():
            widgets = []
            for keys, action in prompts:
                prompt = QWidget()
                prompt_layout = QHBoxLayout(prompt)
                prompt_layout.setContentsMargins(0, 0, 0, 0)
                prompt_layout.setSpacing(4)
                for key in keys.split():
                    prompt_layout.addWidget(_glyph(key))
                action_label = QLabel(action)
                action_label.setProperty("cssClass", "body")
                prompt_layout.addWidget(action_label)
                prompt.hide()
                layout.addWidget(prompt)
                widgets.append(prompt)
            self.prompts[mode] = widgets

    def set_mode(self, mode: str, controller: bool):
        if (mode, controller) != (self.mode, self.controller):
            self.mode, self.controller = mode, controller
            for name, widgets in self.prompts.items():
                for widget in widgets:
                    widget.setVisible(controller and name == mode)
            self._refresh()

    def set_help(self, title: str, text: str):
        if (title, text) != (self.title, self.text):
            self.title, self.text = title, text
            self._refresh()

    def _refresh(self):
        summary = " ".join(self.text.split())
        if self.title and summary:
            summary = f"{self.title}: {summary}"
        # Roughly two lines, allowing for the space lost to word wrapping
        available = int(max(self.label.width(), 100) * 1.8)
        elided = self.label.fontMetrics().elidedText(summary, Qt.ElideRight, available)
        self.label.setText(elided)
        self.more.setVisible(elided != summary)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh()


class ShellWindow(QMainWindow):
    """Main window with a help bar along the bottom and room for panels on top of its content."""
    current: Optional["ShellWindow"] = None

    def __init__(self):
        super().__init__()
        ShellWindow.current = self
        self.panels: list["Panel"] = []
        self.closing = False

        shell = QWidget()
        layout = QVBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.body = _Body(self)
        self.help_bar = HelpBar(self.show_help_details)
        layout.addWidget(self.body, stretch=1)
        layout.addWidget(self.help_bar)
        self.setCentralWidget(shell)
        self.setMinimumSize(960, 600)

        self.navigator = Navigator(self)

    def set_content(self, content: QWidget):
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(content)

    def active_root(self) -> QWidget:
        """The part of the window that currently takes input."""
        return self.panels[-1].layer if self.panels else self.body

    def show_help_details(self):
        if self.help_bar.text:
            from UI.panels import show_alert
            text = "\n".join(line.strip() for line in self.help_bar.text.strip().splitlines())
            show_alert(text, title=self.help_bar.title or "Help")

    def controller_action(self, action: str):
        """Handles controller buttons that aren't about the focused widget. Only called with no panel open."""

    def show_for_screen(self, width: int, height: int):
        """Shows the window centered, or filling the screen when gamescope is the only thing showing it."""
        if platformutils.in_gamescope():
            self.showFullScreen()
            return
        available = self.screen().availableGeometry()
        self.resize(min(width, available.width() - 64), min(height, available.height() - 64))
        self.move(available.center() - self.rect().center())
        self.show()

    def closeEvent(self, event):
        if any(isinstance(panel, ProgressPanel) for panel in self.panels):
            event.ignore()  # work is still running, and closing now could leave a half-written file
            return
        self.closing = True
        for panel in reversed(list(self.panels)):
            panel.reject()
        event.accept()


class _Body(QWidget):
    def __init__(self, window: ShellWindow):
        super().__init__()
        self.window_ = window

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for panel in self.window_.panels:
            panel.layer.place()


class _Layer(QWidget):
    """Dims the page and holds one panel against the right edge."""

    def __init__(self, body: QWidget, panel: "Panel"):
        super().__init__(body)
        self.panel = panel
        self.sheet = QFrame(self)
        self.sheet.setObjectName("sheet")

        layout = QVBoxLayout(self.sheet)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(12)
        header = QHBoxLayout()
        header.setSpacing(14)
        title = QLabel(panel.windowTitle())
        title.setProperty("cssClass", "header")
        title.setWordWrap(True)
        header.addWidget(title, stretch=1)
        if panel.dismissable:
            back = QPushButton("Back")
            back.clicked.connect(panel.reject)
            back.setProperty("isBack", True)
            header.addWidget(back)
        layout.addLayout(header)

        if panel.scrolls:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(panel)
            layout.addWidget(scroll, stretch=1)
        else:
            layout.addWidget(panel, stretch=1)

        if panel.footer:
            footer = QHBoxLayout()
            footer.setSpacing(10)
            for button in panel.footer:
                footer.addWidget(button, stretch=1)
            layout.addLayout(footer)
        self.place()

    def place(self):
        body = self.parentWidget().rect()
        self.setGeometry(body)
        width = min(self.panel.panel_width, body.width())
        self.sheet.setGeometry(QRect(body.width() - width, 0, width, body.height()))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 165))
        painter.fillRect(self.sheet.x() - 3, 0, 3, self.height(), QColor("#63c6f5"))

    def mousePressEvent(self, event):
        event.accept()  # keep clicks from reaching the page underneath


class Panel(QWidget):
    """
    Takes the place of a QDialog, but is drawn inside the main window. Subclasses build their layout as they would for a
    dialog; exec() blocks until it gets accepted or rejected.
    """
    finished = Signal(int)

    panel_width = 460
    """Preferred width. Narrower windows shrink it to fit."""

    scrolls = True
    """Whether the whole panel scrolls. Turn off for panels with their own scrolling content."""

    dismissable = True

    def __init__(self, title: str = ""):
        super().__init__()
        self.setWindowTitle(title)
        self.setObjectName("scrollContent")
        self.footer: list[QAbstractButton] = []
        """Buttons to keep visible along the bottom of the panel."""
        self.layer: Optional[_Layer] = None
        self.result_ = 0
        self._loop: Optional[QEventLoop] = None
        self._previous_focus: Optional[QWidget] = None

    def initial_focus(self) -> Optional[QWidget]:
        """What to focus when the panel opens, or None for the first thing that can be."""
        return None

    def open_panel(self):
        window = ShellWindow.current
        self._previous_focus = QApplication.focusWidget()
        self.layer = _Layer(window.body, self)
        window.panels.append(self)
        self.show()
        self.layer.show()
        self.layer.raise_()
        window.navigator.focus_first(self.layer, self.initial_focus())

    def exec(self) -> int:
        if ShellWindow.current.closing:
            return 0
        self.result_ = 0
        self.open_panel()
        self._loop = QEventLoop()
        self._loop.exec()
        self._loop = None
        return self.result_

    def accept(self):
        self.done(1)

    def reject(self):
        self.done(0)

    def close(self):
        self.done(0)

    def done(self, result: int):
        if self.layer is None:
            return
        self.result_ = result
        window = ShellWindow.current
        window.panels.remove(self)
        layer, self.layer = self.layer, None
        # The caller may still read values out of this panel, so take it back before its layer is deleted
        self.hide()
        self.setParent(None)
        for button in self.footer:
            button.setParent(self)
        layer.hide()
        layer.deleteLater()
        window.navigator.restore_focus(self._previous_focus)
        self._previous_focus = None
        if self._loop is not None:
            self._loop.quit()
        self.finished.emit(result)


class ProgressPanel(Panel):
    """Takes the place of a QProgressDialog. A maximum of 0 shows a busy indicator."""
    canceled = Signal()
    scrolls = False
    dismissable = False

    def __init__(self, label_text: str, title: str = "Please wait...", maximum: int = 0, cancel_text: str = ""):
        super().__init__(title)
        self.label = QLabel(label_text)
        self.label.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, maximum)
        self.bar.setTextVisible(False)
        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.addWidget(self.bar)
        layout.addStretch()
        if cancel_text:
            cancel = QPushButton(cancel_text)
            cancel.clicked.connect(self._cancel)
            self.footer = [cancel]

    def _cancel(self):
        self.canceled.emit()
        self.close()

    def start(self):
        self.open_panel()
        self._repaint()

    def set_progress(self, value: int, label_text: str = ""):
        self.bar.setValue(value)
        if label_text:
            self.label.setText(label_text)
        self._repaint()

    @staticmethod
    def _repaint():
        # Some work runs on the main thread, so the window only updates when told to
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
