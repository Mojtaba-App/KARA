"""Note domain validation, HTML sanitizing, and template rules."""

import pytest

from kara.domain.notes import (
    NoteDraft,
    NoteTemplateDraft,
    NoteValidationError,
    html_to_plain_text,
    sanitize_note_html,
)


def test_note_draft_defaults_empty_content_to_untitled() -> None:
    draft = NoteDraft(title="  ", body_html="")

    assert draft.title == "بدون عنوان"
    assert draft.body_plain == ""


def test_note_html_sanitizer_strips_scripts_images_and_unsafe_links() -> None:
    dirty = (
        "<p>سلام</p><script>alert(1)</script>"
        '<img src="https://example.test/x.png" />'
        '<a href="javascript:alert(1)">بد</a>'
        '<a href="https://example.test/docs">مستند</a>'
        '<p style="color: #112233; background: url(https://evil.test/x)">رنگ</p>'
    )

    cleaned = sanitize_note_html(dirty)

    assert "script" not in cleaned.casefold()
    assert "<img" not in cleaned.casefold()
    assert "javascript:" not in cleaned.casefold()
    assert "https://example.test/docs" in cleaned
    assert "url(" not in cleaned.casefold()
    assert "سلام" in html_to_plain_text(cleaned)
    assert "مستند" in html_to_plain_text(cleaned)


def test_note_draft_rejects_invalid_color_and_long_title() -> None:
    with pytest.raises(NoteValidationError, match="Color"):
        NoteDraft(title="A", color="blue")
    with pytest.raises(NoteValidationError, match="Title exceeds"):
        NoteDraft(title="ن" * 201)


def test_template_requires_title_and_supported_kind() -> None:
    template = NoteTemplateDraft("  صورتجلسه  ", "<p>متن</p>", "MEETING")

    assert template.title == "صورتجلسه"
    assert template.kind == "meeting"
    assert "متن" in template.body_plain

    with pytest.raises(NoteValidationError, match="Template title"):
        NoteTemplateDraft("  ")
    with pytest.raises(NoteValidationError, match="Unsupported template"):
        NoteTemplateDraft("قالب", kind="unknown")
