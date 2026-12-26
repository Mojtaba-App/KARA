"""Map domain validation text to Persian user-facing messages."""

from __future__ import annotations

_EXACT = {
    "First name cannot be empty.": "نام را وارد کنید.",
    "Last name cannot be empty.": "نام خانوادگی را وارد کنید.",
    "Mobile number cannot be empty.": "شماره همراه را وارد کنید.",
    "Email must contain one non-empty local and domain part.": (
        "رایانامه باید یک بخش نام و یک دامنه معتبر داشته باشد."
    ),
    "Category id must be positive.": "دسته‌بندی انتخاب‌شده معتبر نیست.",
    "Unsupported custom field value kind.": "نوع فیلد سفارشی پشتیبانی نمی‌شود.",
    "Color must use the #RRGGBB format.": "رنگ باید به شکل ‎#RRGGBB باشد.",
    "Unsupported template kind.": "نوع قالب پشتیبانی نمی‌شود.",
    "Built-in templates cannot be edited.": "قالب‌های پیش‌فرض قابل ویرایش نیستند.",
    "Built-in templates cannot be deleted.": "قالب‌های پیش‌فرض حذف نمی‌شوند.",
    "User templates must use the user kind.": "قالب کاربر باید از نوع کاربر باشد.",
    "Unsupported recurrence schema version.": "نسخه قاعده تکرار پشتیبانی نمی‌شود.",
    "Unsupported recurrence frequency.": "تناوب تکرار پشتیبانی نمی‌شود.",
    "Recurrence interval must be a positive integer.": "فاصله تکرار باید عدد صحیح مثبت باشد.",
    "Recurrence interval is outside the supported range.": "فاصله تکرار خارج از محدوده مجاز است.",
    "A non-repeating reminder must use interval 1.": "یادآوری بدون تکرار باید فاصله ۱ داشته باشد.",
    "Monthly anchor day must be between 1 and 31.": "روز ماهانه باید بین ۱ و ۳۱ باشد.",
    "Weekly anchor weekday must be between 0 and 6.": "روز هفته باید بین ۰ و ۶ باشد.",
    "Recurrence data is not valid JSON.": "داده تکرار معتبر نیست.",
    "Recurrence data must be a JSON object.": "داده تکرار باید یک شیء باشد.",
    "Recurrence numeric fields must be integers.": "مقادیر عددی تکرار باید عدد صحیح باشند.",
    "Monthly anchor day must be an integer.": "روز ماهانه باید عدد صحیح باشد.",
    "Weekly anchor weekday must be an integer.": "روز هفته باید عدد صحیح باشد.",
    "Calendar must be Persian or Gregorian.": "تقویم باید شمسی یا میلادی باشد.",
    "Due date components must be integers.": "اجزای تاریخ سررسید باید عدد صحیح باشند.",
    "Due time components must be integers.": "اجزای ساعت سررسید باید عدد صحیح باشند.",
    "Due time must be a valid 24-hour clock value.": (
        "ساعت سررسید باید یک زمان ۲۴ ساعته معتبر باشد."
    ),
    "A local due date and time are required.": "تاریخ و ساعت سررسید لازم است.",
    "A validated recurrence rule is required.": "قاعده تکرار معتبر لازم است.",
    "Notification preference must be a boolean.": "تنظیم اعلان نامعتبر است.",
    "Due date is not a valid calendar date.": "تاریخ سررسید معتبر نیست.",
    "Local time could not be resolved across a DST gap.": (
        "این ساعت به‌خاطر تغییر ساعت رسمی وجود ندارد."
    ),
    "A non-repeating reminder has no next occurrence.": "یادآوری بدون تکرار رخداد بعدی ندارد.",
    "The next recurrence could not be computed.": "رخداد بعدی قابل محاسبه نیست.",
    "Timezone identifier is missing or too long.": "شناسه منطقه زمانی نامعتبر است.",
    "Timezone identifier cannot contain whitespace.": "شناسه منطقه زمانی نباید فاصله داشته باشد.",
    "Dashboard layout order must list each widget once.": "ترتیب ابزارهای داشبورد نامعتبر است.",
    "Dashboard layout must show at least one known widget.": (
        "حداقل یک ابزار داشبورد باید نمایش داده شود."
    ),
    "Dashboard layout cannot repeat visible widgets.": "ابزارهای داشبورد نباید تکراری باشند.",
    "Year must be an integer.": "سال باید عدد صحیح باشد.",
    "Month must be an integer.": "ماه باید عدد صحیح باشد.",
    "Day must be an integer.": "روز باید عدد صحیح باشد.",
    "Hour must be an integer.": "ساعت باید عدد صحیح باشد.",
    "Minute must be an integer.": "دقیقه باید عدد صحیح باشد.",
    "The selected file could not be previewed safely.": (
        "پیش‌نمایش فایل انتخاب‌شده به‌صورت ایمن ممکن نشد."
    ),
    "Contact rows could not be analyzed safely.": "تحلیل ردیف‌های مخاطب به‌صورت ایمن ممکن نشد.",
    "The import failed; no partial records were saved.": (
        "ورود انجام نشد و هیچ رکورد ناقصی ذخیره نشد."
    ),
    "The export failed; the destination was not replaced.": (
        "خروجی انجام نشد و فایل مقصد جایگزین نشد."
    ),
    "The selected file could not be read.": "فایل انتخاب‌شده خوانده نشد.",
    "The selected file exceeds the 32 MiB import limit.": (
        "حجم فایل انتخاب‌شده از سقف ۳۲ مگابایت بیشتر است."
    ),
    "The selected file exceeds the 100,000-row import limit.": (
        "تعداد ردیف‌های فایل از سقف ۱۰۰٬۰۰۰ بیشتر است."
    ),
    "The selected file exceeds the 128-column import limit.": (
        "تعداد ستون‌های فایل از سقف ۱۲۸ بیشتر است."
    ),
    "The delimited text file is malformed.": "ساختار فایل متنی جداشده نامعتبر است.",
    "The workbook contains too many internal components.": (
        "کارپوشه اجزای داخلی بیش از حد مجاز دارد."
    ),
    "The workbook expands beyond the 128 MiB safety limit.": (
        "کارپوشه پس از بازگشایی از سقف ایمنی ۱۲۸ مگابایت بیشتر می‌شود."
    ),
    "The selected file is not a valid XLSX workbook.": "فایل انتخاب‌شده کارپوشه معتبر XLSX نیست.",
    "The workbook has an unsafe compression ratio.": "نسبت فشرده‌سازی کارپوشه ناامن است.",
    "The selected XLSX file is invalid or damaged.": "فایل XLSX نامعتبر یا آسیب‌دیده است.",
    "The workbook does not contain a worksheet.": "کارپوشه هیچ برگه‌ای ندارد.",
    "The workbook exceeds the 100,000-row import limit.": (
        "تعداد ردیف‌های کارپوشه از سقف ۱۰۰٬۰۰۰ بیشتر است."
    ),
    "The workbook exceeds the 128-column import limit.": (
        "تعداد ستون‌های کارپوشه از سقف ۱۲۸ بیشتر است."
    ),
    "The workbook could not be parsed safely.": "کارپوشه به‌صورت ایمن خوانده نشد.",
    "Supported import formats are CSV, XLSX, and delimited TXT.": (
        "قالب‌های ورود پشتیبانی‌شده CSV، XLSX و TXT جداشده هستند."
    ),
    "The selected path is not a regular file.": "مسیر انتخاب‌شده یک فایل معمولی نیست.",
    "The selected file could not be accessed.": "دسترسی به فایل انتخاب‌شده ممکن نشد.",
    "The selected file does not contain any non-empty rows.": (
        "فایل انتخاب‌شده هیچ ردیف غیرخالی ندارد."
    ),
    "A cell exceeds the 50,000-character safety limit.": (
        "یک سلول از سقف ایمنی ۵۰٬۰۰۰ نویسه بیشتر است."
    ),
    "The file contains unsupported control characters.": "فایل نویسه کنترلی پشتیبانی‌نشده دارد.",
    "Text encoding is not supported or the file is malformed.": (
        "کدگذاری متن پشتیبانی نمی‌شود یا فایل آسیب دیده است."
    ),
    "An XLSX cell exceeds Excel's 32,767-character limit.": (
        "یک سلول از سقف ۳۲٬۷۶۷ نویسه اکسل بیشتر است."
    ),
    "Choose at least one column to export.": "حداقل یک ستون برای خروجی انتخاب کنید.",
    "The destination extension does not match the selected format.": (
        "پسوند فایل مقصد با قالب انتخاب‌شده یکی نیست."
    ),
    "The destination folder does not exist.": "پوشه مقصد وجود ندارد.",
    "Export cancelled; the destination was not replaced.": (
        "خروجی لغو شد و فایل مقصد جایگزین نشد."
    ),
    "An export row does not match the chosen columns.": (
        "یک ردیف خروجی با ستون‌های انتخاب‌شده هم‌خوان نیست."
    ),
    "The mapping contains an unsupported contact field.": "نگاشت شامل فیلد پشتیبانی‌نشده است.",
    "Each contact field can be mapped from only one source column.": (
        "هر فیلد مخاطب فقط از یک ستون مبدأ نگاشت می‌شود."
    ),
    "Map first name, last name, and mobile number columns.": (
        "ستون‌های نام، نام خانوادگی و شماره همراه را نگاشت کنید."
    ),
    "The mapping references a source column that does not exist.": (
        "نگاشت به ستونی اشاره می‌کند که وجود ندارد."
    ),
    "The row contains more values than the header.": "این ردیف مقدار بیشتری از سرستون دارد.",
    "Category exceeds 100 characters.": "دسته‌بندی از ۱۰۰ نویسه بیشتر است.",
    "A tag exceeds 100 characters.": "برچسب از ۱۰۰ نویسه بیشتر است.",
    "Import analysis cancelled before any data was changed.": (
        "تحلیل ورود پیش از هر تغییری لغو شد."
    ),
    "Import cancelled before commit; no records were saved.": (
        "ورود پیش از ثبت لغو شد و هیچ رکوردی ذخیره نشد."
    ),
    "Choose an action for every duplicate row first.": (
        "برای هر ردیف تکراری ابتدا یک اقدام انتخاب کنید."
    ),
    "Choose one or more supported contact export columns.": (
        "یک یا چند ستون پشتیبانی‌شده برای خروجی انتخاب کنید."
    ),
    "A contact export column can be selected only once.": (
        "هر ستون خروجی مخاطب فقط یک بار انتخاب می‌شود."
    ),
    "Select at least one contact for selected-contact export.": (
        "برای خروجی مخاطبین انتخاب‌شده حداقل یک مخاطب برگزینید."
    ),
}


def persian_duplicate_reason(reason: str) -> str:
    """Return a Persian label for one duplicate-match reason code."""
    return _DUPLICATE_REASONS.get(reason, reason)


_DUPLICATE_REASONS = {
    "phone": "شماره",
    "email": "رایانامه",
    "name_organization": "نام و سازمان",
}

_FIELD_NAMES = {
    "First name": "نام",
    "Last name": "نام خانوادگی",
    "Mobile number": "شماره همراه",
    "Landline number": "تلفن ثابت",
    "Extension": "داخلی",
    "Organization": "سازمان",
    "Department": "واحد",
    "Job title": "عنوان شغلی",
    "Email": "رایانامه",
    "Address": "نشانی",
    "Description": "توضیح",
    "Title": "عنوان",
}


def persian_user_error(error: BaseException | str) -> str:
    """Return a Persian message when a known English validation string is shown."""
    text = str(error).strip()
    mapped = _EXACT.get(text)
    if mapped is not None:
        return mapped
    if text.endswith(" cannot be empty."):
        field = text[: -len(" cannot be empty.")]
        return f"{_FIELD_NAMES.get(field, field)} نمی‌تواند خالی باشد."
    if " exceeds " in text and text.endswith(" characters."):
        field, _, rest = text.partition(" exceeds ")
        maximum = rest[: -len(" characters.")]
        label = _FIELD_NAMES.get(field, field)
        if field == "Note body":
            label = "متن یادداشت"
        elif field == "Note text":
            label = "متن یادداشت"
        elif field == "Tag":
            label = "برچسب"
        return f"{label} از {maximum} نویسه بیشتر است."
    if text.startswith("A note can have at most ") and text.endswith(" tags."):
        return "یک یادداشت حداکثر ۵۰ برچسب می‌تواند داشته باشد."
    if text.startswith("Tag exceeds "):
        return "برچسب از حد مجاز طولانی‌تر است."
    return text
