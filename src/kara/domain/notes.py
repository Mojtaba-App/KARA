"""Note values, constrained rich text, and template validation."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from html import escape, unescape
from html.parser import HTMLParser

from kara.domain.contacts import normalize_label

MAX_TITLE_LENGTH = 200
MAX_BODY_HTML_LENGTH = 200_000
MAX_BODY_PLAIN_LENGTH = 100_000
MAX_TAG_LENGTH = 100
MAX_TAGS_PER_NOTE = 50
MAX_TEMPLATE_TITLE_LENGTH = 120
DEFAULT_NOTE_TITLE = "بدون عنوان"
TEMPLATE_KINDS = frozenset({"blank", "meeting", "checklist", "journal", "user"})
NOTE_VIEWS = frozenset({"active", "archived", "trash"})
NOTE_SORT_FIELDS = frozenset({"title", "created", "updated"})

_ALLOWED_TAGS = frozenset(
    {
        "a",
        "b",
        "blockquote",
        "br",
        "code",
        "div",
        "em",
        "font",
        "h1",
        "h2",
        "h3",
        "i",
        "li",
        "ol",
        "p",
        "pre",
        "s",
        "span",
        "strike",
        "strong",
        "u",
        "ul",
    }
)
_VOID_TAGS = frozenset({"br"})
_DROP_WITH_CONTENT = frozenset(
    {
        "applet",
        "audio",
        "embed",
        "form",
        "frame",
        "frameset",
        "head",
        "iframe",
        "img",
        "input",
        "link",
        "meta",
        "noscript",
        "object",
        "script",
        "style",
        "svg",
        "textarea",
        "video",
    }
)
_ALLOWED_ATTRS = {
    "a": frozenset({"href", "title"}),
    "p": frozenset({"align", "dir", "style"}),
    "div": frozenset({"align", "dir", "style"}),
    "span": frozenset({"style"}),
    "font": frozenset({"color", "face", "size"}),
    "h1": frozenset({"align", "dir", "style"}),
    "h2": frozenset({"align", "dir", "style"}),
    "h3": frozenset({"align", "dir", "style"}),
    "li": frozenset({"style"}),
    "ul": frozenset({"style"}),
    "ol": frozenset({"style"}),
    "blockquote": frozenset({"style"}),
}
_SAFE_STYLE_PROPS = frozenset(
    {
        "background-color",
        "color",
        "font-family",
        "font-size",
        "font-style",
        "font-weight",
        "text-align",
        "text-decoration",
    }
)
_SAFE_HREF = re.compile(r"^(https?://|mailto:)[^\s]+$", re.IGNORECASE)
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}\Z")
_UNSAFE_STYLE = re.compile(r"url\s*\(|expression\s*\(|javascript:", re.IGNORECASE)


class NoteValidationError(ValueError):
    """Raised when note or template input violates a domain invariant."""


def validate_color(color: str | None) -> str | None:
    """Return an uppercase #RRGGBB color or ``None`` when unset."""
    if color is None or not str(color).strip():
        return None
    value = str(color).strip()
    if _COLOR.fullmatch(value) is None:
        raise NoteValidationError("Color must use the #RRGGBB format.")
    return value.upper()


def _trimmed(value: str, field_name: str, maximum: int, *, required: bool = False) -> str:
    cleaned = value.strip()
    if required and not cleaned:
        raise NoteValidationError(f"{field_name} cannot be empty.")
    if len(cleaned) > maximum:
        raise NoteValidationError(f"{field_name} exceeds {maximum} characters.")
    return cleaned


def _safe_href(value: str) -> str | None:
    cleaned = unescape(value).strip()
    if _SAFE_HREF.fullmatch(cleaned) is None:
        return None
    return cleaned


def _safe_style(value: str) -> str | None:
    if _UNSAFE_STYLE.search(value):
        return None
    kept: list[str] = []
    for part in value.split(";"):
        if ":" not in part:
            continue
        name, raw = part.split(":", maxsplit=1)
        prop = name.strip().casefold()
        css_value = raw.strip()
        if prop not in _SAFE_STYLE_PROPS or not css_value:
            continue
        if _UNSAFE_STYLE.search(css_value):
            continue
        kept.append(f"{prop}: {css_value}")
    return "; ".join(kept) if kept else None


class _NoteHtmlSanitizer(HTMLParser):
    """Keep a constrained Qt-compatible HTML subset and drop remote content."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0
        self._open_tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = tag.casefold()
        if self._skip_depth:
            if name in _DROP_WITH_CONTENT:
                self._skip_depth += 1
            return
        if name in _DROP_WITH_CONTENT:
            self._skip_depth = 1
            return
        if name not in _ALLOWED_TAGS:
            return
        rendered = self._render_start(name, attrs)
        if name in _VOID_TAGS:
            self._parts.append(rendered)
            return
        self._parts.append(rendered)
        self._open_tags.append(name)

    def handle_endtag(self, tag: str) -> None:
        name = tag.casefold()
        if self._skip_depth:
            if name in _DROP_WITH_CONTENT:
                self._skip_depth -= 1
            return
        if name in _VOID_TAGS or name not in _ALLOWED_TAGS:
            return
        if name in self._open_tags:
            while self._open_tags:
                current = self._open_tags.pop()
                self._parts.append(f"</{current}>")
                if current == name:
                    break

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        self._parts.append(escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if not self._skip_depth:
            self._parts.append(escape(unescape(f"&{name};"), quote=False))

    def handle_charref(self, name: str) -> None:
        if not self._skip_depth:
            self._parts.append(escape(unescape(f"&#{name};"), quote=False))

    def close(self) -> None:
        super().close()
        while self._open_tags:
            self._parts.append(f"</{self._open_tags.pop()}>")

    def result(self) -> str:
        return "".join(self._parts)

    def _render_start(self, tag: str, attrs: list[tuple[str, str | None]]) -> str:
        allowed = _ALLOWED_ATTRS.get(tag, frozenset())
        rendered_attrs: list[str] = []
        for raw_name, raw_value in attrs:
            name = raw_name.casefold()
            if name not in allowed or raw_value is None:
                continue
            value = raw_value.strip()
            if name == "href":
                safe = _safe_href(value)
                if safe is None:
                    continue
                value = safe
            elif name == "style":
                safe_style = _safe_style(value)
                if safe_style is None:
                    continue
                value = safe_style
            elif name == "color":
                try:
                    color = validate_color(value if value.startswith("#") else f"#{value}")
                except NoteValidationError:
                    continue
                if color is None:
                    continue
                value = color
            rendered_attrs.append(f'{name}="{escape(value, quote=True)}"')
        suffix = f" {' '.join(rendered_attrs)}" if rendered_attrs else ""
        if tag in _VOID_TAGS:
            return f"<{tag}{suffix} />"
        return f"<{tag}{suffix}>"


class _PlainTextExtractor(HTMLParser):
    """Collect visible text from already-sanitized note HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.casefold() in {"br", "p", "div", "li", "h1", "h2", "h3", "tr"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.casefold() in {"p", "div", "li", "h1", "h2", "h3"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def result(self) -> str:
        text = unescape("".join(self._parts))
        return " ".join(unicodedata.normalize("NFKC", text).split())


def sanitize_note_html(value: str) -> str:
    """Return constrained note HTML without scripts, images, or remote loads."""
    if len(value) > MAX_BODY_HTML_LENGTH:
        raise NoteValidationError(f"Note body exceeds {MAX_BODY_HTML_LENGTH} characters.")
    parser = _NoteHtmlSanitizer()
    parser.feed(value)
    parser.close()
    sanitized = parser.result().strip()
    if len(sanitized) > MAX_BODY_HTML_LENGTH:
        raise NoteValidationError(f"Note body exceeds {MAX_BODY_HTML_LENGTH} characters.")
    return sanitized


def html_to_plain_text(value: str) -> str:
    """Extract a searchable plain-text projection from note HTML."""
    parser = _PlainTextExtractor()
    parser.feed(value)
    parser.close()
    plain = parser.result()
    if len(plain) > MAX_BODY_PLAIN_LENGTH:
        raise NoteValidationError(f"Note text exceeds {MAX_BODY_PLAIN_LENGTH} characters.")
    return plain


def normalize_tags(names: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Return unique trimmed tag names, preserving the first spelling."""
    unique: dict[str, str] = {}
    for name in names:
        cleaned = name.strip()
        if not cleaned:
            continue
        if len(cleaned) > MAX_TAG_LENGTH:
            raise NoteValidationError(f"Tag exceeds {MAX_TAG_LENGTH} characters.")
        unique.setdefault(normalize_label(cleaned), cleaned)
    if len(unique) > MAX_TAGS_PER_NOTE:
        raise NoteValidationError(f"A note can have at most {MAX_TAGS_PER_NOTE} tags.")
    return tuple(unique.values())


@dataclass(frozen=True, slots=True)
class NoteDraft:
    """Validated user-entered values for creating or updating a note."""

    title: str = ""
    body_html: str = ""
    category_id: int | None = None
    color: str | None = None
    is_favorite: bool = False
    is_pinned: bool = False
    is_archived: bool = False

    def __post_init__(self) -> None:
        title = _trimmed(self.title, "Title", MAX_TITLE_LENGTH)
        body_html = sanitize_note_html(self.body_html)
        body_plain = html_to_plain_text(body_html)
        if not title and not body_plain:
            title = DEFAULT_NOTE_TITLE
        if self.category_id is not None and self.category_id <= 0:
            raise NoteValidationError("Category id must be positive.")
        object.__setattr__(self, "title", title or DEFAULT_NOTE_TITLE)
        object.__setattr__(self, "body_html", body_html)
        object.__setattr__(self, "category_id", self.category_id)
        object.__setattr__(self, "color", validate_color(self.color))
        object.__setattr__(self, "is_favorite", bool(self.is_favorite))
        object.__setattr__(self, "is_pinned", bool(self.is_pinned))
        object.__setattr__(self, "is_archived", bool(self.is_archived))

    @property
    def body_plain(self) -> str:
        """Return the searchable plain-text projection of the sanitized body."""
        return html_to_plain_text(self.body_html)

    @property
    def title_normalized(self) -> str:
        """Return a normalized title used for sorting and matching."""
        return normalize_label(self.title)


@dataclass(frozen=True, slots=True)
class NoteTemplateDraft:
    """Validated title and body for a built-in or user-managed template."""

    title: str
    body_html: str = ""
    kind: str = "user"

    def __post_init__(self) -> None:
        title = _trimmed(self.title, "Template title", MAX_TEMPLATE_TITLE_LENGTH, required=True)
        kind = self.kind.strip().casefold()
        if kind not in TEMPLATE_KINDS:
            raise NoteValidationError("Unsupported template kind.")
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "body_html", sanitize_note_html(self.body_html))
        object.__setattr__(self, "kind", kind)

    @property
    def body_plain(self) -> str:
        """Return the plain-text projection of the template body."""
        return html_to_plain_text(self.body_html)

    @property
    def title_normalized(self) -> str:
        """Return a normalized template title for uniqueness checks."""
        return normalize_label(self.title)


BUILTIN_TEMPLATES: tuple[NoteTemplateDraft, ...] = (
    NoteTemplateDraft("یادداشت خالی", "<p></p>", "blank"),
    NoteTemplateDraft(
        "صورتجلسه",
        "<h2>صورتجلسه</h2><p>تاریخ:</p><p>حاضرین:</p><p>دستور جلسه:</p><p>تصمیم‌ها:</p>",
        "meeting",
    ),
    NoteTemplateDraft(
        "فهرست کارها",
        "<h2>فهرست کارها</h2><ul><li>مورد اول</li><li>مورد دوم</li></ul>",
        "checklist",
    ),
    NoteTemplateDraft(
        "یادداشت روزانه",
        "<h2>یادداشت روزانه</h2><p>امروز:</p><p>کارهای انجام‌شده:</p><p>یادداشت‌ها:</p>",
        "journal",
    ),
)
