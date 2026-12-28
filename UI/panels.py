"""The standard panels: messages, questions, lists, text entry and choosing files."""
import fnmatch
import os
import re
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, QStorageInfo, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QVBoxLayout, QWidget
)

from Module import platformutils
from Module.resources import resource_path
from UI.shell import Panel, ShellWindow

APP_TITLE = "KH2 Seed Generator"


def button_text(text: str) -> str:
    """Buttons and check boxes take a lone & as marking a keyboard shortcut, and leave it out."""
    return text.replace("&", "&&")


def _push_button(text: str, onclick, css_class: str = "") -> QPushButton:
    button = QPushButton(button_text(text))
    button.setProperty("cssClass", css_class)
    button.clicked.connect(lambda *_: onclick())
    return button


class _MessagePanel(Panel):

    def __init__(self, body: str, title: str, accept_text: str, reject_text: str = "", rich_text: bool = False):
        super().__init__(title)
        label = QLabel(body)
        label.setProperty("cssClass", "body")
        label.setTextFormat(Qt.RichText if rich_text else Qt.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout = QVBoxLayout(self)
        layout.addWidget(label)
        layout.addStretch()
        self.accept_button = _push_button(accept_text, self.accept, "primary" if reject_text else "")
        self.footer = [self.accept_button]
        if reject_text:
            self.footer.append(_push_button(reject_text, self.reject))

    def initial_focus(self) -> QWidget:
        return self.accept_button


def show_alert(body: str, title: str = APP_TITLE, rich_text: bool = False):
    _MessagePanel(body, title, "OK", rich_text=rich_text).exec()


def confirm(body: str, title: str = APP_TITLE, accept_text: str = "Yes", reject_text: str = "No") -> bool:
    return bool(_MessagePanel(body, title, accept_text, reject_text).exec())


class _ChoicePanel(Panel):

    def __init__(self, title: str, choices: list[str], current: int, help_text: str):
        super().__init__(title)
        self.chosen: Optional[int] = None
        self.current: Optional[QPushButton] = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        orb = QIcon(resource_path("static/icons/misc/ability-on.png"))
        for index, choice in enumerate(choices):
            button = _push_button(choice, lambda i=index: self._choose(i), "choice")
            if index == current:
                button.setCheckable(True)
                button.setChecked(True)
                button.setIcon(orb)
                self.current = button
            layout.addWidget(button)
        if help_text:
            label = QLabel(help_text.strip())
            label.setProperty("cssClass", "body")
            label.setWordWrap(True)
            label.setContentsMargins(8, 12, 8, 0)
            layout.addWidget(label)
        layout.addStretch()

    def initial_focus(self) -> Optional[QWidget]:
        return self.current

    def _choose(self, index: int):
        self.chosen = index
        self.accept()


def choose(title: str, choices: list[str], current: int = -1, help_text: str = "") -> Optional[int]:
    """Lists the choices. Returns the index of the one picked, or None."""
    if not choices:
        show_alert("Nothing to choose from.", title=title)
        return None
    panel = _ChoicePanel(title, choices, current, help_text)
    panel.exec()
    return panel.chosen


class _Keyboard(QWidget):
    _LETTERS = ["1234567890", "qwertyuiop", "asdfghjkl-", "zxcvbnm._/"]
    _SYMBOLS = ["1234567890", "!@#$%^&*()", "[]{}+=~`|\\", ":;'\",<>?_/"]

    def __init__(self, field: QLineEdit):
        super().__init__()
        self.field = field
        self.shift = False
        self.symbols = False
        self.keys: list[QPushButton] = []

        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        for position in range(40):
            key = QPushButton()
            key.setStyleSheet("QPushButton { height: 48px; padding: 0px; border-radius: 8px; }")
            key.setFocusPolicy(Qt.TabFocus)  # tapping a key leaves the cursor in the field
            key.clicked.connect(lambda _=False, k=key: self.field.insert(k.text().replace("&&", "&")))
            self.keys.append(key)
            layout.addWidget(key, position // 10, position % 10)
        for column, span, text, action in [
            (0, 2, "Shift", self._toggle_shift), (2, 2, "?123", self._toggle_symbols),
            (4, 3, "Space", lambda: self.field.insert(" ")), (7, 3, "Delete", self.field.backspace),
        ]:
            key = _push_button(text, action)
            key.setFocusPolicy(Qt.TabFocus)
            layout.addWidget(key, 4, column, 1, span)
        self._relabel()

    def _toggle_shift(self):
        self.shift = not self.shift
        self._relabel()

    def _toggle_symbols(self):
        self.symbols = not self.symbols
        self._relabel()

    def _relabel(self):
        characters = "".join(self._SYMBOLS if self.symbols else self._LETTERS)
        for key, character in zip(self.keys, characters):
            key.setText(button_text(character.upper() if self.shift else character))


class _TextPanel(Panel):
    panel_width = 720

    def __init__(self, title: str, text: str):
        super().__init__(title)
        self.field = QLineEdit(text)
        self.field.setProperty("noKeyboard", True)
        self.field.returnPressed.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.addWidget(self.field)
        self.keyboard: Optional[_Keyboard] = None
        if ShellWindow.current.navigator.wants_keyboard:
            self.keyboard = _Keyboard(self.field)
            layout.addWidget(self.keyboard)
        layout.addStretch()
        self.footer = [_push_button("Done", self.accept, "primary")]

    def initial_focus(self) -> QWidget:
        return self.keyboard.keys[10] if self.keyboard else self.field


def prompt_text(title: str, text: str = "") -> Optional[str]:
    """Asks for a line of text, with an on-screen keyboard if there may not be a real one. Returns None if canceled."""
    panel = _TextPanel(title, text)
    return panel.field.text() if panel.exec() else None


class FileBrowser(Panel):
    """
    Chooses files and folders. The system's own file dialogs always open a separate window.

    file_filter takes the usual form, for example "Settings Preset (*.json)".
    """
    panel_width = 900
    scrolls = False

    def __init__(self, title: str, start: Optional[Path], file_filter: str = "", folder: bool = False,
                 multiple: bool = False, save_name: Optional[str] = None):
        super().__init__(title)
        self.folder = folder
        self.multiple = multiple
        self.saving = save_name is not None
        self.patterns = [pattern.lower() for pattern in re.findall(r"\*[^\s)]*", file_filter)] or ["*"]
        self.directory = Path.home()
        self.chosen: list[Path] = []

        self.path_field = QLineEdit()
        self.path_field.setProperty("helpTitle", "Location")
        self.path_field.returnPressed.connect(self._path_entered)

        shortcuts = QHBoxLayout()
        shortcuts.setSpacing(6)
        shortcuts.addWidget(_push_button("Up", lambda: self.go(self.directory.parent)))
        shortcuts.addWidget(_push_button("Places", self._choose_place))
        if folder or self.saving:
            shortcuts.addWidget(_push_button("New Folder", self._new_folder))
        shortcuts.addStretch()
        self.show_hidden = QCheckBox("Show hidden")
        self.show_hidden.toggled.connect(lambda _: self.go(self.directory))
        shortcuts.addWidget(self.show_hidden)

        self.list = QListWidget()
        self.list.setIconSize(QSize(24, 24))
        self.list.itemClicked.connect(self._item_clicked)
        self.status = QLabel()
        self.status.setProperty("cssClass", "body")
        self.status.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.path_field)
        layout.addLayout(shortcuts)
        layout.addWidget(self.list, stretch=1)
        layout.addWidget(self.status)
        self.name_field = QLineEdit(save_name or "")
        self.name_field.setProperty("helpTitle", "File Name")
        if self.saving:
            layout.addWidget(self.name_field)

        text = "Use This Folder" if folder else "Save Here" if self.saving else "Open"
        self.confirm_button = _push_button(text, self._confirm, "primary")
        self.footer = [self.confirm_button]
        self.go(start if start is not None and start.is_dir() else Path.home())

    def initial_focus(self) -> QWidget:
        return self.confirm_button if self.saving else self.list

    def go(self, directory: Path):
        try:
            entries = sorted(directory.iterdir(), key=lambda entry: entry.name.lower())
        except OSError as error:
            self.status.setText(f"Can't open {directory}: {error.strerror or error}")
            return
        self.directory = directory
        self.path_field.setText(str(directory))
        self.list.clear()
        self.chosen = []

        folder_icon = QIcon(resource_path("static/icons/misc/folder-open.png"))
        folders, files = [], []
        for entry in entries:
            if entry.name.startswith(".") and not self.show_hidden.isChecked():
                continue
            try:
                if entry.is_dir():
                    folders.append(entry)
                elif any(fnmatch.fnmatch(entry.name.lower(), pattern) for pattern in self.patterns):
                    files.append(entry)
            except OSError:
                continue  # for example, a link to somewhere that isn't readable
        for entry in folders + ([] if self.folder else files):
            item = QListWidgetItem(entry.name)
            item.setData(Qt.UserRole, str(entry))
            if entry in folders:
                item.setIcon(folder_icon)
                item.setData(Qt.UserRole + 1, True)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
            self.list.clearSelection()
        self._refresh_status()

    def _refresh_status(self):
        if not self.folder and not self.saving:
            self.confirm_button.setEnabled(bool(self.chosen))
        if self.chosen and not self.saving:
            self.status.setText("Selected: " + ", ".join(path.name for path in self.chosen))
        elif self.list.count() == 0:
            self.status.setText("Nothing to show in this folder.")
        else:
            self.status.setText("")

    def _item_clicked(self, item: QListWidgetItem):
        path = Path(item.data(Qt.UserRole))
        if item.data(Qt.UserRole + 1):
            self.go(path)
            return
        if self.saving:
            self.name_field.setText(path.name)
        elif self.multiple and path in self.chosen:
            self.chosen.remove(path)
        elif self.multiple:
            self.chosen.append(path)
        else:
            self.chosen = [path]
        self._refresh_status()

    def _path_entered(self):
        path = Path(self.path_field.text().strip()).expanduser()
        if path.is_file() and not self.folder and not self.saving:
            self.go(path.parent)
            self.chosen = [path]
            self._refresh_status()
        elif path != self.directory:
            self.go(path)

    def _choose_place(self):
        places = {"Home": Path.home()}
        for library in (".local/share/Steam/steamapps/common", ".steam/steam/steamapps/common"):
            if (Path.home() / library).is_dir():
                places["Steam Games"] = Path.home() / library
                break
        for volume in QStorageInfo.mountedVolumes():
            root = volume.rootPath()
            # Skip the many internal mounts on Linux
            if volume.isReady() and (platformutils.is_windows() or root.startswith(("/run/media/", "/media/", "/mnt/"))):
                places[f"{volume.displayName()} ({root})"] = Path(root)
        if not platformutils.is_windows():
            places["Whole System (/)"] = Path("/")
        index = choose("Places", list(places))
        if index is not None:
            self.go(list(places.values())[index])

    def _new_folder(self):
        name = prompt_text("New Folder")
        if not name:
            return
        try:
            (self.directory / name).mkdir()
        except OSError as error:
            show_alert(f"Could not create the folder: {error.strerror or error}", title="New Folder")
            return
        self.go(self.directory / name)

    def _confirm(self):
        if self.folder:
            self.chosen = [self.directory]
        elif self.saving:
            name = self.name_field.text().strip()
            if not name:
                self.status.setText("Enter a file name first.")
                return
            suffix = self.patterns[0][1:]
            if suffix and not name.lower().endswith(suffix):
                name += suffix
            path = self.directory / name
            if not os.access(self.directory, os.W_OK):
                show_alert(f"Files can't be saved in {self.directory}.", title=self.windowTitle())
                return
            if path.exists() and not confirm(f"{name} already exists. Replace it?", accept_text="Replace",
                                             reject_text="Cancel"):
                return
            self.chosen = [path]
        self.accept()


def choose_folder(title: str, start: Optional[Path] = None) -> Optional[Path]:
    browser = FileBrowser(title, start, folder=True)
    return browser.chosen[0] if browser.exec() else None


def choose_file(title: str, file_filter: str = "") -> Optional[Path]:
    browser = FileBrowser(title, None, file_filter)
    return browser.chosen[0] if browser.exec() else None


def choose_files(title: str, file_filter: str = "") -> list[Path]:
    browser = FileBrowser(title, None, file_filter, multiple=True)
    return browser.chosen if browser.exec() else []


def choose_save_file(title: str, file_name: str, start: Optional[Path], file_filter: str) -> Optional[Path]:
    browser = FileBrowser(title, start, file_filter, save_name=file_name)
    return browser.chosen[0] if browser.exec() else None


def show_folder(path: Path):
    """Opens a folder in the file manager, or says where it is when there's no way to show one."""
    path = Path(path).absolute()
    if platformutils.in_gamescope():
        QApplication.clipboard().setText(str(path))
        show_alert(f"{path}\n\nThe location has been copied. Switch to desktop mode to open it.", title="Folder Location")
    else:
        platformutils.open_folder(path)


def open_link(url: str):
    """Opens a web page in the browser, or shows the address when there's no way to show one."""
    if platformutils.in_gamescope():
        QApplication.clipboard().setText(url)
        show_alert(f"{url}\n\nThe address has been copied.", title="Web Page")
    else:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(url))
