"""Persian mapping for user-visible validation messages."""

from kara.presentation.user_errors import persian_duplicate_reason, persian_user_error


def test_unknown_messages_are_returned_unchanged() -> None:
    assert persian_user_error("پیام سفارشی") == "پیام سفارشی"


def test_field_length_and_empty_messages_are_translated() -> None:
    assert persian_user_error("First name cannot be empty.") == "نام را وارد کنید."
    assert (
        persian_user_error("The selected file could not be read.") == "فایل انتخاب‌شده خوانده نشد."
    )
    translated = persian_user_error("A note can have at most 50 tags.")
    assert "برچسب" in translated
    assert (
        persian_user_error("Map first name, last name, and mobile number columns.")
        == "ستون‌های نام، نام خانوادگی و شماره همراه را نگاشت کنید."
    )
    assert persian_duplicate_reason("phone") == "شماره"
    assert "Email" not in persian_user_error(
        "Email must contain one non-empty local and domain part."
    )
