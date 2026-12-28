from PySide6.QtGui import QPixmap, Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout

from Module.resources import resource_path
from Module.version import LOCAL_UI_VERSION
from UI.panels import open_link
from UI.qtlib import button
from UI.shell import Panel


class AboutDialog(Panel):
    panel_width = 620

    def __init__(self):
        super().__init__("About")

        header_label = QLabel()
        header_label.setPixmap(QPixmap(resource_path("static/icons/misc/randomizer-header.png")))

        message = QLabel(
            "Kingdom Hearts II Randomizer Seed Generator\n"
            f"Version {LOCAL_UI_VERSION}\n\n"
            "Created by Equations19, Thundrio, Tommadness, and ZakTheRobot\n\n"
            "Thank you to all contributors, testers, and advocates."
        )
        message.setWordWrap(True)

        layout = QVBoxLayout()
        layout.addWidget(header_label, alignment=Qt.AlignHCenter)
        layout.addWidget(message)
        for name, url in [
            ("Website", "https://tommadness.github.io/KH2Randomizer"),
            ("GitHub", "https://github.com/tommadness/KH2Randomizer"),
            ("Discord", "https://discord.gg/KH2FMRando"),
            ("Acknowledgements", "https://github.com/tommadness/KH2Randomizer#acknowledgements"),
        ]:
            layout.addWidget(button(name, lambda link=url: open_link(link)))
        layout.addStretch()
        self.setLayout(layout)
