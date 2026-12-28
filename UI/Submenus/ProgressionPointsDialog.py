from PySide6.QtWidgets import QVBoxLayout

from Class import settingkey
from Class.seedSettings import SeedSettings
from UI import theme
from UI.Submenus.SubMenu import KH2Submenu
from UI.shell import Panel


class ProgressionPointsDialog(Panel):
    panel_width = 760
    scrolls = False

    def __init__(self, seed_settings: SeedSettings):
        super().__init__()
        self.setWindowTitle("Progression Points")

        self.seed_settings = seed_settings

        submenu_layout = KH2Submenu("Progression Points", seed_settings, hue=theme.PURPLE)
        submenu_layout.start_column()
        submenu_layout.start_group()
        submenu_layout.add_option(settingkey.PROGRESSION_POINT_SELECT)
        submenu_layout.end_group()
        submenu_layout.end_column()
        submenu_layout.finalizeMenu()

        main = QVBoxLayout()
        main.addWidget(submenu_layout)

        self.setLayout(main)
