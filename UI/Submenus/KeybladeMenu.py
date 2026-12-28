from PySide6.QtWidgets import QPushButton

from Class import settingkey
from Class.seedSettings import SeedSettings
from List.ItemList import Items
from UI import theme
from UI.Submenus.SubMenu import KH2Submenu

_SUPPORT_ABILITIES_GROUP = "support_abilities"
_ACTION_ABILITIES_GROUP = "action_abilities"
_EQUIP_ABILITIES_GROUP = "equipment_abilities"

class KeybladeMenu(KH2Submenu):

    def __init__(self, settings: SeedSettings):
        super().__init__(title='Equipment', settings=settings, hue=theme.BLUE)

        self.start_column("Randomization")
        self.start_group()
        self.add_option(settingkey.KEYBLADE_STATS_RANDOMIZED)
        self.add_option(settingkey.KEYBLADE_MIN_STAT)
        self.add_option(settingkey.KEYBLADE_MAX_STAT)
        self.end_group('Keyblade Statistics')

        self.start_group()
        self.add_option(settingkey.KEYBLADE_ABILITIES_RANDOMIZED)
        self.end_group("Keyblade Abilities")

        self.start_group()
        self.add_option(settingkey.ARMOR_ACCESSORY_ABILITIES)
        self.end_group("Armor/Accessory Abilities")
        self.end_column()

        self.start_column("Support Abilities")
        self.start_group()
        self.set_group_widget(self._keyblade_support_abilities_presets_menu_button())
        self.add_option(settingkey.KEYBLADE_SUPPORT_ABILITIES)
        self.end_group("Support Keyblade Abilities", group_id=_SUPPORT_ABILITIES_GROUP)
        self.end_column()

        self.start_column("Action Abilities")
        self.start_group()
        self.set_group_widget(self._keyblade_action_abilities_presets_menu_button())
        self.add_option(settingkey.KEYBLADE_ACTION_ABILITIES)
        self.end_group("Action Keyblade Abilities", group_id=_ACTION_ABILITIES_GROUP)
        self.end_column()

        self.start_column("Armor/Accessory")
        self.start_group()
        self.set_group_widget(self._armor_accessory_abilities_presets_menu_button())
        self.add_option(settingkey.ARMOR_ACCESSORY_ABILITY_LIST)
        self.end_group("Armor/Accessory Abilities", group_id=_EQUIP_ABILITIES_GROUP)
        self.end_column()

        self.finalizeMenu()

        settings.observe(settingkey.KEYBLADE_STATS_RANDOMIZED, self._refresh_keyblade_stat_options)
        settings.observe(settingkey.KEYBLADE_ABILITIES_RANDOMIZED, self._refresh_keyblade_ability_options)
        settings.observe(settingkey.ARMOR_ACCESSORY_ABILITIES, self._refresh_equipment_ability_options)

    def toggle_all_items(self, setting_name: str, val: bool):
        setting, _ = self.widgets_and_settings_by_name[setting_name]
        self.select_choices(setting_name, list(setting.choice_keys) if val else [])

    def _refresh_keyblade_stat_options(self):
        keyblade_stats_randomized = self.settings.get(settingkey.KEYBLADE_STATS_RANDOMIZED)
        self.set_option_visibility(settingkey.KEYBLADE_MIN_STAT, keyblade_stats_randomized)
        self.set_option_visibility(settingkey.KEYBLADE_MAX_STAT, keyblade_stats_randomized)

    def _refresh_keyblade_ability_options(self):
        keyblade_abilities_randomized = self.settings.get(settingkey.KEYBLADE_ABILITIES_RANDOMIZED)
        self.set_group_visibility(_SUPPORT_ABILITIES_GROUP, keyblade_abilities_randomized)
        self.set_group_visibility(_ACTION_ABILITIES_GROUP, keyblade_abilities_randomized)

    def _keyblade_support_abilities_presets_menu_button(self) -> QPushButton:
        return KH2Submenu.make_menu_button("Support Abilities", [
            ("Select All", lambda: self.toggle_all_items(settingkey.KEYBLADE_SUPPORT_ABILITIES, True)),
            ("Select None", lambda: self.toggle_all_items(settingkey.KEYBLADE_SUPPORT_ABILITIES, False)),
        ])

    def _keyblade_action_abilities_presets_menu_button(self) -> QPushButton:
        return KH2Submenu.make_menu_button("Action Abilities", [
            ("Select All", lambda: self.toggle_all_items(settingkey.KEYBLADE_ACTION_ABILITIES, True)),
            ("Select None", lambda: self.toggle_all_items(settingkey.KEYBLADE_ACTION_ABILITIES, False)),
        ])

    def _refresh_equipment_ability_options(self):
        equipment_abilities_randomized = self.settings.get(settingkey.ARMOR_ACCESSORY_ABILITIES)
        self.set_group_visibility(_EQUIP_ABILITIES_GROUP, equipment_abilities_randomized)

    def _armor_accessory_abilities_presets_menu_button(self) -> QPushButton:
        return KH2Submenu.make_menu_button("Armor/Accessory Abilities", [
            ("Select All", lambda: self.toggle_all_items(settingkey.ARMOR_ACCESSORY_ABILITY_LIST, True)),
            ("Select None", lambda: self.toggle_all_items(settingkey.ARMOR_ACCESSORY_ABILITY_LIST, False)),
            ("Support Only", self._armor_accessories_support_only),
        ])

    def _armor_accessories_support_only(self):
        ability_ids = list(set([str(item.Id) for item in Items.equipment_eligible_support_abilities()]))
        self.settings.set(settingkey.ARMOR_ACCESSORY_ABILITY_LIST, ability_ids)
        self.update_widget(settingkey.ARMOR_ACCESSORY_ABILITY_LIST)
