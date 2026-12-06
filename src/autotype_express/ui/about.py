"""The About dialog: logo, version, publisher, copyright, links and license."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from autotype_express._meta import (
    APP_NAME,
    COPYRIGHT_CONTRIBUTORS,
    COPYRIGHT_OWNER,
    LICENSE_NAME,
    LICENSE_URL,
    MARKETING_TAGLINE,
    PUBLISHER,
    PUBLISHER_URL,
    PUBLISHER_URL_TEXT,
    REPO_URL,
    TAGLINE,
    __version__,
)
from autotype_express.ui import icons


def _label(text: str, name: str = "", *, rich: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(True)
    if rich:
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setOpenExternalLinks(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    return label


def _link(url: str, text: str) -> str:
    return f'<a href="{url}">{text}</a>'


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None, settings_file: Path | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("aboutDialog")
        self.setWindowTitle(f"About {APP_NAME}")
        self.setWindowIcon(icons.app_icon())
        self.setMinimumWidth(460)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 16)
        outer.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(icons.app_icon().pixmap(QSize(72, 72)))
        logo.setAlignment(Qt.AlignmentFlag.AlignTop)
        head.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(_label(APP_NAME, "title"))
        titles.addWidget(_label(TAGLINE, "subtitle"))
        self.version_label = _label(f"Version {__version__}", "muted")
        titles.addWidget(self.version_label)
        titles.addStretch(1)
        head.addLayout(titles, 1)
        outer.addLayout(head)

        outer.addWidget(_label(MARKETING_TAGLINE, "sectionTitle"))
        outer.addWidget(
            _label(
                "Types the text you choose into the active window, one keystroke at a time, "
                "at a speed you control.",
                "muted",
            )
        )

        self.links_label = _label(
            f"Publisher: {PUBLISHER}<br>"
            f"Website: {_link(PUBLISHER_URL, PUBLISHER_URL_TEXT)}<br>"
            f"Source code: {_link(REPO_URL, 'GitHub repository')}",
            rich=True,
        )
        outer.addWidget(self.links_label)

        self.legal_label = _label(
            f"{COPYRIGHT_OWNER}.<br>{COPYRIGHT_CONTRIBUTORS}.<br>"
            f"Free software under the {_link(LICENSE_URL, LICENSE_NAME)} (GPL-3.0). "
            "It comes with ABSOLUTELY NO WARRANTY.<br>"
            "Includes Qt for Python (PySide6) under the LGPL-3.0; see "
            "THIRD-PARTY-NOTICES.txt.",
            "hint",
            rich=True,
        )
        outer.addWidget(self.legal_label)

        if settings_file is not None:
            outer.addWidget(_label(f"Settings: {settings_file}", "hint"))

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        outer.addWidget(buttons)
