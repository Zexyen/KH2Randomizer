from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from Module import appconfig, keyhole
from Module.cosmetics import CosmeticsMod
from UI.qtlib import show_alert


CUSTOM_MUSIC_NOT_CHOSEN = "Custom Music Folder has not been chosen."
CUSTOM_VISUALS_NOT_CHOSEN = "Custom Visuals Folder has not been chosen."
GAME_DATA_NOT_FOUND = "Kingdom Hearts HD 1.5+2.5 ReMIX game folder has not been chosen."
OPENKH_LOCATION_NOT_CHOSEN = "OpenKH installation location has not been chosen."


def openkh_folder_getter() -> bool:
    save_file_widget = QFileDialog()
    selected_directory = save_file_widget.getExistingDirectory(caption="Select OpenKH Folder")

    if selected_directory is None or selected_directory == "":
        return False

    selected_path = Path(selected_directory)
    if not appconfig.is_openkh_folder(selected_path):
        show_alert("Not a valid OpenKH folder.")
        return False

    appconfig.write_openkh_path(selected_directory)
    return True


def game_folder_getter() -> bool:
    if keyhole.tool() is None:
        show_alert("Keyhole is missing, so the game files can't be read. See the README for how to install it.")
        return False

    save_file_widget = QFileDialog()
    selected_directory = save_file_widget.getExistingDirectory(caption="Select Kingdom Hearts HD 1.5+2.5 ReMIX Folder")

    if selected_directory is None or selected_directory == "":
        return False

    if not any(Path(selected_directory, "Image", "dt").glob("kh2_*.hed")):
        show_alert("Not a valid game folder. It should have the KH2 archives in Image/dt.")
        return False

    appconfig.write_game_folder(selected_directory)
    return True


def custom_music_folder_getter() -> bool:
    save_file_widget = QFileDialog()
    selected_directory = save_file_widget.getExistingDirectory(caption="Select Custom Music Folder")

    if selected_directory is None or selected_directory == "":
        return False

    CosmeticsMod.bootstrap_custom_music_folder(Path(selected_directory))
    appconfig.write_custom_music_path(selected_directory)
    return True


def custom_visuals_folder_getter() -> bool:
    save_file_widget = QFileDialog()
    selected_directory = save_file_widget.getExistingDirectory(caption="Select Custom Visuals Folder")

    if selected_directory is None or selected_directory == "":
        return False

    CosmeticsMod.bootstrap_custom_visuals_folder(Path(selected_directory))
    appconfig.write_custom_visuals_path(selected_directory)
    return True
