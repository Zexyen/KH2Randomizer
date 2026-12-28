from typing import Any, Callable, Optional, Union

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QSizePolicy,
    QWidget
)

from UI import theme
from UI.panels import button_text, choose, show_alert  # show_alert is re-exported for everything that already gets it from here

ROW_HEIGHT = 56

MenuActions = list[tuple[str, Callable[[], Any]]]


def button(text: str, onclick: Callable[[], Any]) -> QPushButton:
    widget = QPushButton(button_text(text))
    # clicked passes along the checked state, which none of the handlers want
    widget.clicked.connect(lambda *_: onclick())
    return widget


def menu_button(title: str, actions: Union[MenuActions, Callable[[], MenuActions]], icon: str = "") -> QPushButton:
    """A button that offers a list of actions. Pass a function if the list can change."""
    def open_menu():
        current_actions = actions() if callable(actions) else actions
        index = choose(title, [name for name, _ in current_actions])
        if index is not None:
            current_actions[index][1]()

    widget = button("" if icon else title, open_menu)
    if icon:
        widget.setIcon(QIcon(icon))
        widget.setAccessibleName(title)
        widget.setProperty("helpTitle", title)
        widget.setFixedWidth(56)
    return widget


def set_css_class(widget: QWidget, css_class: str):
    widget.setProperty("cssClass", css_class)


def clear_layout(layout: QLayout):
    # Iterate in reverse to avoid issues with index changes during removal
    for i in reversed(range(layout.count())):
        layout_item = layout.itemAt(i)
        if layout_item.widget() is not None:
            widget_to_remove = layout_item.widget()
            layout.removeWidget(widget_to_remove)
            widget_to_remove.setParent(None)  # Remove the widget from its parent
            # Optionally, if the widget is no longer needed, schedule for deletion
            widget_to_remove.deleteLater()


class ComboBox(QComboBox):
    """A combo box that lists its choices in a panel. The usual drop-down is a window of its own."""

    def __init__(self):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.setMinimumWidth(140)  # shrink before pushing its row out of the column
        self.setMaximumWidth(300)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def showPopup(self):
        title = self.property("helpTitle") or "Choose"
        index = choose(title, [self.itemText(i) for i in range(self.count())], self.currentIndex(), self.toolTip())
        if index is not None:
            self.setCurrentIndex(index)

    # Open on release rather than on press, so that a finger can start scrolling from here
    def mousePressEvent(self, event):
        self.setFocus(Qt.MouseFocusReason)
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.showPopup()


class Segmented(QFrame):
    """Shows every choice side by side. Tap one directly, or activate it to move on to the next."""
    currentIndexChanged = Signal(int)

    def __init__(self, choices: list[str]):
        super().__init__()
        self.setObjectName("segmented")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedHeight(42)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(0)
        self.group = QButtonGroup(self)
        for index, choice in enumerate(choices):
            segment = QPushButton(choice)
            segment.setCheckable(True)
            segment.setFocusPolicy(Qt.NoFocus)
            set_css_class(segment, f"segment segment{index}")
            layout.addWidget(segment)
            self.group.addButton(segment, index)
        self.group.button(0).setChecked(True)
        self.group.idToggled.connect(lambda index, checked: self.currentIndexChanged.emit(index) if checked else None)

    def currentIndex(self) -> int:
        return self.group.checkedId()

    def setCurrentIndex(self, index: int):
        self.group.button(index).setChecked(True)

    def activate(self):
        self.setCurrentIndex((self.currentIndex() + 1) % len(self.group.buttons()))


class OptionRow(QFrame):
    """One setting: a label with its control, the whole width of which can be tapped."""

    def __init__(self, control: QWidget, label_text: str = "", tooltip: str = "", icon: str = "",
                 hue: theme.Hue = theme.NEUTRAL, auxiliary_widget: Optional[QWidget] = None, wide: bool = False):
        super().__init__()
        self.hue = hue
        self.control = control
        self.setMinimumHeight(ROW_HEIGHT)
        self.setProperty("fullWidth", wide)
        if wide:
            control.setMaximumWidth(16777215)  # Qt's own default, for controls that otherwise limit themselves
        control.setProperty("inRow", True)
        control.setProperty("helpTitle", label_text or (control.text().replace("&&", "&") if isinstance(control, QCheckBox) else ""))
        if tooltip:
            self.setToolTip(tooltip)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 4, 10, 4)
        layout.setSpacing(10)
        if icon:
            icon_label = QLabel()
            icon_label.setPixmap(QIcon(icon).pixmap(QSize(34, 34)))
            layout.addWidget(icon_label)
        if label_text:
            label = QLabel(label_text)
            label.setWordWrap(True)
            layout.addWidget(label, stretch=1)
        layout.addWidget(control, stretch=1 if wide or not label_text else 0)
        if auxiliary_widget is not None:
            layout.addWidget(auxiliary_widget)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or not self.rect().contains(event.position().toPoint()):
            return
        if not self.control.isEnabled():
            return
        self.control.setFocus(Qt.MouseFocusReason)
        if isinstance(self.control, QCheckBox):
            self.control.click()
        elif isinstance(self.control, ComboBox):
            self.control.showPopup()

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        if self.control.hasFocus():
            from UI.shell import ShellWindow
            window = ShellWindow.current
            editing = window is not None and window.navigator.editing is self.control
            painter.setPen(QPen(QColor(theme.KhLightYellow if editing else "white"), 3))
        painter.setBrush(QColor(self.hue.row))
        painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 8, 8)


class FlowGrid(QLayout):
    """
    Lays rows out in as many columns as fit. Unlike a QGridLayout, hidden rows don't leave a gap. Widgets with a
    fullWidth property, or that are too wide for a column, get a line to themselves.
    """

    def __init__(self, column_width: int = 440, max_columns: int = 3, spacing: int = 6):
        super().__init__()
        self.column_width = column_width
        self.max_columns = max_columns
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)
        self._items = []

    def addItem(self, item):
        self._items.append(item)

    def addLayout(self, layout: QLayout):
        wrapper = QWidget()
        wrapper.setProperty("fullWidth", True)
        wrapper.setLayout(layout)
        self.addWidget(wrapper)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation.Horizontal

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._arrange(QRect(0, 0, width, 0), apply=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        widths = [item.minimumSize().width() for item in self._items if not item.isEmpty()]
        return QSize(max(widths, default=0), 0)

    def setGeometry(self, rect: QRect):
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    def _arrange(self, rect: QRect, apply: bool) -> int:
        """Returns the total height."""
        spacing = self.spacing()
        columns = max(1, min(self.max_columns, (rect.width() + spacing) // (self.column_width + spacing)))
        cell_width = (rect.width() - spacing * (columns - 1)) // columns

        lines = []
        line = []
        for item in self._items:
            if item.isEmpty():
                continue
            # Check boxes can't wrap their text, so a long one may not fit in a column either
            if item.widget().property("fullWidth") or item.minimumSize().width() > cell_width:
                lines += [line, [(item, rect.width())]]
                line = []
                continue
            line.append((item, cell_width))
            if len(line) == columns:
                lines.append(line)
                line = []
        lines.append(line)

        y = rect.y()
        for line in filter(None, lines):
            height = max(self._item_height(item, width) for item, width in line)
            if apply:
                x = rect.x()
                for item, width in line:
                    item.setGeometry(QRect(QPoint(x, y), QSize(width, height)))
                    x += width + spacing
            y += height + spacing
        return max(0, y - spacing - rect.y())

    @staticmethod
    def _item_height(item, width: int) -> int:
        height = item.heightForWidth(width) if item.hasHeightForWidth() else item.sizeHint().height()
        return max(height, item.minimumSize().height())
