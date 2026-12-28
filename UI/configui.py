from Module import appconfig, keyhole
from Module.cosmetics import CosmeticsMod
from UI.panels import choose_folder, show_alert


CUSTOM_MUSIC_NOT_CHOSEN = "Custom Music Folder has not been chosen."
CUSTOM_VISUALS_NOT_CHOSEN = "Custom Visuals Folder has not been chosen."
GAME_DATA_NOT_FOUND = "Kingdom Hearts HD 1.5+2.5 ReMIX game folder has not been chosen."
OPENKH_LOCATION_NOT_CHOSEN = "OpenKH installation location has not been chosen."


def openkh_folder_getter() -> bool:
    selected_directory = choose_folder("Select OpenKH Folder")
    if selected_directory is None:
        return False

    if not appconfig.is_openkh_folder(selected_directory):
        show_alert("Not a valid OpenKH folder.")
        return False

    appconfig.write_openkh_path(str(selected_directory))
    return True


def game_folder_getter() -> bool:
    if keyhole.tool() is None:
        show_alert("Keyhole is missing, so the game files can't be read. See the README for how to install it.")
        return False

    selected_directory = choose_folder("Select Kingdom Hearts HD 1.5+2.5 ReMIX Folder")
    if selected_directory is None:
        return False

    if not any((selected_directory / "Image" / "dt").glob("kh2_*.hed")):
        show_alert("Not a valid game folder. It should have the KH2 archives in Image/dt.")
        return False

    appconfig.write_game_folder(str(selected_directory))
    return True


def custom_music_folder_getter() -> bool:
    selected_directory = choose_folder("Select Custom Music Folder")
    if selected_directory is None:
        return False

    CosmeticsMod.bootstrap_custom_music_folder(selected_directory)
    appconfig.write_custom_music_path(str(selected_directory))
    return True


def custom_visuals_folder_getter() -> bool:
    selected_directory = choose_folder("Select Custom Visuals Folder")
    if selected_directory is None:
        return False

    CosmeticsMod.bootstrap_custom_visuals_folder(selected_directory)
    appconfig.write_custom_visuals_path(str(selected_directory))
    return True
