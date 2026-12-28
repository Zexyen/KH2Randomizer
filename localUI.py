import datetime
import json
import os
import random
import re
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytz
from PySide6 import QtGui
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QImage
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QLabel, QLineEdit, QPushButton, QCheckBox, QScrollArea, QStackedWidget, QVBoxLayout,
    QHBoxLayout, QWidget, QProgressBar, QSpinBox
)

from Class import settingkey
from Class.exceptions import CantAssignItemException, RandomizerExceptions, SettingsException
from Class.randomUtils import unseeded_rng, random_seed_name
from Class.seedSettings import SeedSettings, ExtraConfigurationData, randomize_settings
from Module import appconfig, hashimage, platformutils, version, logger, seedHistory
from Module.RandomizerSettings import RandomizerSettings
from Module.cosmetics import CosmeticsMod, CustomCosmetics
from Module.dailySeed import allDailyModifiers, getDailyModifiers
from Module.generate import generateSeed
from Module.newRandomize import Randomizer
from Module.resources import resource_path
from Module.seedshare import SharedSeed, ShareStringException
from Module.tourneySpoiler import TourneySeedSaver
from Module.version import LOCAL_UI_VERSION, EXTRACTED_DATA_UPDATE_VERSION
from UI import theme, presets, configui
from UI.GithubInfo.releaseInfo import KH2RandomizerGithubReleases, cleanup_previous_install
from UI.Submenus.BossEnemyMenu import BossEnemyMenu
from UI.Submenus.CompanionMenu import CompanionMenu
from UI.Submenus.CosmeticsMenu import CosmeticsMenu
from UI.Submenus.DevCreateRecolorDialog import DevCreateRecolorDialog
from UI.Submenus.HintsMenu import HintsMenu
from UI.Submenus.ItemPlacementMenu import ItemPlacementMenu
from UI.Submenus.ItemPoolMenu import ItemPoolMenu
from UI.Submenus.KeybladeMenu import KeybladeMenu
from UI.Submenus.RewardLocationsMenu import RewardLocationsMenu
from UI.Submenus.SeedHistoryDialog import SeedHistoryDialog
from UI.Submenus.SeedModMenu import SeedModMenu
from UI.Submenus.SettingsDiffDialog import SettingsDiffDialog
from UI.Submenus.SoraMenu import SoraMenu
from UI.Submenus.StartingMenu import StartingMenu
from UI.Submenus.SubMenu import KH2Submenu
from UI.Submenus.about import AboutDialog
from UI.presets import SettingsPreset, RandomPresetDialog
from UI.panels import choose, choose_folder, confirm, show_alert, show_folder
from UI.qtlib import ComboBox, FlowGrid, OptionRow, button, button_text, set_css_class
from UI.shell import Panel, ProgressPanel, ShellWindow
from UI.worker import GenerateSeedWorker


class TourneySeedDialog(Panel):
    panel_width = 820

    def __init__(self):
        super().__init__("Tourney Mode")

        explanation = QLabel(
            "Use this screen to generate a set of seeds for a tournament.\n\n"
            "The tournament organizer receives a folder containing all of the seed strings, seed hashes, and spoiler"
            " logs. This can be shared with other tournament organizers to make sure everyone has access to all the"
            " seeds.\n\n"
            "When participants receive their seeds, they will NOT have access to spoiler logs. Participants will only be"
            " able to customize cosmetics."
        )
        explanation.setWordWrap(True)
        set_css_class(explanation, "body")

        self.name_field = QLineEdit()
        self.num_seeds = QSpinBox()
        self.num_seeds.setRange(1, 32)
        KH2Submenu.set_up_spin_box(self.num_seeds)
        self.platform = ComboBox()
        self.platform.addItems(["PC", "PCSX2"])
        self.output_path_field = QLineEdit()

        layout = QVBoxLayout()
        layout.addWidget(explanation)
        layout.addWidget(OptionRow(self.name_field, "Tournament Name", "The name of the tournament.", wide=True))
        layout.addWidget(OptionRow(self.num_seeds, "How many seeds?"))
        layout.addWidget(OptionRow(self.platform, "Make seeds for"))
        layout.addWidget(OptionRow(
            self.output_path_field, "Output location", "The location to which to save the generated seeds.",
            auxiliary_widget=button("Browse", self._choose_output_path), wide=True
        ))
        layout.addStretch()
        self.setLayout(layout)

        self.footer = [button("Generate Seeds", self._validate_and_accept)]

    def save(self):
        return self.name_field.text(), self.num_seeds.value(), self.platform.currentText(), self.output_path_field.text()

    def _choose_output_path(self):
        output = choose_folder("Output Location")
        if output is not None:
            self.output_path_field.setText(str(output))

    def _validate_and_accept(self):
        if not self.name_field.text().strip() or not self.output_path_field.text().strip():
            show_alert("Enter a tournament name and an output location first.", title="Tourney Mode")
            return
        self.accept()


class RandomSettingsDialog(Panel):
    panel_width = 1000

    def __init__(self,settings: SeedSettings):
        super().__init__("Randomized Settings")
        self.passed_settings = settings
        self.random_choices = self.passed_settings._randomizable
        stored_random_settings = self.passed_settings.get(settingkey.RANDOMIZED_SETTINGS)

        self.enable_checkbox = QCheckBox("Randomize Settings Enabled")
        self.enable_checkbox.setChecked(self.passed_settings.get(settingkey.RANDOMIZED_SETTINGS_ENABLED))
        enable_row = OptionRow(self.enable_checkbox, hue=theme.PURPLE, wide=True)

        layout = FlowGrid(column_width=400)
        layout.addWidget(enable_row)
        self.check_boxes = []
        for choice in self.random_choices:
            check_box = QCheckBox(button_text(choice.standalone_label))
            check_box.setChecked(choice.name in stored_random_settings)
            self.check_boxes.append(check_box)
            layout.addWidget(OptionRow(check_box, tooltip=choice.tooltip))
        self.setLayout(layout)

        self.footer = [
            button("Save", self.accept),
            button("Select All", lambda: self._select_all(True)),
            button("Select None", lambda: self._select_all(False)),
        ]

    def _select_all(self, selected: bool):
        for check_box in self.check_boxes:
            check_box.setChecked(selected)

    def save(self):
        randomized_settings_selected = [
            choice.name for choice, check_box in zip(self.random_choices, self.check_boxes) if check_box.isChecked()
        ]
        self.passed_settings.set(settingkey.RANDOMIZED_SETTINGS,randomized_settings_selected)
        self.passed_settings.set(settingkey.RANDOMIZED_SETTINGS_ENABLED,self.enable_checkbox.isChecked())


class SectionBackground(QWidget):
    """Tints everything around a section with that section's color."""

    def __init__(self):
        super().__init__()
        self.hue = theme.NEUTRAL

    def set_hue(self, hue: theme.Hue):
        self.hue = hue
        self.update()

    def paintEvent(self, event):
        QPainter(self).fillRect(self.rect(), QColor(self.hue.background))


class KH2RandomizerApp(ShellWindow):
    update_available = Signal()

    def __init__(self):
        super().__init__()
        self.UTC = pytz.utc
        self.startTime = datetime.datetime.now(self.UTC)
        self.dailySeedName = self.startTime.strftime('%d-%m-%Y')
        self.mods = getDailyModifiers(self.startTime,hard_mode=False,boss_enemy=False)
        self.mods_hard = getDailyModifiers(self.startTime,hard_mode=True,boss_enemy=False)
        self.mods_be = getDailyModifiers(self.startTime,hard_mode=False,boss_enemy=True)
        self.mods_hard_be = getDailyModifiers(self.startTime,hard_mode=True,boss_enemy=True)
        self.progress = None
        self.spoiler_log_output = "<html>No spoiler log generated</html>"
        self.num_tourney_seeds = 0
        self.num_items_to_place = None
        self.num_locations_to_fill = None
        
        app_config = appconfig.read_app_config()
        self.disable_emu_warnings = "disable_emu_warnings" in app_config
        self.markdown_seed_string = "markdown_seed_string" in app_config

        self.settings = SeedSettings()
        self.custom_cosmetics = CustomCosmetics()

        if not os.path.exists(appconfig.AUTOSAVE_FOLDER):
            os.makedirs(appconfig.AUTOSAVE_FOLDER)
        auto_settings_save_path = os.path.join(appconfig.AUTOSAVE_FOLDER, 'auto-save.json')
        if os.path.exists(auto_settings_save_path):
            with open(auto_settings_save_path, 'r') as source:
                try:
                    auto_settings_json = json.load(source)
                    self.settings.apply_settings_json(auto_settings_json, include_private=True)
                except Exception:
                    print('Unable to apply last settings - will use defaults')

        presets.bootstrap_presets()
        CosmeticsMod.bootstrap_cosmetics_files()

        # using this to change settings when these files are provided
        self.boss_enemy_overrides = appconfig.read_boss_enemy_override_files()

        random.seed(str(datetime.datetime.now()))

        debug_string = ""
        if version.debug_mode():
            debug_string = "DEBUG "
        self.setWindowTitle(f"KH2 Randomizer Seed Generator ({debug_string}{LOCAL_UI_VERSION})")
        self.setWindowIcon(QIcon(resource_path("Module/icon.png")))
        self.setup = None

        self.updateAction = None
        self.update_available.connect(self._add_update_action)
        # A daemon thread, so that a slow connection doesn't hold up opening or closing the window
        threading.Thread(target=self._check_for_update, daemon=True).start()

        self._reload_presets()

        self.cosmetics_menu = CosmeticsMenu(self.settings, self.custom_cosmetics)

        self.widgets = [
            RewardLocationsMenu(self.settings),
            ItemPlacementMenu(self.settings),
            HintsMenu(self.settings),
            ItemPoolMenu(self.settings),
            StartingMenu(self.settings),
            SeedModMenu(self.settings),
            SoraMenu(self.settings),
            KeybladeMenu(self.settings),
            CompanionMenu(self.settings),
            BossEnemyMenu(self.settings, seed_name_getter=lambda: self.seedName.text()),
            self.cosmetics_menu,
        ]

        self.system_menu = self._build_system_menu()

        self.pages = QStackedWidget()
        self.main_area = SectionBackground()
        main_layout = QVBoxLayout(self.main_area)
        main_layout.setContentsMargins(20, 12, 14, 10)
        main_layout.setSpacing(8)
        main_layout.addLayout(self._build_top_bar())
        main_layout.addWidget(self.pages, stretch=1)
        main_layout.addLayout(self._build_progress_bar())

        content = QWidget()
        content_layout = QHBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        content_layout.addWidget(self._build_rail())
        content_layout.addWidget(self.main_area, stretch=1)
        self.set_content(content)
        self.show_section(0)
        self.rail_buttons.button(0).setFocus()

        self.recalculate = False
        settings_keys = SeedSettings.filtered_settings(include_private=True).keys()
        for key in settings_keys:
            self.settings.observe(key,self.get_num_enabled_locations)

        self.seedName.editingFinished.connect(self._seed_name_changed)

        # do a sanity update for anything that didn't update
        for widget in self.widgets:
            widget.update_widgets()

    def _build_rail(self) -> QWidget:
        """The list of sections, like the command list on the left of the pause menu."""
        rail = QWidget()
        rail.setObjectName("scrollContent")
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(0, 6, 0, 6)
        layout.setSpacing(0)
        title = QLabel("Seed Generator")
        title.setObjectName("railTitle")
        layout.addWidget(title)

        self.rail_layout = layout
        self.rail_buttons = QButtonGroup(self)
        for index, menu in enumerate([*self.widgets, self.system_menu]):
            section_button = QPushButton(button_text(menu.getName()))
            section_button.setCheckable(True)
            section_button.setStyleSheet(f"QPushButton:checked {{ background-color: {menu.hue.selected}; color: white; }}")
            self.rail_buttons.addButton(section_button, index)
            layout.addWidget(section_button)
            self.pages.addWidget(menu)
        self.rail_buttons.idClicked.connect(self.show_section)
        layout.addStretch()

        scroll_area = QScrollArea()
        scroll_area.setObjectName("rail")
        scroll_area.setWidget(rail)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setFixedWidth(250)
        self.rail_area = scroll_area
        return scroll_area

    def show_section(self, index: int):
        menu = self.pages.widget(index)
        self.rail_buttons.button(index).setChecked(True)
        self.rail_area.ensureWidgetVisible(self.rail_buttons.button(index), 0, 70)
        self.pages.setCurrentIndex(index)
        self.main_area.set_hue(menu.hue)

    def controller_action(self, action: str):
        if action == "b":
            self.rail_buttons.checkedButton().setFocus(Qt.TabFocusReason)
        elif action in ("l1", "r1"):
            count = self.pages.count()
            self.show_section((self.pages.currentIndex() + (1 if action == "r1" else -1)) % count)
            self.rail_buttons.checkedButton().setFocus(Qt.TabFocusReason)
        elif action in ("l2", "r2"):
            self.pages.currentWidget().next_tab(1 if action == "r2" else -1)
            self.navigator.focus_first(self.pages.currentWidget().pages.currentWidget())
        elif action == "x":
            generate_button = self.pc_button if self.both_button.isHidden() else self.both_button
            generate_button.click()

    def _build_system_menu(self) -> KH2Submenu:
        """Everything that isn't a setting of the seed itself."""
        menu = KH2Submenu("Presets & System", self.settings)

        def add_group(title: str, actions, group_id: str = ""):
            menu.start_group()
            for name, action in actions:
                menu.pending_group.addWidget(button(name, action))
            menu.end_group(title, group_id=group_id)

        def add_toggle(text: str, checked: bool, tooltip: str) -> QCheckBox:
            check_box = QCheckBox(text)
            check_box.setChecked(checked)
            menu.add_labeled_widget(check_box, "", tooltip)
            return check_box

        menu.start_column("Presets")
        add_group("Presets", [
            ("Load a Preset", self._load_preset),
            ("Save Settings as New Preset", self._save_preset),
            ("Import Preset", self._import_preset),
            ("Pick a Random Preset", self.randomPreset),
            ("Compare Settings to Preset", self._show_settings_diff),
            ("Open Preset Folder", self.openPresetFolder),
        ], group_id="presets")
        menu.end_column()

        menu.start_column("Share Seed")
        add_group("Share Seed", [
            ("Save Seed to Clipboard", self.shareSeed),
            ("Load Seed from Clipboard", self.receiveSeed),
            ("Copy Seed Hash Image", self._copy_hash_to_clipboard),
            ("Seed History", self._show_seed_history),
        ], group_id="share")
        menu.start_group()
        self.markdown_seed_string_toggle = add_toggle(
            "Format Seed String for Discord", self.markdown_seed_string,
            "Wraps the seed in a code block when saving it to the clipboard, so that Discord leaves it as it is."
        )
        self.markdown_seed_string_toggle.toggled.connect(lambda _: self.update_markdown_seed_string())
        menu.end_group(group_id="share_options")
        menu.end_column()

        menu.start_column("Special Seeds")
        add_group("Daily Seeds", [
            ("Daily Seed", self.loadDailySeed),
            ("Hard Daily Seed", self.loadHardDailySeed),
            ("Boss/Enemy Daily Seed", self.loadDailySeedBE),
            ("Hard Boss/Enemy Daily Seed", self.loadHardDailySeedBE),
        ], group_id="daily")
        add_group("Other", [
            ("Randomize Settings", self.randoRando),
            ("Tourney Seeds", self.makeTourneySeeds),
        ], group_id="other_seeds")
        menu.end_column()

        menu.start_column("Setup")
        add_group("Folders", [
            ("Find Game Folder", self.game_folder_getter),
            ("Find OpenKH Folder", self.openkh_folder_getter),
            ("Choose Custom Music Folder", self.custom_music_folder_getter),
            ("Choose Custom Visuals Folder", self.custom_visuals_folder_getter),
        ])
        menu.start_group()
        self.remember_window_position_action = add_toggle(
            "Remember Window Size/Position", False, "Opens the window where it was when it was last closed."
        )
        self.emu_warning_toggle = add_toggle(
            "Disable Emulator Warnings", self.disable_emu_warnings,
            "Skips the reminder about extra setup steps when generating certain seeds for PCSX2."
        )
        menu.end_group("Options")
        system_actions = [("About", self.show_about), ("Quit", self.close)]
        if version.debug_mode():
            system_actions.insert(0, ("Create Texture Recolor (Dev Only)", self._dev_create_recolor))
        add_group("System", system_actions)
        menu.end_column()

        menu.finalizeMenu()
        return menu

    def _check_for_update(self):
        if len(KH2RandomizerGithubReleases().get_update_infos()) > 0:
            try:
                self.update_available.emit()
            except RuntimeError:
                pass  # the window was closed in the meantime

    def _add_update_action(self):
        self.updateAction = button("Update Available", self._update_generator)
        self.updateAction.setStyleSheet(f"QPushButton {{ color: {theme.KhLightGreen}; }}")
        self.rail_layout.insertWidget(1, self.updateAction)

    def _update_generator(self):
        #invoke the updater and exit so the main executable can be replaced
        if platformutils.is_windows() and getattr(sys, "frozen", False):
            process = subprocess.Popen([sys.executable, "--updater"], env=platformutils.new_instance_environment())
        elif platformutils.appimage_path() is not None:
            process = subprocess.Popen([str(platformutils.appimage_path()), "--updater"])
        else:
            # running from source
            process = subprocess.Popen([sys.executable, resource_path("updater.py")])
        sys.exit()

    def _build_top_bar(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setSpacing(10)

        self.seedName = QLineEdit()
        self.seedName.setPlaceholderText("Leave blank for a random seed")
        self.seedName.setProperty("helpTitle", "Seed Name")
        self.seedName.setToolTip(
            "Everyone who uses the same name and the same settings gets the same seed. You can also paste a shared seed here."
        )
        layout.addWidget(self.seedName, stretch=1)
        self.new_seed_button = KH2Submenu.make_icon_button(self._randomize_seed_name, "new-seed", "Random Seed Name")
        layout.addWidget(self.new_seed_button)

        # Comparing these pictures is how players make sure they all have the same seed
        hash_button = button("", self._copy_hash_to_clipboard)
        hash_button.setAccessibleName("Copy Seed Hash")
        hash_button.setProperty("helpTitle", "Seed Hash")
        hash_button.setToolTip("Matches for everyone who has the same seed. Choose it to copy it as an image.")
        hash_button.setFixedSize(7 * 36 + 24, 44)
        hash_layout = QHBoxLayout(hash_button)
        hash_layout.setContentsMargins(12, 0, 12, 0)
        hash_layout.setSpacing(4)
        self.hash_icon_names = []
        self.hash_icon_labels = []
        for i in range(7):
            hash_icon_label = QLabel()
            hash_icon_label.setFixedSize(32, 32)
            hash_icon_label.setScaledContents(True)
            hash_icon_label.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.hash_icon_labels.append(hash_icon_label)
            hash_layout.addWidget(hash_icon_label)
        self.clear_hash_icons()
        layout.addWidget(hash_button)

        self.emu_button = button("PCSX2", lambda: self.makeSeed("PCSX2"))
        self.emu_button.setToolTip("Generates a seed for PCSX2. These settings need a separate seed for each platform.")
        self.pc_button = button("Generate PC", lambda: self.makeSeed("PC"))
        self.pc_button.setToolTip("Generates a seed for PC. These settings need a separate seed for each platform.")
        self.both_button = button("Generate", lambda: self.makeSeed("Both"))
        self.both_button.setToolTip("Generates a seed that works on both PC and PCSX2.")
        for generate_button in (self.emu_button, self.pc_button, self.both_button):
            set_css_class(generate_button, "primary")
            generate_button.setProperty("helpTitle", "Generate Seed")
            layout.addWidget(generate_button)
        self.emu_button.setVisible(False)
        self.pc_button.setVisible(False)
        return layout

    def _build_progress_bar(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setSpacing(16)
        self.progress_label = QLabel()
        self.progress_label.setStyleSheet("color: #d9c3ec;")
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.spoiler_log = QCheckBox("Make Spoiler Log")
        self.spoiler_log.setCheckState(Qt.Checked)
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress_bar, stretch=1)
        layout.addWidget(self.spoiler_log)
        return layout

    def closeEvent(self, e):
        super().closeEvent(e)
        if not e.isAccepted():
            return

        settings_json = self.settings.settings_json(include_private=True)
        with open(os.path.join(appconfig.AUTOSAVE_FOLDER, 'auto-save.json'), 'w') as presetData:
            presetData.write(json.dumps(settings_json, indent=4, sort_keys=True))

        self.custom_cosmetics.write_file()

        if self.remember_window_position_action.isChecked():
            obj = {
                'width': self.width(),
                'height': self.height(),
                'x': self.x(),
                'y': self.y()
            }
            appconfig.update_app_config('window_position', obj)
        else:
            appconfig.remove_app_config('window_position')
        if self.emu_warning_toggle.isChecked():
            appconfig.update_app_config('disable_emu_warnings', True)
        else:
            appconfig.remove_app_config('disable_emu_warnings')
        if self.markdown_seed_string_toggle.isChecked():
            appconfig.update_app_config('markdown_seed_string', True)
        else:
            appconfig.remove_app_config('markdown_seed_string')

    def resetSettings(self):
        try:
            # Attempt to use the bundled starter preset
            starter_settings_preset = presets.bundled_starter_preset()
            settings_json = starter_settings_preset.settings_json()
        except Exception:
            # Hopefully impossible, but if it fails, just use empty settings (applying them should set the defaults)
            settings_json = {}

        self.recalculate = False
        self.settings.apply_settings_json(settings_json)
        for widget in self.widgets:
            widget.update_widgets()
        self.recalculate = True
        self.get_num_enabled_locations()

    def dailySeedHandler(self,difficulty,boss_enemy=False):
        try:
            starter_settings_preset = presets.bundled_starter_preset()
            starter_settings_json = starter_settings_preset.settings_json()
        except SettingsException:
            show_alert("Unable to load base settings for daily seeds.", title="Daily Seed")
            return

        self.seedName.setText(self.dailySeedName)
        self.recalculate = False

        #test all daily settings for sanity
        try:
            all_mods = allDailyModifiers()
            for m in all_mods:
                self.settings.apply_settings_json(starter_settings_json)
                m.local_modifier(self.settings)
                for widget in self.widgets:
                    widget.update_widgets()
        except Exception as e:
            print(f"Error found with one of the options {e}")

        self.settings.apply_settings_json(starter_settings_json)

        # use the modifications to change the preset
        mod_string = f'Updated settings for Daily Seed {self.startTime.strftime("%a %b %d %Y")}\n\n'
        which_mods = None
        if difficulty=="easy" and not boss_enemy:
            which_mods = self.mods
        elif difficulty=="easy" and boss_enemy:
            which_mods = self.mods_be
        elif difficulty=="hard" and not boss_enemy:
            which_mods = self.mods_hard
        elif difficulty=="hard" and boss_enemy:
            which_mods = self.mods_hard_be
        else:
            raise RandomizerExceptions("Improper Daily Seed Setting")

        for m in which_mods:
            m.local_modifier(self.settings)
            mod_string += m.name + ' - ' + m.description + '\n\n'

        for widget in self.widgets:
            widget.update_widgets()
        self.recalculate = True
        self.get_num_enabled_locations()

        self.fixSeedName()

        show_alert(mod_string, title="Daily Seed")

    def loadDailySeed(self):
        self.dailySeedHandler(difficulty="easy")

    def loadHardDailySeed(self):
        self.dailySeedHandler(difficulty="hard")

    def loadDailySeedBE(self):
        self.dailySeedHandler(difficulty="easy", boss_enemy=True)

    def loadHardDailySeedBE(self):
        self.dailySeedHandler(difficulty="hard", boss_enemy=True)

    def makeTourneySeeds(self):
        tourney_dialog = TourneySeedDialog()
        if tourney_dialog.exec():
            tourney_name, num_tourney_seeds, seed_platform, output_path = tourney_dialog.save()
            self.num_tourney_seeds = num_tourney_seeds

            self.tourney_seed_path = Path(output_path) / tourney_name
            self.tourney_name = tourney_name

            self.makeSeed(seed_platform)
            self.num_tourney_seeds = 0

            show_alert("Done making seeds")

    def fixSeedName(self):
        new_string = re.sub(r'[^a-zA-Z0-9]', '', self.seedName.text())
        self.seedName.setText(new_string)
        if self.num_tourney_seeds>0:
            self.spoiler_log.setChecked(False)

    def _seed_name_changed(self):
        seed_name_text = self.seedName.text().strip()
        # If what appears to be a full seed string gets pasted in, go ahead and try to apply it
        if seed_name_text.startswith(LOCAL_UI_VERSION):
            try:
                shared_seed = SharedSeed.from_share_string(
                    local_generator_version=LOCAL_UI_VERSION,
                    share_string=seed_name_text
                )
                self.apply_shared_seed(shared_seed)
            except ShareStringException as exception:
                show_alert(exception.message)
        else:
            self.make_rando_settings()

    def make_rando_settings(self, catch_exception=True):
        if self.num_tourney_seeds>0:
            makeSpoilerLog = False
        else:
            makeSpoilerLog = self.spoiler_log.isChecked()

        # seed
        self.validate_seed_name()
        random.seed(self.seedName.text())

        rando_rando_counter = 0
        last_exception = None
        while rando_rando_counter < 10:
            rando_rando_counter+=1
            backup_settings, shared_string = self.randomize_the_settings()
            try:
                if shared_string is None:
                    shared_string = self.createSharedString()
                rando_settings = RandomizerSettings(self.seedName.text(),makeSpoilerLog,LOCAL_UI_VERSION,self.settings,shared_string,self.boss_enemy_overrides)
                if backup_settings:
                    self.settings.apply_settings_string(backup_settings)
                self.recalculate = True
                # update the seed hash display
                self.update_ui_hash_icons(rando_settings)

                return rando_settings
            except RandomizerExceptions as e:
                if backup_settings:
                    self.settings.apply_settings_string(backup_settings)
                last_exception = e
        if catch_exception and last_exception is not None:
            self.handleFailure(last_exception)
            return None
        else:
            raise last_exception

    def update_ui_hash_icons(self, rando_settings):
        self.hash_icon_names.clear()
        for index, icon in enumerate(rando_settings.seedHashIcons):
            self.hash_icon_names.append(icon)
            self.hash_icon_labels[index].setPixmap(QPixmap(str(hashimage.seed_hash_icon_path(icon))))

    def clear_hash_icons(self):
        self.hash_icon_names.clear()
        for i in range(7):
            self.hash_icon_labels[i].setPixmap(QPixmap(str(hashimage.seed_hash_icon_path("question-mark"))))

    def _copy_hash_to_clipboard(self):
        image_data = hashimage.generate_seed_hash_image(self.hash_icon_names, use_bitmap=True)
        QApplication.clipboard().setImage(QImage.fromData(image_data))

    def get_num_enabled_locations(self):
        if self.recalculate:
            try:
                rando_settings = self.make_rando_settings()
                dummy_rando = Randomizer(rando_settings, progress_bar_vis=True)
                split_pc_emu = False
                split_pc_emu = split_pc_emu or self.settings.get(settingkey.CUPS_GIVE_XP)
                split_pc_emu = split_pc_emu or self.settings.get(settingkey.REMOVE_DAMAGE_CAP)
                split_pc_emu = split_pc_emu or self.settings.get(settingkey.RETRY_DARK_THORN)
                split_pc_emu = split_pc_emu or self.settings.get(settingkey.RETRY_DFX)
                split_pc_emu = split_pc_emu or self.settings.get(settingkey.PUZZLE_PIECE_RANDO)
                # split_pc_emu = split_pc_emu or self.settings.get(settingkey.REMOVE_CUTSCENES)
                split_pc_emu = split_pc_emu or self.settings.get(settingkey.KEYBLADES_LOCK_CHESTS)
                # split_pc_emu = split_pc_emu or self.settings.get(settingkey.BLOCK_COR_SKIP)
                # split_pc_emu = split_pc_emu or self.settings.get(settingkey.BLOCK_SHAN_YU_SKIP)
                split_pc_emu = split_pc_emu or rando_settings.enemy_options["boss"] != "Disabled"
                split_pc_emu = split_pc_emu or rando_settings.enemy_options["enemy"] != "Disabled"
                # split_pc_emu = split_pc_emu or self.settings.get(settingkey.TT1_JAILBREAK)

                
                disable_emu = False
                disable_emu = disable_emu or rando_settings.enemy_options["enemy"] == "Wild"
                disable_emu = disable_emu or rando_settings.enemy_options["bosses_replace_enemies"]
                disable_emu = disable_emu or rando_settings.enemy_options["combine_enemy_sizes"]
                disable_emu = disable_emu or rando_settings.enemy_options["combine_melee_ranged"]
                disable_emu = disable_emu or rando_settings.enemy_options["gimmick_bosses"]
                disable_emu = disable_emu or self.settings.get(settingkey.PUZZLE_PIECE_RANDO)

                # disable_emu = disable_emu or self.settings.get(settingkey.TT1_JAILBREAK)


                self.emu_button.setVisible(split_pc_emu)
                self.pc_button.setVisible(split_pc_emu)
                self.both_button.setVisible(not split_pc_emu)
                self.emu_button.setEnabled(not disable_emu)

            except CantAssignItemException as e:
                pass
            
            self.num_items_to_place = dummy_rando.num_available_items
            self.num_locations_to_fill = dummy_rando.num_valid_locations
            text = f"Items: {dummy_rando.num_available_items} / Locations: {dummy_rando.num_valid_locations}"
            self.progress_bar.setRange(0, dummy_rando.num_valid_locations)
            if dummy_rando.num_valid_locations < dummy_rando.num_available_items:
                self.progress_bar.setValue(dummy_rando.num_valid_locations)
                text = "Too many "+text
            else:
                self.progress_bar.setValue(dummy_rando.num_available_items)
            self.progress_label.setText(text)

    def makeSeed(self,platform):
        self.fixSeedName()
        if self.num_tourney_seeds>0:
            show_alert("Tourney Mode in Use. Spoiler will be generated outside the zip, and cosmetics disabled.")
            # disable all cosmetics, generate a spoiler log, but don't put it in the zip
            extra_data = ExtraConfigurationData(platform=platform, tourney=True, custom_cosmetics_executables=[],disable_emu_warning=self.disable_emu_warnings)
            self.genTourneySeeds(extra_data)
        else:
            extra_data = ExtraConfigurationData(
                platform=platform,
                tourney=False,
                custom_cosmetics_executables=self.custom_cosmetics.collect_custom_executable_files(),
                disable_emu_warning=self.disable_emu_warnings,
            )

            rando_settings = self.make_rando_settings()
            if rando_settings is not None:
                _seed_name = rando_settings.random_seed
                _settings_snapshot = self.settings.settings_json(include_private=True)
                worker = GenerateSeedWorker(rando_settings, extra_data)
                worker.finished.connect(
                    lambda _, sn=_seed_name, ss=_settings_snapshot:
                        seedHistory.save_seed_to_history(sn, ss)
                )
                worker.start()

        # rando_settings = self.make_rando_settings()
        # self.seedName.setText("")
        # rando_settings2 = self.make_rando_settings()
        # if rando_settings is not None:
        #     worker = GenerateMultiWorldSeedWorker(self, rando_settings2, extra_data)
        #     worker.generate_seed()

    def handleFailure(self, failure: Exception):
        if self.progress is not None:
            self.progress.close()
        self.progress = None
        show_alert(repr(failure), title="Seed Generation Error")
        if not isinstance(failure,RandomizerExceptions):
            raise failure

    def genTourneySeeds(self, extra_data: ExtraConfigurationData):
        self.tourney_seed_path.mkdir(parents=True, exist_ok=True)

        self.tourney_spoilers = TourneySeedSaver(self.tourney_seed_path,self.tourney_name)
        self.progress = ProgressPanel(
            "Creating seeds...", "Making your seeds, please wait...", maximum=self.num_tourney_seeds
        )
        self.progress.start()
        for seed_number in range(0,self.num_tourney_seeds):
            self.progress.set_progress(seed_number, f"Seed {seed_number + 1} of {self.num_tourney_seeds}")
            seed_name = random_seed_name(unseeded_rng)
            self.seedName.setText(seed_name)
            tourney_rando_settings = self.make_rando_settings()
            if tourney_rando_settings is not None:
                zip_file, spoiler_log, enemy_log = generateSeed(tourney_rando_settings, extra_data)
                self.tourney_spoilers.add_seed(self.createSharedString(),tourney_rando_settings,spoiler_log)
        if self.progress:
            self.progress.close()
        self.progress = None
        self.tourney_spoilers.save()

    def _reload_presets(self):
        self.all_presets: list[SettingsPreset] = []
        user_presets = presets.list_user_presets()
        bundled_presets = presets.list_bundled_presets()
        self.all_presets.extend(user_presets)
        self.all_presets.extend(bundled_presets)

    def _load_preset(self):
        index = choose("Load a Preset", [preset.display_name for preset in self.all_presets])
        if index is not None:
            self._use_preset(self.all_presets[index])

    def _save_preset(self):
        if presets.prompt_save_preset(self.settings):
            self._reload_presets()

    def _import_preset(self):
        preset_name = presets.prompt_import_preset()
        if preset_name is not None:
            self._reload_presets()

            if confirm(f"Preset [{preset_name}] imported.\n\nUse it now?", title="Presets"):
                preset = next((p for p in self.all_presets if p.display_name == preset_name), None)
                if preset is None:
                    raise SettingsException(f"Preset {preset_name} not found")
                else:
                    self._use_preset(preset)

    def randomPreset(self):
        preset_select_dialog = RandomPresetDialog(self.all_presets)
        if preset_select_dialog.exec():
            random_preset_list = preset_select_dialog.save()
            if len(random_preset_list) == 0:
                show_alert("Need at least 1 preset selected")
            else:
                selected_preset: SettingsPreset = unseeded_rng.choice(random_preset_list)
                self._use_preset(selected_preset)
                show_alert(f"Picked {selected_preset.display_name}")

    def validate_seed_name(self):
        seed_name = self.seedName.text()
        if seed_name == "":
            # Use the unseeded RNG to make sure the next seed name isn't tied to the previous one
            seed_name = random_seed_name(unseeded_rng)
            self.seedName.setText(seed_name)

    def _randomize_seed_name(self):
        self.seedName.setText(random_seed_name(unseeded_rng))
        self._seed_name_changed()

    def randoRando(self):
        rando_rando_dialog = RandomSettingsDialog(self.settings)
        if rando_rando_dialog.exec():
            rando_rando_dialog.save()

    def randomize_the_settings(self):
        if self.settings.get(settingkey.RANDOMIZED_SETTINGS_ENABLED):
            print("randomizing settings")
            self.recalculate = False
            selected_random_settings = self.settings.get(settingkey.RANDOMIZED_SETTINGS)
            backup_shared_string = self.createSharedString()
            backup_settings = self.settings.settings_string()
            randomize_settings(self.settings,selected_random_settings)
            return backup_settings, backup_shared_string
        return None,None

    def openPresetFolder(self):
        show_folder(appconfig.settings_presets_folder())

    def _use_preset(self, preset: SettingsPreset):
        self.recalculate = False
        self.settings.apply_settings_json(preset.settings_json())
        for widget in self.widgets:
            widget.update_widgets()
        self.recalculate = True
        self.get_num_enabled_locations()

    def shareSeed(self):
        output_text = self.createSharedString()
        if self.markdown_seed_string:
            output_text = f"```\n{output_text}\n```"

        QApplication.clipboard().setText(output_text)
        show_alert("Copied seed to clipboard")

    def createSharedString(self):
        self.fixSeedName()

        # if seed hasn't been set yet, make one
        self.validate_seed_name()
        current_seed = self.seedName.text()

        shared_seed = SharedSeed(
            generator_version=LOCAL_UI_VERSION,
            seed_name=current_seed,
            spoiler_log=self.spoiler_log.isChecked(),
            settings_string=self.settings.settings_string(),
            tourney_gen=self.num_tourney_seeds>0
        )
        output_text = shared_seed.to_share_string()
        return output_text

    def receiveSeed(self):
        try:
            share_string = "".join(str(QApplication.clipboard().text()).strip().strip('`').splitlines())
            shared_seed = SharedSeed.from_share_string(
                local_generator_version=LOCAL_UI_VERSION,
                share_string=share_string
            )
            self.apply_shared_seed(shared_seed)
        except ShareStringException as exception:
            show_alert(exception.message)

    def apply_shared_seed(self, shared_seed: SharedSeed):
        # clear hash icons when loading a seed from clipboard
        self.clear_hash_icons()

        receipt_msg = "Received seed."
        if shared_seed.tourney_gen:
            receipt_msg = "Received tournament seed. Settings other than Cosmetics are now disabled."

            self.seedName.setDisabled(True)
            self.seedName.setHidden(True)
            self.new_seed_button.setHidden(True)
            self.spoiler_log.setDisabled(True)

            for group_id in ("presets", "share", "share_options", "daily", "other_seeds"):
                self.system_menu.set_group_visibility(group_id, False)

            for w in self.widgets:
                if not isinstance(w, CosmeticsMenu):
                    w.disable_widgets()
        self.seedName.setText(shared_seed.seed_name)
        self.spoiler_log.setCheckState(Qt.Checked if shared_seed.spoiler_log else Qt.Unchecked)
        self.recalculate = False
        self.settings.apply_settings_string(shared_seed.settings_string)
        for widget in self.widgets:
            widget.update_widgets()
        self.recalculate = True
        self.get_num_enabled_locations()

        post_shared_seed = SharedSeed.from_share_string(local_generator_version=LOCAL_UI_VERSION,share_string = self.createSharedString())

        if post_shared_seed.seed_name != shared_seed.seed_name or post_shared_seed.spoiler_log != shared_seed.spoiler_log or post_shared_seed.settings_string != shared_seed.settings_string:
            print(post_shared_seed.seed_name)
            print(shared_seed.seed_name)
            print(post_shared_seed.seed_name != shared_seed.seed_name)
            print(post_shared_seed.spoiler_log)
            print(shared_seed.spoiler_log)
            print(post_shared_seed.spoiler_log != shared_seed.spoiler_log)
            print(post_shared_seed.settings_string)
            print(shared_seed.settings_string)
            print(post_shared_seed.settings_string != shared_seed.settings_string)
            show_alert("There was an error getting the correct settings, try restarting the generator and trying again. If that fails, ask for the zip from the sharer.")
        else:
            show_alert(receipt_msg)

    def game_folder_getter(self):
        if configui.game_folder_getter():
            self.cosmetics_menu.reload_cosmetic_widgets()

    def openkh_folder_getter(self):
        if configui.openkh_folder_getter():
            self.cosmetics_menu.reload_cosmetic_widgets()

    def custom_music_folder_getter(self):
        if configui.custom_music_folder_getter():
            self.cosmetics_menu.reload_cosmetic_widgets()

    def custom_visuals_folder_getter(self):
        if configui.custom_visuals_folder_getter():
            self.cosmetics_menu.reload_cosmetic_widgets()

    def update_markdown_seed_string(self):
        self.markdown_seed_string = self.markdown_seed_string_toggle.isChecked()

    def show_about(self):
        AboutDialog().exec()

    def _show_seed_history(self):
        def load_settings(seed_name: str, settings_json: dict):
            self.seedName.setText(seed_name)
            self.recalculate = False
            self.settings.apply_settings_json(settings_json,include_private=True)
            for widget in self.widgets:
                widget.update_widgets()
            self.recalculate = True
            self.get_num_enabled_locations()

        SeedHistoryDialog(on_load_settings=load_settings).exec()

    def _show_settings_diff(self):
        SettingsDiffDialog(self.settings).exec()

    @staticmethod
    def _dev_create_recolor():
        DevCreateRecolorDialog().exec()


def main():
    cleanup_previous_install()
    platformutils.initialize_application_data_directory()
    app = QApplication([])

    QtGui.QFontDatabase.addApplicationFont(resource_path('static/KHMenu.otf'))
    app.setStyleSheet(theme.stylesheet())

    logger.initialize_logging()

    window = KH2RandomizerApp()

    window_position = appconfig.read_app_config().get('window_position')
    window.remember_window_position_action.setChecked(window_position is not None)
    if window_position is not None and not platformutils.in_gamescope():
        window.resize(window_position['width'], window_position['height'])
        window.move(window_position['x'], window_position['y'])
        window.show()
    else:
        window.show_for_screen(1400, 900)

    extract_data_files()

    window.recalculate = True
    try:
        window.get_num_enabled_locations()
    except (SettingsException,ValueError):
        window.resetSettings()

    sys.exit(app.exec())


def extract_data_files():
    """Extracts the bundled data files if they're missing or from another version."""
    extracted_data_path = Path("extracted_data/version.txt")
    data_version = "None"
    if extracted_data_path.is_file():
        with open(extracted_data_path.absolute(), "r") as f:
            data_version = f.read().strip()
    if data_version == EXTRACTED_DATA_UPDATE_VERSION:
        return

    with zipfile.ZipFile(resource_path("extracted_data.zip"),'r') as zip_ref:
        files = zip_ref.infolist()
        progress = ProgressPanel("Setting up data files...", "First Time Data Extraction", maximum=len(files))
        progress.start()
        try:
            for index, file in enumerate(files):
                zip_ref.extract(file, ".")
                if index % 50 == 0:
                    progress.set_progress(index)
        finally:
            progress.close()


if __name__ == "__main__":
    main()
