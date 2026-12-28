from typing import Optional

from PIL import Image
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QAbstractSpinBox, QButtonGroup, QCheckBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton,
    QScrollArea, QSpinBox, QStackedWidget, QVBoxLayout, QWidget
)

import Class.seedSettings
from Class.seedSettings import WorldRandomizationTristate, ProgressionChainSelect, SeedSettings, Toggle, IntSpinner, \
    FloatSpinner, SingleSelect, MultiSelect
from List.configDict import locationType
from Module.resources import resource_path
from UI import theme
from UI.Submenus.ProgressionWidgets import ProgressionWidget
from UI.qtlib import ComboBox, FlowGrid, MenuActions, OptionRow, Segmented, button, button_text, menu_button, \
    set_css_class


class KH2Submenu(QWidget):
    """
    A section of settings. Each column becomes a tab within the section, and holds one or more groups of options.
    """

    def __init__(self, title: str, settings: SeedSettings, hue: theme.Hue = theme.NEUTRAL):
        super().__init__()

        self.title = title
        self.settings = settings
        self.hue = hue
        self.widgets_and_settings_by_name = {}
        self.auxiliary_widgets: dict[str, QWidget] = {}
        self.groups_by_id: dict[str, QWidget] = {}

        self.pending_column: Optional[QVBoxLayout] = None
        self.pending_column_title = ""
        self.pending_column_groups: list[QWidget] = []
        self.pending_group: Optional[FlowGrid] = None
        self.pending_group_header_widget: Optional[QWidget] = None

        self.tristate_selectors: dict[str, Segmented] = {}

        # These get shown and hidden while being built, and a widget without a parent would show as its own window
        self.tab_bar = QWidget(self)
        tab_bar_layout = QHBoxLayout(self.tab_bar)
        tab_bar_layout.setContentsMargins(0, 0, 0, 0)
        tab_bar_layout.setSpacing(4)
        self.tab_buttons = QButtonGroup(self)
        self.tab_groups: list[list[QWidget]] = []
        self.pages = QStackedWidget(self)
        self.tab_buttons.idClicked.connect(self.pages.setCurrentIndex)

    def start_column(self, title: str = ""):
        """Starts a new tab. The title is only shown if there's more than one."""
        self.pending_column = QVBoxLayout()
        self.pending_column.setContentsMargins(0, 0, 8, 0)
        self.pending_column.setSpacing(10)
        self.pending_column_title = title
        self.pending_column_groups = []

    def end_column(self):
        self.pending_column.addStretch()
        content = QWidget()
        content.setObjectName("scrollContent")
        content.setLayout(self.pending_column)
        scroll_area = QScrollArea()
        scroll_area.setWidget(content)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        index = self.pages.addWidget(scroll_area)

        tab = QPushButton(button_text(self.pending_column_title))
        set_css_class(tab, "subTab")
        tab.setCheckable(True)
        tab.setChecked(index == 0)
        self.tab_buttons.addButton(tab, index)
        self.tab_bar.layout().addWidget(tab)
        self.tab_groups.append(self.pending_column_groups)
        self.pending_column = None

    def start_group(self):
        self.pending_group = FlowGrid()

    def end_group(self, title: str="", group_id: str=""):
        pending_group = self.pending_group
        if pending_group is None:
            print("No pending group to end")
            return

        frame = self.make_styled_frame(
            layout=pending_group,
            hue=self.hue,
            title=title,
            header_widget=self.pending_group_header_widget,
        )

        self.pending_column.addWidget(frame)
        self.pending_column_groups.append(frame)
        self.pending_group = None
        self.pending_group_header_widget = None

        if group_id != '':
            self.groups_by_id[group_id] = frame

    def add_labeled_widget(
            self,
            widget: QWidget,
            label_text: str,
            tooltip: str = "",
            auxiliary_widget: Optional[QWidget] = None,
            wide: bool = False,
    ):
        """Adds a row for a widget. Wide ones get a line to themselves, and fill it."""
        row = OptionRow(widget, label_text, tooltip, hue=self.hue, auxiliary_widget=auxiliary_widget, wide=wide)
        self.pending_group.addWidget(row)

    def add_option(self, setting_name: str, auxiliary_widget: Optional[QWidget] = None):
        setting = Class.seedSettings.settings_by_name[setting_name]

        if isinstance(setting, Toggle):
            widget = self.make_check_box(setting_name)
        elif isinstance(setting, IntSpinner):
            widget = self.make_int_spin_box(setting_name)
        elif isinstance(setting, FloatSpinner):
            widget = self.make_double_spin_box(setting_name)
        elif isinstance(setting, SingleSelect):
            widget = self.make_combo_box(setting_name)
        elif isinstance(setting, MultiSelect):
            widget = self.make_multiselect_check_boxes(setting_name)
        elif isinstance(setting, WorldRandomizationTristate):
            widget = None  # Handled elsewhere
        elif isinstance(setting, ProgressionChainSelect):
            widget = ProgressionWidget(self.settings,setting_name)
        else:
            print('Unknown setting type')
            return

        if isinstance(widget, list):
            for check_box in widget:
                self.add_labeled_widget(check_box, "", setting.tooltip)
        elif isinstance(widget, QCheckBox):
            widget.setText(button_text(setting.ui_label))
            self.add_labeled_widget(widget, "", setting.tooltip, auxiliary_widget)
        else:
            wide = isinstance(widget, ProgressionWidget)
            self.add_labeled_widget(widget, setting.ui_label, setting.tooltip, auxiliary_widget, wide)
        self.widgets_and_settings_by_name[setting_name] = (setting, widget)
        if auxiliary_widget is not None:
            self.auxiliary_widgets[setting_name] = auxiliary_widget

    def set_option_visibility(self, name: str, visible: bool):
        (_, widget) = self.widgets_and_settings_by_name[name]
        # Each control is in a row along with its label
        for control in widget if isinstance(widget, list) else [widget]:
            control.parentWidget().setVisible(visible)

    def set_auxiliary_visibility(self, name: str, visible: bool):
        widget = self.auxiliary_widgets.get(name, None)
        if widget is not None:
            widget.setVisible(visible)

    def set_group_visibility(self, group_id: str, visible: bool):
        if group_id in self.groups_by_id:
            widget = self.groups_by_id[group_id]
            widget.setVisible(visible)
            self._refresh_tabs()

    def set_group_widget(self, widget: QWidget):
        if self.pending_group:
            self.pending_group_header_widget = widget

    def add_multiselect_tristate(self, setting_name: str):
        setting: WorldRandomizationTristate = Class.seedSettings.settings_by_name[setting_name]
        rows = []
        for choice_key, choice_value in zip(setting.choice_keys, setting.choice_values):
            selector = Segmented(["Random", "Vanilla", "Junk"])
            self.tristate_selectors[choice_key] = selector
            label = "Levels (Sora's Heart)" if choice_key == locationType.Level else choice_value
            row = OptionRow(
                selector, label, setting.tooltip, icon=resource_path(setting.choice_icons[choice_key]), hue=self.hue
            )
            self.pending_group.addWidget(row)
            rows.append(row)

        self.widgets_and_settings_by_name[setting_name] = (setting, rows)
        self.update_widget(setting_name)
        for selector in self.tristate_selectors.values():
            selector.currentIndexChanged.connect(lambda _: self._update_multi_tristate(setting))

    def make_multiselect_check_boxes(self, setting_name: str) -> list[QCheckBox]:
        setting: MultiSelect = Class.seedSettings.settings_by_name[setting_name]
        selected_keys = self.settings.get(setting_name)
        widgets = []
        for choice_key, choice_value in zip(setting.choice_keys, setting.choice_values):
            check_box = QCheckBox(button_text(choice_value))
            if setting.choice_icons is not None:
                check_box.setIcon(QIcon(resource_path(setting.choice_icons[choice_key])))
                check_box.setIconSize(QSize(34, 34))
            check_box.setChecked(choice_key in selected_keys)
            check_box.toggled.connect(lambda _: self._update_multi_select(setting))
            widgets.append(check_box)
        return widgets

    def select_choices(self, setting_name: str, selected_keys: list):
        """Changes every choice of a multi-select setting at once."""
        self.settings.set(setting_name, selected_keys)
        self.update_widget(setting_name)

    def finalizeMenu(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.tab_bar.layout().addStretch()
        layout.addWidget(self.tab_bar)
        layout.addWidget(self.pages, stretch=1)
        self.setLayout(layout)
        self._refresh_tabs()

    def _refresh_tabs(self):
        """Hides the tabs that currently have nothing in them."""
        # Hidden until told otherwise, so don't ask whether a group is visible: the page it's on may not be
        has_content = [any(not group.isHidden() for group in groups) for groups in self.tab_groups]
        for index, visible in enumerate(has_content):
            self.tab_buttons.button(index).setVisible(visible)
        self.tab_bar.setVisible(sum(has_content) > 1)
        if has_content and not has_content[self.pages.currentIndex()] and True in has_content:
            self._show_tab(has_content.index(True))

    def _show_tab(self, index: int):
        self.tab_buttons.button(index).setChecked(True)
        self.pages.setCurrentIndex(index)

    def next_tab(self, step: int):
        tabs = [i for i in range(self.pages.count()) if not self.tab_buttons.button(i).isHidden()]
        if len(tabs) > 1:
            self._show_tab(tabs[(tabs.index(self.pages.currentIndex()) + step) % len(tabs)])

    def getName(self):
        return self.title

    def disable_widgets(self):
        for _, widget in self.widgets_and_settings_by_name.values():
            for control in widget if isinstance(widget, list) else [widget]:
                control.setDisabled(True)

    def update_widget(self, name: str):
        (setting, widget) = self.widgets_and_settings_by_name[name]

        if isinstance(setting, Toggle):
            widget.setCheckState(Qt.Checked if self.settings.get(name) else Qt.Unchecked)
        elif isinstance(setting, IntSpinner):
            widget.setValue(self.settings.get(name))
        elif isinstance(setting, FloatSpinner):
            widget.setValue(self.settings.get(name))
        elif isinstance(setting, SingleSelect):
            index = setting.choice_keys.index(self.settings.get(name))
            widget.setCurrentIndex(index)
        elif isinstance(setting, MultiSelect):
            selected_keys = self.settings.get(name)
            for key, check_box in zip(setting.choice_keys, widget):
                # Signals are for the user changing something. Here they'd write back a half-updated selection.
                check_box.blockSignals(True)
                check_box.setChecked(key in selected_keys)
                check_box.blockSignals(False)
        elif isinstance(setting, WorldRandomizationTristate):
            selected_keys = self.settings.get(name)
            if isinstance(selected_keys[0], list):
                enabled_locs, vanilla_locs = selected_keys
            else:
                enabled_locs, vanilla_locs = selected_keys, []
            for key in setting.choice_keys:
                selector = self.tristate_selectors[key]
                selector.blockSignals(True)
                selector.setCurrentIndex(0 if key in enabled_locs else 1 if key in vanilla_locs else 2)
                selector.blockSignals(False)
            if not isinstance(selected_keys[0], list):
                self._update_multi_tristate(setting)  # store settings from before vanilla was a choice in the new form
        elif isinstance(setting, ProgressionChainSelect):
            setting.progression.set_uncompressed(self.settings.get(name))
            widget._update_spinboxes()

    def update_widgets(self):
        for name in self.widgets_and_settings_by_name:
            self.update_widget(name)

    @staticmethod
    def make_styled_frame(
            layout: QLayout,
            hue: theme.Hue,
            title: str = "",
            header_widget: Optional[QWidget] = None,
    ) -> QFrame:
        group = QVBoxLayout()
        group.setContentsMargins(0, 0, 0, 0)
        group.setSpacing(6)

        if title != "" or header_widget is not None:
            header = QHBoxLayout()
            title_label = QLabel(title)
            title_label.setStyleSheet(f"color: {hue.text}; font-size: 19px;")
            title_label.setContentsMargins(4, 6, 0, 4)
            header.addWidget(title_label, stretch=1)
            if header_widget is not None:
                header.addWidget(header_widget)
            group.addLayout(header)

        group.addLayout(layout)

        frame = QFrame()
        frame.setLayout(group)
        return frame

    def make_combo_box(self, name: str):
        setting: SingleSelect = Class.seedSettings.settings_by_name[name]
        keys = setting.choice_keys
        combo_box = ComboBox()
        combo_box.addItems(setting.choice_values)
        combo_box.setCurrentIndex(keys.index(self.settings.get(name)))
        combo_box.currentIndexChanged.connect(lambda index: self.settings.set(name, keys[index]))
        return combo_box

    @staticmethod
    def make_check_box_for_settings(settings, name: str):
        check_box = QCheckBox()
        check_box.setCheckState(Qt.Checked if settings.get(name) else Qt.Unchecked)
        check_box.toggled.connect(lambda checked: settings.set(name, checked))
        return check_box

    def make_check_box(self, name: str):
        return self.make_check_box_for_settings(self.settings, name)

    def make_int_spin_box(self, name: str):
        setting: IntSpinner = Class.seedSettings.settings_by_name[name]
        spin_box = QSpinBox()
        spin_box.setRange(setting.min, setting.max)
        spin_box.setSingleStep(setting.step)
        spin_box.setValue(self.settings.get(name))
        spin_box.valueChanged.connect(lambda value: self.settings.set(name, value))
        KH2Submenu.set_up_spin_box(spin_box)
        return spin_box

    def make_double_spin_box(self, name: str):
        setting: FloatSpinner = Class.seedSettings.settings_by_name[name]
        spin_box = QDoubleSpinBox()
        spin_box.setDecimals(1)
        spin_box.setRange(setting.min, setting.max)
        spin_box.setSingleStep(setting.step)
        spin_box.setValue(self.settings.get(name))
        spin_box.valueChanged.connect(lambda value: self.settings.set(name, value))
        KH2Submenu.set_up_spin_box(spin_box)
        return spin_box

    @staticmethod
    def set_up_spin_box(spin_box: QAbstractSpinBox):
        spin_box.lineEdit().setReadOnly(True)
        spin_box.setAlignment(Qt.AlignCenter)
        spin_box.setFixedWidth(170)

    def _update_multi_select(self, setting: MultiSelect):
        (_, check_boxes) = self.widgets_and_settings_by_name[setting.name]
        selected_keys = [key for key, check_box in zip(setting.choice_keys, check_boxes) if check_box.isChecked()]
        self.settings.set(setting.name, selected_keys)

    def _update_multi_tristate(self, setting: WorldRandomizationTristate):
        states = {key: self.tristate_selectors[key].currentIndex() for key in setting.choice_keys}
        self.settings.set(setting.name, [
            [key for key, state in states.items() if state == 0],
            [key for key, state in states.items() if state == 1],
        ])

    @staticmethod
    def make_icon_label(icon_name: str, tooltip: str = "") -> QLabel:
        label = QLabel()
        with Image.open(resource_path(f"static/icons/misc/{icon_name}.png")) as image:
            label.setPixmap(image.resize((24, 24)).toqpixmap())
        label.setToolTip(tooltip)
        label.setFixedSize(QSize(24, 24))
        return label

    @staticmethod
    def make_error_label(tooltip: str = "") -> QLabel:
        return KH2Submenu.make_icon_label(icon_name="error", tooltip=tooltip)

    @staticmethod
    def make_icon_button(slot_function, icon_name: str, tooltip: str = "") -> QPushButton:
        icon_button = button("", slot_function)
        icon_button.setIcon(QIcon(resource_path(f"static/icons/misc/{icon_name}.png")))
        icon_button.setToolTip(tooltip)
        icon_button.setAccessibleName(tooltip)
        icon_button.setFixedWidth(56)
        return icon_button

    @staticmethod
    def make_settings_button(slot_function, tooltip: str = "") -> QPushButton:
        return KH2Submenu.make_icon_button(slot_function, icon_name="settings", tooltip=tooltip)

    @staticmethod
    def make_menu_button(title: str, actions: MenuActions) -> QPushButton:
        return menu_button(title, actions, icon=resource_path("static/icons/misc/menu.png"))
