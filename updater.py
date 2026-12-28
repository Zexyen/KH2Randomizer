import subprocess
import sys

from PySide6 import QtGui
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QLabel, QGridLayout, QWidget, QListWidget, QPushButton, QPlainTextEdit

from Module import platformutils
from Module.resources import resource_path
from UI import theme
from UI.GithubInfo.releaseInfo import GithubReleaseInfo, KH2RandomizerGithubReleases, update_install_target
from UI.shell import ShellWindow


class KH2RandoUpdater(ShellWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("KH2 Randomizer Seed Generator Updater")
        self.setWindowIcon(QIcon(resource_path("Module/icon.png")))
        releases = KH2RandomizerGithubReleases()
        self.updates = releases.get_update_infos()
        grid = QGridLayout()
        if len(self.updates)==0:
            label = QLabel("No new updates. You are up to date.")
            grid.addWidget(label,0,0)
        else:
            # loop through updates, putting most up to date at the top
            self.update_list_widget = QListWidget(self)
            self.patch_notes = QPlainTextEdit(self)
            self.patch_notes.setReadOnly(True)
            for update_info in self.updates:
                self.update_list_widget.addItem(str(update_info.version))
            self.update_list_widget.itemSelectionChanged.connect(self.update_patch_notes)
            self.update_list_widget.setCurrentRow(0)

            download_button = QPushButton("Download Selected Update")
            download_button.clicked.connect(self.download_selected_update)

            grid.addWidget(self.update_list_widget, 0, 0)
            grid.addWidget(self.patch_notes, 0, 1)
            download_button.setProperty("cssClass", "primary")
            grid.addWidget(download_button, 1, 0, 1, 2)
            grid.setColumnStretch(1, 2)

        widget = QWidget()
        widget.setLayout(grid)
        self.set_content(widget)
    
    def update_patch_notes(self):
        for index in self.update_list_widget.selectedIndexes():
            self.patch_notes.setPlainText(self.updates[index.row()].notes)
    
    def download_selected_update(self):
        for index in self.update_list_widget.selectedIndexes():
            update_info : GithubReleaseInfo = self.updates[index.row()]
            result = update_info.download_release()
            if result:
                if platformutils.is_windows():
                    process = subprocess.Popen("KH2.Randomizer.exe", env=platformutils.new_instance_environment())
                else:
                    process = subprocess.Popen([str(update_install_target())])
                sys.exit()
    


def main():
    platformutils.initialize_application_data_directory()
    app = QApplication([])
    QtGui.QFontDatabase.addApplicationFont(resource_path('static/KHMenu.otf'))
    app.setStyleSheet(theme.stylesheet())
    window = KH2RandoUpdater()
    window.show_for_screen(1100, 700)
    sys.exit(app.exec())


if __name__=="__main__":
    main()
