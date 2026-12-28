"""The whole UI has to fit in one window (gamescope only shows one) and be usable with nothing but a controller."""
import ast
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit, QPushButton, QWidget

import localUI
from Class import settingkey
from Module import keyhole
from UI import panels, theme
from UI.gamepad import Gamepad, _LinuxJoystick
from UI.qtlib import FlowGrid, OptionRow
from UI.shell import ProgressPanel

_REPO = Path(__file__).parent.parent
_WINDOWED_CLASSES = {
    "QColorDialog", "QDialog", "QFileDialog", "QInputDialog", "QMenu", "QMenuBar", "QMessageBox", "QProgressDialog",
}


class _WindowWatcher(QObject):
    """Notes every widget that opens as a window, even if only for a moment."""

    def __init__(self):
        super().__init__()
        self.opened = []

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            self.opened.append(type(obj).__name__)
        return False


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    previous_directory = os.getcwd()
    os.chdir(tmp_path_factory.mktemp("data"))
    qt_app = QApplication.instance() or QApplication([])
    qt_app.setStyleSheet(theme.stylesheet())
    qt_app.watcher = _WindowWatcher()
    qt_app.installEventFilter(qt_app.watcher)
    patches = pytest.MonkeyPatch()
    patches.setattr(localUI.KH2RandomizerApp, "_check_for_update", lambda self: None)
    patches.setattr(Gamepad, "_scan_linux", lambda self: None)
    qt_app.main_window = localUI.KH2RandomizerApp()
    qt_app.main_window.resize(1280, 800)
    qt_app.main_window.show()
    qt_app.main_window.recalculate = True
    qt_app.main_window.get_num_enabled_locations()
    yield qt_app
    qt_app.main_window.close()
    patches.undo()
    os.chdir(previous_directory)


@pytest.fixture
def window(app):
    app.main_window.activateWindow()
    app.main_window.show_section(0)
    app.processEvents()
    yield app.main_window
    assert app.main_window.panels == []


def _while_open(action, check):
    """Runs an action that opens a panel, and calls check once it's open. Closes it if check didn't."""
    window = localUI.ShellWindow.current
    failures = []

    def run_check():
        try:
            assert window.panels, "no panel opened"
            check(window)
        except BaseException as failure:  # raising inside of Qt's event loop would only print it
            failures.append(failure)
        while window.panels:
            window.panels[-1].reject()

    QTimer.singleShot(50, run_check)
    result = action()
    if failures:
        raise failures[0]
    return result


def test_nothing_in_the_ui_uses_classes_that_open_windows():
    for path in [_REPO / "localUI.py", _REPO / "updater.py", *(_REPO / "UI").rglob("*.py")]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        assert not names & _WINDOWED_CLASSES, path
        created = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        assert "QComboBox" not in created, f"{path} should use UI.qtlib.ComboBox"


def test_every_button_opens_its_panel_inside_the_window(app, window, monkeypatch):
    monkeypatch.setattr(panels, "show_folder", lambda path: None)
    monkeypatch.setattr(localUI, "show_folder", lambda path: None)
    monkeypatch.setattr(window, "close", lambda: None)
    monkeypatch.setattr(keyhole, "tool", lambda: Path("keyhole"))
    seen = []

    def close_panels():
        while window.panels:
            seen.append(window.panels[-1].windowTitle())
            assert app.focusWidget() is not None and window.panels[-1].layer.isAncestorOf(app.focusWidget())
            window.panels[-1].reject()

    timer = QTimer()
    timer.timeout.connect(close_panels)
    timer.start(10)
    for menu in [window.cosmetics_menu, window.system_menu]:
        for menu_button in menu.findChildren(QPushButton):
            if "Quit" in menu_button.text() or "Generate" in menu_button.text() or menu_button.isCheckable():
                continue
            if menu_button.text() in ("Open Preset Folder",) or menu_button.toolTip() == "Open Custom Music Folder":
                continue
            menu_button.click()
    timer.stop()

    assert {"Load a Preset", "Tourney Mode", "Seed History", "Manage Keyblades", "About", "Daily Seed"} <= set(seen)
    assert app.watcher.opened == ["KH2RandomizerApp"]


def test_tooltips_and_context_menus_never_reach_qt(app, window):
    navigator = window.navigator
    assert navigator.eventFilter(window.seedName, QEvent(QEvent.Type.ToolTip))
    assert navigator.eventFilter(window.seedName, QEvent(QEvent.Type.ContextMenu))


@pytest.mark.parametrize("section", range(12))
def test_controller_can_reach_every_option(app, window, section):
    window.show_section(section)
    menu = window.pages.widget(section)
    navigator = window.navigator
    for tab in range(menu.pages.count()):
        if menu.tab_buttons.button(tab).isHidden():
            continue
        menu._show_tab(tab)
        app.processEvents()
        window.rail_buttons.checkedButton().setFocus()
        reached = {app.focusWidget()}
        frontier = [app.focusWidget()]
        while frontier:
            start = frontier.pop()
            for direction in ("up", "down", "left", "right"):
                start.setFocus()
                if navigator._scroll_area(start) is not None:
                    navigator._scroll_area(start).ensureWidgetVisible(start, 0, 70)
                navigator.move(direction)
                if app.focusWidget() not in reached:
                    reached.add(app.focusWidget())
                    frontier.append(app.focusWidget())
        missed = set(navigator._focusable(window.body)) - reached
        assert set(window.rail_buttons.buttons()) <= reached
        assert {button.text() for button in menu.tab_buttons.buttons() if button.isVisible() and button not in reached} == set()
        assert not missed, [(type(widget).__name__, widget.property("helpTitle"), getattr(widget, "text", str)(), widget.toolTip()) for widget in missed]


def test_arrows_go_from_the_sections_to_the_tabs_to_the_options(app, window):
    menu = window.widgets[0]
    menu._show_tab(0)
    window.rail_buttons.button(0).setFocus()
    window.navigator.move("down")
    assert app.focusWidget() is window.rail_buttons.button(1)

    menu.tab_buttons.button(0).setFocus()
    window.navigator.move("down")
    assert app.focusWidget() is next(iter(menu.tristate_selectors.values()))


def test_controller_changes_each_kind_of_option(app, window):
    locations = window.widgets[0]
    navigator = window.navigator

    selector = next(iter(locations.tristate_selectors.values()))
    before = selector.currentIndex()
    navigator.activate(selector)
    assert selector.currentIndex() == (before + 1) % 3
    selector.setCurrentIndex(before)

    locations._show_tab(1)
    _, number = locations.widgets_and_settings_by_name[settingkey.STARTING_UNLOCKS_SP]
    number.setFocus()
    value = number.value()
    navigator.activate(number)
    assert window.help_bar.mode == "edit"
    navigator.move("left")
    navigator.back()
    assert number.value() == value - 1 == window.settings.get(settingkey.STARTING_UNLOCKS_SP)
    navigator.move("left")
    assert number.value() == value - 1  # back to moving around


def test_choosing_from_a_combo_box(app, window):
    _, combo_box = window.widgets[2].widgets_and_settings_by_name[settingkey.HINT_SYSTEM]
    original = combo_box.currentIndex()

    def pick_next(_):
        window.navigator.move("down")
        window.navigator.activate(app.focusWidget())

    _while_open(combo_box.showPopup, pick_next)
    assert combo_box.currentIndex() == original + 1
    combo_box.setCurrentIndex(original)


def test_on_screen_keyboard(app, window, monkeypatch):
    monkeypatch.setattr(window.navigator, "wants_keyboard", True)

    def type_name(_):
        panel = window.panels[-1]
        for key in panel.keyboard.keys[10:13]:
            window.navigator.activate(key)
        panel.accept()

    assert _while_open(lambda: panels.prompt_text("Name"), type_name) == "qwe"
    assert _while_open(lambda: panels.prompt_text("Name", "kept"), lambda _: window.navigator.back()) is None


def test_multi_select_settings_change_all_at_once(app, window):
    menu = window.widgets[3]
    setting, check_boxes = menu.widgets_and_settings_by_name[settingkey.JUNK_ITEMS]
    original = window.settings.get(settingkey.JUNK_ITEMS)

    menu.select_choices(settingkey.JUNK_ITEMS, setting.choice_keys[:2])
    assert [check_box.isChecked() for check_box in check_boxes[:3]] == [True, True, False]
    check_boxes[2].click()
    assert window.settings.get(settingkey.JUNK_ITEMS) == setting.choice_keys[:3]
    menu.select_choices(settingkey.JUNK_ITEMS, original)


def test_file_browser_saves_with_extension_and_asks_before_replacing(app, window, tmp_path):
    (tmp_path / "taken.zip").write_text("original")
    browser = panels.FileBrowser("Save", tmp_path, "Seed (*.zip)", save_name="seed")
    browser._confirm()
    assert browser.chosen == [tmp_path / "seed.zip"]

    browser = panels.FileBrowser("Save", tmp_path, "Seed (*.zip)", save_name="taken.zip")
    _while_open(browser._confirm, lambda _: window.navigator.back())
    assert browser.chosen == []


def test_file_browser_lists_only_what_can_be_chosen(app, window, tmp_path):
    (tmp_path / "folder").mkdir()
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "preset.JSON").write_text("{}")
    (tmp_path / "other.txt").write_text("")

    browser = panels.FileBrowser("Open", tmp_path, "Preset (*.json)")
    assert [browser.list.item(i).text() for i in range(browser.list.count())] == ["folder", "preset.JSON"]
    assert not browser.confirm_button.isEnabled()
    browser._item_clicked(browser.list.item(1))
    assert browser.chosen == [tmp_path / "preset.JSON"]

    browser.go(tmp_path / "does-not-exist")
    assert browser.directory == tmp_path


def test_window_stays_open_while_work_is_running(app, window):
    progress = ProgressPanel("Working")
    progress.start()
    assert not window.close()
    window.navigator.back()
    assert window.panels == [progress]
    progress.close()


def test_tapping_anywhere_on_a_row_toggles_it(app, window):
    check_box = QCheckBox("Option")
    row = OptionRow(check_box)
    row.resize(600, 56)
    QTest.mouseClick(row, Qt.LeftButton, pos=QPoint(4, 28))
    assert check_box.isChecked()


def test_flow_grid_closes_gaps_left_by_hidden_rows(app):
    parent = QWidget()
    layout = FlowGrid(column_width=100, max_columns=2, spacing=0)
    parent.setLayout(layout)
    fields = [QLineEdit() for _ in range(3)]
    for field in fields:
        field.setMinimumSize(10, 50)
        layout.addWidget(field)
    parent.resize(200, 100)

    fields[0].hide()
    layout._arrange(parent.rect(), apply=True)
    assert [field.pos().toTuple() for field in fields[1:]] == [(0, 0), (100, 0)]


def test_joystick_events_become_actions():
    joystick = SimpleNamespace(
        buttons=["a", "b", None], axes=[("left", "right"), (None, "l2"), None]
    )

    def held(before, value, kind, number):
        return Gamepad.apply_linux_event(joystick, before, value, kind, number)

    assert held(set(), 1, 1, 0) == {"a"}
    assert held({"a"}, 0, 1, 0) == set()
    assert held(set(), 1, 1 | 0x80, 0) == set()  # initial state
    assert held(set(), -32767, 2, 0) == {"left"}
    assert held({"left"}, 32767, 2, 0) == {"right"}
    assert held({"left"}, 3000, 2, 0) == set()  # stick drift
    assert held(set(), -32767, 2, 1) == set()  # trigger at rest
    assert held(set(), 20000, 2, 1) == {"l2"}
    assert held(set(), 32767, 2, 2) == set()


def test_the_same_press_from_two_devices_counts_once(app, monkeypatch):
    monkeypatch.setattr(Gamepad, "_scan_linux", lambda self: None)
    parent = QObject()
    gamepad = Gamepad(parent)
    pressed = []
    gamepad.pressed.connect(pressed.append)
    gamepad.set_held("real", {"a"})
    gamepad.set_held("virtual", {"a"})
    assert pressed == ["a"]


def test_joysticks_without_an_a_button_are_ignored(tmp_path, monkeypatch):
    fcntl = pytest.importorskip("fcntl")
    monkeypatch.setattr(fcntl, "ioctl", lambda *args: 0)  # leaves the button map empty, like a mouse's
    device = tmp_path / "js0"
    device.write_bytes(b"")
    with pytest.raises(OSError):
        _LinuxJoystick(str(device))
