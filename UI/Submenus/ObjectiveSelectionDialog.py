import copy

from PySide6.QtWidgets import QVBoxLayout, QPushButton

from Class import settingkey
from Class.seedSettings import SeedSettings
from List import ObjectiveList
from List.configDict import ObjectivePoolOption
from UI import theme
from UI.Submenus.SubMenu import KH2Submenu
from UI.shell import Panel


class ObjectiveSelectionDialog(Panel):
    panel_width = 1000
    scrolls = False

    def __init__(self, seed_settings: SeedSettings):
        super().__init__()
        self.setWindowTitle("Objective List")

        self.seed_settings = seed_settings

        self.submenu_layout = KH2Submenu("Possible Objectives", seed_settings, hue=theme.RED)
        self.submenu_layout.start_column()
        self.submenu_layout.start_group()
        def make_objective_lambda(o: ObjectivePoolOption):
            return lambda : self.select_subset(o)
        for o in ObjectivePoolOption:
            button = QPushButton(o.value)
            self.submenu_layout.pending_group.addWidget(button)
            button.clicked.connect(make_objective_lambda(o))

        self.submenu_layout.end_group(title="Choose by Type")
        self.submenu_layout.start_group()
        self.submenu_layout.add_option(settingkey.OBJECTIVE_POOL_MULTISELECT)
        self.submenu_layout.end_group(title="Possible Objectives")
        self.submenu_layout.end_column()
        self.submenu_layout.finalizeMenu()

        main = QVBoxLayout()
        main.addWidget(self.submenu_layout)

        self.setLayout(main)

    def select_subset(self, pool_option: ObjectivePoolOption):
        full_objective_list = ObjectiveList.get_full_objective_list()
        if pool_option == ObjectivePoolOption.BOSSES.value:
            full_objective_list = [o for o in full_objective_list if o.Type == ObjectiveList.ObjectiveType.BOSS]
        elif pool_option == ObjectivePoolOption.NOBOSSES.value:
            full_objective_list = [o for o in full_objective_list if o.Type == ObjectiveList.ObjectiveType.WORLDPROGRESS or o.Type == ObjectiveList.ObjectiveType.FIGHT]
        elif pool_option == ObjectivePoolOption.HITLIST.value:
            full_objective_list = [o for o in full_objective_list if o.Difficulty==ObjectiveList.ObjectiveDifficulty.LATEST ]
        elif pool_option == ObjectivePoolOption.LASTSTORY.value:
            full_objective_list = ObjectiveList.get_last_story_objectives()

        objective_names = {objective.Name for objective in full_objective_list}
        setting, _ = self.submenu_layout.widgets_and_settings_by_name[settingkey.OBJECTIVE_POOL_MULTISELECT]
        self.submenu_layout.select_choices(
            settingkey.OBJECTIVE_POOL_MULTISELECT, [key for key in setting.choice_keys if key in objective_names]
        )
