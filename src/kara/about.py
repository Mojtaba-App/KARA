"""Public product identity and contact details shown in About."""

from urllib.parse import quote

from kara import __version__

PRODUCT_NAME = "کارا"
PRODUCT_NAME_LATIN = "KARA"
PRODUCT_TAGLINE = "دستیار رومیزی آفلاین"
PRODUCT_SUMMARY = (
    "کارا مخاطبین، یادداشت‌ها و یادآوری‌ها را روی همین رایانه نگه می‌دارد. "
    "برای کار روزمره به اینترنت نیاز ندارد."
)
REPOSITORY_URL = "https://github.com/Mojtaba-App/KARA"
ISSUES_URL = "https://github.com/Mojtaba-App/KARA/issues"
CONTACT_EMAIL = "seyedmojtaba.abbasi@gmail.com"
MAILTO_URL = f"mailto:{CONTACT_EMAIL}?subject={quote('پیشنهاد یا گزارش کارا')}"


def version_label() -> str:
    """Return the Persian version caption for About and related UI."""
    return f"نسخه {__version__}"
