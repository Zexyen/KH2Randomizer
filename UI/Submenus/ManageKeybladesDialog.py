from PIL import Image
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QVBoxLayout, QGridLayout, QLabel

from Class.seedSettings import SeedSettings
from Module import appconfig
from Module.cosmeticsmods.keyblade import KeybladeRandomizer, ReplacementKeyblade
from UI import theme, configui
from UI.Submenus.KeybladePackageDialog import KeybladePackageDialog, KeybladeModImportDialog
from UI.Submenus.SubMenu import KH2Submenu
from UI.keybladeworker import ExtractVanillaKeybladesWorker, ImportCustomKeybladesWorker, ImportKh1KeybladePackWorker, \
    ImportBirthBySleepKeybladePackWorker
from UI.panels import choose_files, open_link, show_folder
from UI.qtlib import button, clear_layout, menu_button, show_alert
from UI.shell import Panel


class ManageKeybladesDialog(Panel):
    panel_width = 900

    def __init__(self, settings: SeedSettings):
        super().__init__()
        self.settings = settings

        self.setWindowTitle("Manage Keyblades")

        self.footer = [
            menu_button("Import", [
                ("Add Keyblade(s) from .kh2randokb Files", self._import_keyblades),
                ("Add Keyblade(s) from OpenKH Mod", self._import_mod),
                ("Download KH1 Keyblade Pack (Zurphing)", self._import_kh1_keyblade_pack),
                ("Download BBS Keyblade Pack (Kite2810)", self._import_birth_by_sleep_keyblade_pack),
            ]),
            button("Create .kh2randokb", self._show_keyblade_packager),
            button("Open Custom Folder", self._open_custom_keyblades_folder),
        ]

        custom_grid = QGridLayout()
        custom_grid.setHorizontalSpacing(4)
        self.custom_grid = custom_grid

        vanilla_grid = QGridLayout()
        vanilla_grid.setHorizontalSpacing(4)
        self.vanilla_grid = vanilla_grid

        scroll_layout = QVBoxLayout()
        scroll_layout.addWidget(KH2Submenu.make_styled_frame(custom_grid, theme.RED, "Custom"))
        scroll_layout.addWidget(KH2Submenu.make_styled_frame(vanilla_grid, theme.YELLOW, "In-Game"))
        scroll_layout.addStretch(stretch=1)
        self.setLayout(scroll_layout)

        self._refresh_custom_section()
        self._refresh_vanilla_section()

    def _refresh_custom_section(self):
        custom_grid = self.custom_grid
        clear_layout(custom_grid)
        if appconfig.read_custom_visuals_path() is None:
            label = QLabel(configui.CUSTOM_VISUALS_NOT_CHOSEN)
            configure_button = button("Configure", self._configure_custom_visuals)
            self.custom_grid.addWidget(label, 0, 0)
            self.custom_grid.addWidget(configure_button, 1, 0)
        else:
            self._refresh_keyblade_info(custom_grid, KeybladeRandomizer.collect_custom_keyblades())

    def _refresh_vanilla_section(self):
        vanilla_grid = self.vanilla_grid
        clear_layout(vanilla_grid)
        vanilla_keyblades = KeybladeRandomizer.collect_vanilla_keyblades()
        if not vanilla_keyblades:
            label = QLabel("Vanilla keyblades have not been extracted.")
            extract_button = button("Extract Vanilla Keyblades", self._extract_vanilla_keyblades)
            vanilla_grid.addWidget(label, 0, 0)
            vanilla_grid.addWidget(extract_button, 1, 0)
        else:
            self._refresh_keyblade_info(vanilla_grid, vanilla_keyblades)

    @staticmethod
    def _refresh_keyblade_info(grid: QGridLayout, keyblades: list[ReplacementKeyblade]):
        for row, keyblade in enumerate(keyblades):
            itempic_thumbnail = keyblade.itempic_thumbnail()
            itempic_label = QLabel("")
            itempic_label.setFixedSize(QSize(48, 48))
            if itempic_thumbnail:
                with Image.open(itempic_thumbnail) as image:
                    itempic_label.setPixmap(image.resize((48, 48)).toqpixmap())

            name_label = QLabel(keyblade.name)
            author_label = QLabel(keyblade.author)

            if keyblade.source:
                source_widget = button("Source", lambda url=keyblade.source: open_link(url))
            else:
                source_widget = QLabel("")

            grid.addWidget(itempic_label, row, 0)
            grid.addWidget(name_label, row, 1)
            grid.addWidget(author_label, row, 2)
            grid.addWidget(source_widget, row, 3)

    def _open_custom_keyblades_folder(self):
        custom_visuals_path = appconfig.read_custom_visuals_path()
        if custom_visuals_path is None:
            show_alert(configui.CUSTOM_VISUALS_NOT_CHOSEN)
            if configui.custom_visuals_folder_getter():
                self._refresh_custom_section()
        else:
            keyblades_path = custom_visuals_path / KeybladeRandomizer.directory_name()
            keyblades_path.mkdir(parents=True, exist_ok=True)
            show_folder(keyblades_path)

    def _configure_custom_visuals(self):
        if configui.custom_visuals_folder_getter():
            self._refresh_custom_section()

    def _extract_vanilla_keyblades(self):
        worker = ExtractVanillaKeybladesWorker()
        worker.finished.connect(self._refresh_vanilla_section)
        worker.start()

    def _import_kh1_keyblade_pack(self):
        worker = ImportKh1KeybladePackWorker()
        worker.finished.connect(self._refresh_custom_section)
        worker.start()

    def _import_birth_by_sleep_keyblade_pack(self):
        worker = ImportBirthBySleepKeybladePackWorker()
        worker.finished.connect(self._refresh_custom_section)
        worker.start()

    def _show_keyblade_packager(self):
        KeybladePackageDialog(self.settings).exec()

    def _import_keyblades(self):
        file_paths = choose_files("Add Keyblade(s)", "Randomizer Keyblades (*.kh2randokb)")
        if len(file_paths) > 0:
            worker = ImportCustomKeybladesWorker(keyblade_file_paths=file_paths)
            worker.finished.connect(self._refresh_custom_section)
            worker.start()
        else:
            show_alert("No keyblades selected.", title="Import Keyblade(s)")

    def _import_mod(self):
        KeybladeModImportDialog(self.settings).exec()
        self._refresh_custom_section()
