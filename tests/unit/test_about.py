"""Public About identity and contact URLs."""

from kara import __version__
from kara.about import (
    CONTACT_EMAIL,
    ISSUES_URL,
    MAILTO_URL,
    REPOSITORY_URL,
    version_label,
)


def test_about_contact_links_are_public_and_complete() -> None:
    assert REPOSITORY_URL == "https://github.com/Mojtaba-App/KARA"
    assert ISSUES_URL == "https://github.com/Mojtaba-App/KARA/issues"
    assert CONTACT_EMAIL == "seyedmojtaba.abbasi@gmail.com"
    assert MAILTO_URL.startswith(f"mailto:{CONTACT_EMAIL}?subject=")
    assert version_label() == f"نسخه {__version__}"
