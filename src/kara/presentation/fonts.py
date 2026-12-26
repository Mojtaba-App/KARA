"""Vazirmatn-first font discovery with an explicit system fallback."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True, slots=True)
class FontSelection:
    """The selected UI font and how it was found."""

    preferred_family: str
    family: str
    source: str


def select_font_family(
    installed_families: Iterable[str],
    preferred_family: str = "Vazirmatn",
    fallback_families: tuple[str, ...] = ("Segoe UI", "Tahoma", "Noto Sans", "Arial"),
) -> tuple[str, str]:
    """Choose the preferred font, a known fallback, or a generic sans-serif."""
    families = {family.casefold(): family for family in installed_families}
    preferred = families.get(preferred_family.casefold())
    if preferred is not None:
        return preferred, "preferred"

    for fallback in fallback_families:
        installed = families.get(fallback.casefold())
        if installed is not None:
            return installed, "fallback"
    return "sans-serif", "generic"


class FontManager:
    """Load a local Vazirmatn asset when present, then discover system fonts."""

    preferred_family = "Vazirmatn"

    def __init__(self, resource_dir: Path | None = None) -> None:
        self.resource_dir = (
            resource_dir
            if resource_dir is not None
            else Path(__file__).resolve().parent / "resources" / "fonts"
        )

    def load(self) -> FontSelection:
        """Load a licensed local font file if supplied, else use an installed font."""
        if self.resource_dir.is_dir():
            for font_path in sorted(self.resource_dir.iterdir()):
                if (
                    font_path.suffix.casefold() not in {".otf", ".ttf"}
                    or self.preferred_family.casefold() not in font_path.stem.casefold()
                ):
                    continue
                font_id = QFontDatabase.addApplicationFont(str(font_path))
                if font_id >= 0:
                    families = QFontDatabase.applicationFontFamilies(font_id)
                    family, source = select_font_family(families, self.preferred_family)
                    if source == "preferred":
                        return FontSelection(self.preferred_family, family, "bundled")

        family, source = select_font_family(QFontDatabase.families(), self.preferred_family)
        return FontSelection(
            preferred_family=self.preferred_family,
            family=family,
            source="installed" if source == "preferred" else source,
        )

    @staticmethod
    def apply(application: QApplication, selection: FontSelection, size: int = 10) -> None:
        """Set the resolved font as the application-wide Qt default."""
        application.setFont(QFont(selection.family, size))
