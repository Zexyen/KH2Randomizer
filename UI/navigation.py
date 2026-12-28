"""
Input shared by the whole window: moving focus around with a controller or the arrow keys, describing the focused widget
in the help bar, touch scrolling, and keeping Qt from opening windows of its own (tooltips and context menus).
"""
from typing import Optional

from PySide6.QtCore import QAbstractItemModel, QEvent, QItemSelectionModel, QObject, QPoint, QRect, Qt
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox, QLineEdit,
    QPlainTextEdit, QScrollArea, QScroller, QWidget
)

from Module import platformutils
from UI.gamepad import DIRECTIONS, Gamepad

_KEY_DIRECTIONS = {Qt.Key_Up: "up", Qt.Key_Down: "down", Qt.Key_Left: "left", Qt.Key_Right: "right"}
_VECTORS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


class Navigator(QObject):

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.editing: Optional[QAbstractSpinBox] = None
        """The number currently being adjusted with a controller."""
        self.wants_keyboard = platformutils.in_gamescope()
        """Whether text fields should bring up the on-screen keyboard."""

        self.gamepad = Gamepad(self)
        # Queued, because a press can open a panel and that blocks until it closes
        self.gamepad.pressed.connect(self._gamepad_pressed, Qt.QueuedConnection)
        self.gamepad.connected_changed.connect(lambda _: self.refresh_help())

        app = QApplication.instance()
        app.installEventFilter(self)
        app.focusChanged.connect(self._focus_changed)

        self._handlers = {
            QEvent.Type.ToolTip: lambda obj, event: True,
            QEvent.Type.ContextMenu: lambda obj, event: True,
            QEvent.Type.KeyPress: self._key_press,
            QEvent.Type.Wheel: self._wheel,
            QEvent.Type.Enter: self._enter,
            QEvent.Type.Polish: self._polish,
            QEvent.Type.MouseButtonPress: self._mouse_press,
            QEvent.Type.MouseButtonRelease: self._mouse_release,
        }

    def eventFilter(self, obj, event):
        handler = self._handlers.get(event.type())
        return handler is not None and isinstance(obj, QWidget) and handler(obj, event)

    # Events

    def _key_press(self, obj: QWidget, event) -> bool:
        focused = QApplication.focusWidget()
        if obj is not (focused or self.window) or QApplication.activePopupWidget():
            return False
        key = event.key()
        if key in (Qt.Key_Tab, Qt.Key_Backtab):
            self._stop_editing()
            self._tab(-1 if key == Qt.Key_Backtab else 1)
            return True
        if key == Qt.Key_Escape:
            self.back()
            return True
        if key == Qt.Key_F1:
            self.window.show_help_details()
            return True
        if event.modifiers() & ~Qt.KeypadModifier or isinstance(focused, QPlainTextEdit):
            return False
        if key in _KEY_DIRECTIONS:
            direction = _KEY_DIRECTIONS[key]
            if isinstance(focused, QLineEdit) and direction in ("left", "right"):
                return False
            self.move(direction)
            return True
        if key in (Qt.Key_Return, Qt.Key_Enter) and focused is not None and not isinstance(focused, QLineEdit):
            self.activate(focused)
            return True
        return False

    def _wheel(self, obj: QWidget, event) -> bool:
        # Scrolling a page shouldn't change whichever number or list happens to be under the pointer
        if isinstance(obj, (QAbstractSpinBox, QComboBox)):
            event.ignore()
            return True
        return False

    def _enter(self, obj: QWidget, event) -> bool:
        if obj.toolTip():
            self._describe(obj)
        return False

    def _polish(self, obj: QWidget, event) -> bool:
        if type(obj) is QScrollArea:
            obj.setFocusPolicy(Qt.NoFocus)  # there's nothing to do with one, only with what's inside
        if isinstance(obj, QAbstractScrollArea):
            viewport = obj.viewport()
            QScroller.grabGesture(viewport, QScroller.ScrollerGestureType.TouchGesture)
            if isinstance(obj, QAbstractItemView):
                obj.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        return False

    def _mouse_press(self, obj: QWidget, event) -> bool:
        self._stop_editing()
        if not platformutils.in_gamescope():
            # A finger can use the on-screen keyboard, a mouse most likely comes with a real one
            self.wants_keyboard = event.source() == Qt.MouseEventSynthesizedBySystem or \
                event.source() == Qt.MouseEventSynthesizedByQt
        return False

    def _mouse_release(self, obj: QWidget, event) -> bool:
        if isinstance(obj, QLineEdit) and self.wants_keyboard and obj.rect().contains(event.position().toPoint()):
            self._open_keyboard(obj)
        return False

    def _focus_changed(self, old: Optional[QWidget], new: Optional[QWidget]):
        if self.editing is not None and new is not self.editing:
            self._stop_editing()
        for widget in (old, new):
            try:
                if widget is not None and widget.parentWidget() is not None:
                    widget.parentWidget().update()  # option rows draw the focus outline
            except RuntimeError:
                pass  # already deleted
        self.refresh_help()

    # Help

    def refresh_help(self):
        mode = "edit" if self.editing else "panel" if self.window.panels else "page"
        self.window.help_bar.set_mode(mode, self.gamepad.connected)
        self._describe(QApplication.focusWidget())

    def _describe(self, widget: Optional[QWidget]):
        title, text = "", ""
        if widget is not None:
            title = widget.property("helpTitle") or ""
        while widget is not None and not text:
            text = widget.toolTip()
            widget = widget.parentWidget()
        self.window.help_bar.set_help(title, text)

    # Controller

    def _gamepad_pressed(self, action: str):
        # The controller keeps sending while the game is in front, so only listen when this window is
        if QApplication.applicationState() != Qt.ApplicationActive or QApplication.activePopupWidget():
            return
        self.wants_keyboard = True
        focused = QApplication.focusWidget()
        if action in DIRECTIONS:
            self.move(action)
        elif action == "a":
            if focused is not None:
                self.activate(focused)
        elif action == "b":
            self.back()
        elif action == "y":
            self.window.show_help_details()
        elif not self.window.panels:
            self._stop_editing()
            self.window.controller_action(action)

    def back(self):
        if self.editing is not None:
            self._stop_editing()
        elif self.window.panels:
            if self.window.panels[-1].dismissable:
                self.window.panels[-1].reject()
        else:
            self.window.controller_action("b")

    def activate(self, widget: QWidget):
        """Does what tapping the widget would do."""
        if isinstance(widget, QAbstractSpinBox):
            self.editing = None if self.editing is widget else widget
            widget.parentWidget().update()
            self.refresh_help()
        elif isinstance(widget, QComboBox):
            widget.showPopup()
        elif isinstance(widget, QLineEdit):
            self._open_keyboard(widget)
        elif isinstance(widget, QAbstractButton):
            widget.click()
        elif isinstance(widget, QAbstractItemView):
            index = widget.currentIndex()
            if index.isValid():
                if widget.selectionMode() == QAbstractItemView.SelectionMode.MultiSelection:
                    widget.selectionModel().select(index, QItemSelectionModel.SelectionFlag.Toggle)
                widget.clicked.emit(index)
        elif hasattr(widget, "activate"):
            widget.activate()

    def _stop_editing(self):
        if self.editing is not None:
            widget, self.editing = self.editing, None
            widget.parentWidget().update()
            self.refresh_help()

    @staticmethod
    def _open_keyboard(field: QLineEdit):
        if field.isReadOnly() or field.property("noKeyboard") or not field.isEnabled():
            return
        from UI.panels import prompt_text
        title = field.property("helpTitle") or field.placeholderText() or "Enter Text"
        text = prompt_text(title, field.text())
        if text is not None:
            field.setText(text)
            field.returnPressed.emit()
            field.editingFinished.emit()

    # Moving focus

    def focus_first(self, root: QWidget, preferred: Optional[QWidget] = None):
        candidates = self._focusable(root)
        if preferred is None and candidates:
            # Skip the Back button unless there's nothing else to do
            preferred = next((widget for widget in candidates if not widget.property("isBack")), candidates[0])
        if preferred is not None:
            preferred.setFocus(Qt.TabFocusReason)
        elif QApplication.focusWidget() is not None:
            QApplication.focusWidget().clearFocus()

    def restore_focus(self, widget: Optional[QWidget]):
        root = self.window.active_root()
        try:
            if widget is not None and widget.isVisible() and root.isAncestorOf(widget):
                widget.setFocus(Qt.OtherFocusReason)
                return
        except RuntimeError:
            pass  # deleted while the panel was open
        self.focus_first(root)

    @staticmethod
    def _focusable(root: QWidget) -> list[QWidget]:
        def accepts_focus(widget: QWidget) -> bool:
            # Qt takes tab focus away from every button in a group but the checked one, which are most sections and tabs
            in_group = isinstance(widget, QAbstractButton) and widget.group() is not None
            return bool(widget.focusPolicy() & (Qt.ClickFocus if in_group else Qt.TabFocus))

        return [
            widget for widget in root.findChildren(QWidget)
            if accepts_focus(widget) and widget.isVisible() and widget.isEnabled()
            and widget.focusProxy() is None and type(widget) is not QScrollArea
            # the text inside of a number belongs to the number
            and not isinstance(widget.parentWidget(), QAbstractSpinBox)
        ]

    def _tab(self, step: int):
        focusable = self._focusable(self.window.active_root())
        candidates = [widget for widget in focusable if widget.focusPolicy() & Qt.TabFocus]
        if not candidates:
            return
        focused = QApplication.focusWidget()
        index = candidates.index(focused) + step if focused in candidates else 0
        self._focus(candidates[index % len(candidates)])

    def move(self, direction: str):
        focused = QApplication.focusWidget()
        root = self.window.active_root()
        if self.editing is not None:
            self.editing.stepBy(1 if direction in ("up", "right") else -1)
            return
        if focused is None or not root.isAncestorOf(focused) or not focused.isVisible():
            self.focus_first(root)
            return
        if isinstance(focused, QAbstractItemView) and self._move_within_list(focused, direction):
            return

        target = self._find_target(root, focused, direction)
        if target is not None:
            self._focus(target)
        elif direction in ("up", "down"):
            self._scroll(root, focused, direction)

    @staticmethod
    def _move_within_list(view: QAbstractItemView, direction: str) -> bool:
        if direction in ("left", "right"):
            return False
        model: QAbstractItemModel = view.model()
        row = view.currentIndex().row() + (1 if direction == "down" else -1)
        if not 0 <= row < model.rowCount():
            return False
        if view.selectionMode() == QAbstractItemView.SelectionMode.MultiSelection:
            view.selectionModel().setCurrentIndex(model.index(row, 0), QItemSelectionModel.SelectionFlag.NoUpdate)
        else:
            view.setCurrentIndex(model.index(row, 0))
        view.scrollTo(model.index(row, 0))
        return True

    def _find_target(self, root: QWidget, focused: QWidget, direction: str) -> Optional[QWidget]:
        dx, dy = _VECTORS[direction]
        origin = self._rect(root, focused, whole_row=bool(dy))
        area = self._scroll_area(focused)
        best: Optional[tuple] = None
        for widget in self._focusable(root):
            if widget is focused:
                continue
            same_area = self._scroll_area(widget) is area
            # Anything scrolled out of view somewhere else can't be judged by its position
            if not same_area and widget.visibleRegion().isEmpty():
                continue
            rect = self._rect(root, widget, whole_row=bool(dy))
            other_area = self._scroll_area(widget)
            if not same_area and other_area is not None:
                # A row that's half scrolled out of view would otherwise seem to be behind the tabs above it
                rect &= self._rect(root, other_area.viewport(), whole_row=False)
            offset = rect.center() - origin.center()
            if dx:
                ahead = offset.x() * dx
                aside = max(0, rect.top() - origin.bottom(), origin.top() - rect.bottom())
                overlapping = rect.left() < origin.right() and origin.left() < rect.right()
            else:
                ahead = offset.y() * dy
                aside = max(0, rect.left() - origin.right(), origin.left() - rect.right())
                overlapping = rect.top() < origin.bottom() and origin.top() < rect.bottom()
            if ahead <= 0 or overlapping:
                continue
            # Stay in the row when going sideways, and finish the current list before going to what's above or below it
            leaving = aside > 0 if dx else area is not None and not same_area
            score = (leaving, ahead + 3 * aside + abs(offset.y() if dx else offset.x()) / 10)
            if best is None or score < best[0]:
                best = (score, widget)
        return best[1] if best else None

    @staticmethod
    def _rect(root: QWidget, widget: QWidget, whole_row: bool) -> QRect:
        # Rows are easier to line up than the differently sized controls at the end of them, but going sideways has to
        # tell apart a control and the button next to it in the same row
        if whole_row and widget.property("inRow"):
            widget = widget.parentWidget()
        return QRect(widget.mapTo(root, QPoint(0, 0)), widget.size())

    @staticmethod
    def _scroll_area(widget: QWidget) -> Optional[QScrollArea]:
        parent = widget.parentWidget()
        while parent is not None and not isinstance(parent, QScrollArea):
            parent = parent.parentWidget()
        return parent

    def _focus(self, widget: QWidget):
        # The rail is one stop: coming back to it lands on the section being shown
        group = widget.group() if isinstance(widget, QAbstractButton) else None
        focused = QApplication.focusWidget()
        if group is not None and group.exclusive() and group.checkedButton() is not None:
            if not (isinstance(focused, QAbstractButton) and focused.group() is group):
                widget = group.checkedButton()
        widget.setFocus(Qt.TabFocusReason)
        area = self._scroll_area(widget)
        if area is not None:
            area.ensureWidgetVisible(widget, 0, 70)

    def _scroll(self, root: QWidget, focused: QWidget, direction: str):
        """With nothing left to focus, scroll instead, so that panels with only text can be read."""
        area = self._scroll_area(focused)
        if area is None:
            area = next((area for area in root.findChildren(QScrollArea) if area.isVisible()), None)
        if area is not None:
            bar = area.verticalScrollBar()
            bar.setValue(bar.value() + (80 if direction == "down" else -80))
