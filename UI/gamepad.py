"""
Reads game controllers without extra dependencies: the joystick API on Linux (which includes the virtual controller
Steam provides on a Steam Deck) and XInput on Windows. Emits the name of each action as it gets pressed.
"""
import array
import ctypes
import glob
import os
import struct
import sys
import time

from PySide6.QtCore import QObject, QSocketNotifier, QTimer, Signal

DIRECTIONS = ("up", "down", "left", "right")

_STICK_THRESHOLD = 0.6
_REPEAT_DELAY_MS = 400
_REPEAT_INTERVAL_MS = 110
_RESCAN_INTERVAL_MS = 2000
# Steam can expose a controller twice (the real one and its virtual one), so the same press arrives from both
_DUPLICATE_SECONDS = 0.05

# Linux input event codes
_BUTTONS = {
    0x130: "a", 0x131: "b", 0x133: "x", 0x134: "y",
    0x136: "l1", 0x137: "r1", 0x138: "l2", 0x139: "r2",
    0x220: "up", 0x221: "down", 0x222: "left", 0x223: "right",
}
# axis code: (action when negative, action when positive)
_AXES = {
    0x00: ("left", "right"), 0x01: ("up", "down"),
    0x02: (None, "l2"), 0x05: (None, "r2"),
    0x10: ("left", "right"), 0x11: ("up", "down"),
}

# XInput button masks
_XINPUT_BUTTONS = {
    0x0001: "up", 0x0002: "down", 0x0004: "left", 0x0008: "right",
    0x0100: "l1", 0x0200: "r1", 0x1000: "a", 0x2000: "b", 0x4000: "x", 0x8000: "y",
}


class _XInputState(ctypes.Structure):
    _fields_ = [
        ("packet", ctypes.c_uint32), ("buttons", ctypes.c_uint16),
        ("left_trigger", ctypes.c_uint8), ("right_trigger", ctypes.c_uint8),
        ("left_x", ctypes.c_int16), ("left_y", ctypes.c_int16),
        ("right_x", ctypes.c_int16), ("right_y", ctypes.c_int16),
    ]


class _LinuxJoystick:
    def __init__(self, path: str):
        import fcntl
        self.path = path
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            axis_map = array.array("B", [0] * 64)
            fcntl.ioctl(self.fd, 0x80406A32, axis_map)  # JSIOCGAXMAP
            button_map = array.array("H", [0] * 512)
            fcntl.ioctl(self.fd, 0x84006A34, button_map)  # JSIOCGBTNMAP
            name = array.array("B", [0] * 128)
            fcntl.ioctl(self.fd, 0x80806A13, name)  # JSIOCGNAME(128)
        except OSError:
            os.close(self.fd)
            raise
        self.axes = [_AXES.get(code) for code in axis_map]
        self.buttons = [_BUTTONS.get(code) for code in button_map]
        if "a" not in self.buttons:
            os.close(self.fd)
            # my mouse and my motherboard's lighting both show up as joysticks
            raise OSError(f"{path} isn't a game controller")
        # Sony's driver names the face buttons by position, Xbox's by label, so square and triangle are the other way around
        if any(sony in name.tobytes() for sony in (b"Sony", b"DualSense", b"DualShock", b"PLAYSTATION")):
            self.buttons = [{"x": "y", "y": "x"}.get(action, action) for action in self.buttons]


class Gamepad(QObject):
    pressed = Signal(str)
    connected_changed = Signal(bool)

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self.connected = False
        self._held: dict[object, set[str]] = {}
        self._last_press: dict[str, tuple[object, float]] = {}
        self._joysticks: dict[str, tuple[_LinuxJoystick, QSocketNotifier]] = {}

        self._repeating = ""
        self._repeat_timer = QTimer(self)
        self._repeat_timer.timeout.connect(self._repeat)

        self._poll_timer = QTimer(self)
        if sys.platform.startswith("linux"):
            self._poll_timer.timeout.connect(self._scan_linux)
            self._poll_timer.start(_RESCAN_INTERVAL_MS)
            self._scan_linux()
        elif sys.platform == "win32":
            try:
                self._xinput = ctypes.WinDLL("xinput1_4.dll")
            except OSError:
                return
            self._poll_timer.timeout.connect(self._poll_windows)
            self._poll_timer.start(_RESCAN_INTERVAL_MS)

    # Actions, shared by both platforms

    def set_held(self, device: object, held: set[str]):
        """Updates which actions a device is holding down, emitting the ones that are new."""
        before = self._held.get(device, set())
        self._held[device] = held
        for action in sorted(held - before):
            last_device, last_time = self._last_press.get(action, (device, 0.0))
            now = time.monotonic()
            if last_device != device and now - last_time < _DUPLICATE_SECONDS:
                continue
            self._last_press[action] = (device, now)
            if action in DIRECTIONS:
                self._repeating = action
                self._repeat_timer.start(_REPEAT_DELAY_MS)
            self.pressed.emit(action)
        if self._repeating and not any(self._repeating in actions for actions in self._held.values()):
            self._repeating = ""
            self._repeat_timer.stop()

    def _repeat(self):
        self._repeat_timer.setInterval(_REPEAT_INTERVAL_MS)
        if self._repeating:
            self.pressed.emit(self._repeating)

    def _set_connected(self, connected: bool):
        if connected != self.connected:
            self.connected = connected
            self.connected_changed.emit(connected)

    # Linux

    def _scan_linux(self):
        for path in glob.glob("/dev/input/js*"):
            if path in self._joysticks:
                continue
            try:
                joystick = _LinuxJoystick(path)
            except OSError:
                continue  # not readable by this user, or already gone
            notifier = QSocketNotifier(joystick.fd, QSocketNotifier.Type.Read, self)
            notifier.activated.connect(lambda *_, p=path: self._read_linux(p))
            self._joysticks[path] = (joystick, notifier)
        self._set_connected(len(self._joysticks) > 0)

    def _read_linux(self, path: str):
        if path not in self._joysticks:
            return
        joystick, notifier = self._joysticks[path]
        try:
            data = os.read(joystick.fd, 8 * 64)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:  # unplugged
            notifier.setEnabled(False)
            notifier.deleteLater()
            os.close(joystick.fd)
            del self._joysticks[path]
            self.set_held(path, set())
            self._set_connected(len(self._joysticks) > 0)
            return
        for _, value, kind, number in struct.iter_unpack("IhBB", data):
            self.set_held(path, self.apply_linux_event(joystick, self._held.get(path, set()), value, kind, number))

    @staticmethod
    def apply_linux_event(joystick, held: set[str], value: int, kind: int, number: int) -> set[str]:
        """Returns the held actions after a joystick event."""
        held = set(held)
        if kind & 0x80:
            return held  # the initial state, sent when opening the device
        if kind == 1:
            action = joystick.buttons[number]
            if action:
                held.discard(action)
                if value:
                    held.add(action)
        elif kind == 2 and joystick.axes[number]:
            negative, positive = joystick.axes[number]
            held -= {negative, positive}
            position = value / 32767
            if negative and position < -_STICK_THRESHOLD:
                held.add(negative)
            elif positive and position > (_STICK_THRESHOLD if negative else 0):
                held.add(positive)
        return held

    # Windows

    def _poll_windows(self):
        state = _XInputState()
        connected = False
        # shortcut: checks controller slots 0 and 1 only, raise to 4 if someone plays with more than two connected
        for slot in range(2):
            if self._xinput.XInputGetState(slot, ctypes.byref(state)) != 0:
                self.set_held(slot, set())
                continue
            connected = True
            held = {action for mask, action in _XINPUT_BUTTONS.items() if state.buttons & mask}
            for value, negative, positive in ((state.left_x, "left", "right"), (state.left_y, "down", "up")):
                if value / 32767 < -_STICK_THRESHOLD:
                    held.add(negative)
                elif value / 32767 > _STICK_THRESHOLD:
                    held.add(positive)
            if state.left_trigger > 127:
                held.add("l2")
            if state.right_trigger > 127:
                held.add("r2")
            self.set_held(slot, held)
        self._poll_timer.setInterval(16 if connected else _RESCAN_INTERVAL_MS)
        self._set_connected(connected)
