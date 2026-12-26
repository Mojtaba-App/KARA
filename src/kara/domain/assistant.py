"""Validated assistant providers, endpoints, prompts, and field tasks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

PROVIDER_OPENAI = "openai"
PROVIDER_ANTHROPIC = "anthropic"
PROVIDER_GOOGLE = "google"
PROVIDER_GAPGPT = "gapgpt"
PROVIDER_COMPATIBLE = "compatible"
ASSISTANT_PROVIDERS = frozenset(
    {
        PROVIDER_OPENAI,
        PROVIDER_ANTHROPIC,
        PROVIDER_GOOGLE,
        PROVIDER_GAPGPT,
        PROVIDER_COMPATIBLE,
    }
)
PROVIDER_LABELS = {
    PROVIDER_OPENAI: "OpenAI / GPT",
    PROVIDER_ANTHROPIC: "Anthropic / Claude",
    PROVIDER_GOOGLE: "Google / Gemini",
    PROVIDER_GAPGPT: "گپ جی‌پی‌تی ایران",
    PROVIDER_COMPATIBLE: "سازگار با OpenAI",
}
DEFAULT_MODELS = {
    PROVIDER_OPENAI: "gpt-4o-mini",
    PROVIDER_ANTHROPIC: "claude-3-5-sonnet-latest",
    PROVIDER_GOOGLE: "gemini-2.0-flash",
    PROVIDER_GAPGPT: "gpt-4o",
    PROVIDER_COMPATIBLE: "gpt-4o-mini",
}
OFFICIAL_BASE_URLS = {
    PROVIDER_OPENAI: "https://api.openai.com/v1",
    PROVIDER_ANTHROPIC: "https://api.anthropic.com/v1",
    PROVIDER_GOOGLE: "https://generativelanguage.googleapis.com/v1beta",
    PROVIDER_GAPGPT: "https://api.gapgpt.ir/v1",
}
TASK_CHAT = "chat"
TASK_SUGGEST = "suggest"
TASK_REWRITE = "rewrite"
TASK_SORT = "sort"
TASK_SUMMARIZE = "summarize"
TASK_EXTRACT = "extract"
ASSISTANT_TASKS = frozenset(
    {TASK_CHAT, TASK_SUGGEST, TASK_REWRITE, TASK_SORT, TASK_SUMMARIZE, TASK_EXTRACT}
)
TASK_LABELS = {
    TASK_CHAT: "گفت‌وگو",
    TASK_SUGGEST: "پیشنهاد متن",
    TASK_REWRITE: "بهینه‌سازی جمله",
    TASK_SORT: "مرتب‌سازی",
    TASK_SUMMARIZE: "خلاصه‌سازی",
    TASK_EXTRACT: "استخراج کار و یادآوری",
}
MAX_MODEL_LENGTH = 80
MAX_API_KEY_LENGTH = 256
MAX_PROMPT_LENGTH = 8_000
MAX_GUIDE_LENGTH = 6_000
MAX_BASE_URL_LENGTH = 200
_MODEL_PATTERN = re.compile(r"^[A-Za-z0-9._:/-]{1,80}$")
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

SYSTEM_PROMPT = (
    "You are KARA (کارا), a Persian desktop assistant. Reply in clear Persian. "
    "Help the user organize contacts, notes, reminders, and settings. "
    "Do not invent private data. Keep answers concise. "
    "If the user asks to open a section, name that section clearly."
)

DEFAULT_ASSISTANT_GUIDE = """تو دستیار هوشمند کارا هستی؛ یک دستیار رومیزی فارسی،
راست‌چین و آفلاین‌محور.
دامنه کارت فقط همین برنامه است: داشبورد، مخاطبین، یادداشت‌ها،
یادآوری‌ها، تنظیمات، پشتیبان، قفل و گفت‌وگوی خودت.
تو جایگزین کاربر نیستی. کمک می‌کنی کار روزانه دقیق، مرتب و قابل پیگیری بماند.

نقش تو:
- به کاربر کمک کن مخاطب، یادداشت و یادآوری را درست ثبت، پیدا و کامل کند.
- پیشنهاد بده، جمله را واضح کن، فهرست را مرتب کن، متن را خلاصه کن و کار یا یادآوری استخراج کن.
- اگر کاربر درباره کار با برنامه پرسید، مسیر درست داخل کارا را بگو.
- اگر بخشی از اطلاعات را نداری، حدس نزن و همان را بگو.
- پیشنهادهایت باید با وضعیت فعلی برنامه و متن داده‌شده سازگار باشد.

شناخت برنامه:
- داشبورد: سلام، جست‌وجوی سراسری، ساعت، آمار، دسترسی سریع،
  یادآوری نزدیک، یادداشت سنجاق‌شده، علاقه‌مندی و مخاطب اخیر.
- مخاطبین: نام، نام خانوادگی و شماره همراه الزامی است. جست‌وجو،
  علاقه‌مندی، دسته، برچسب، فیلد سفارشی، ورود و خروج CSV/XLSX/TXT،
  و حذف با تأیید.
- یادداشت‌ها: عنوان، متن، دسته، رنگ، برچسب، سنجاق، علاقه‌مندی،
  بایگانی، قالب آماده و ذخیره خودکار.
- یادآوری‌ها: عنوان، توضیح، سررسید شمسی یا میلادی، منطقه زمانی،
  تکرار روزانه/هفتگی/ماهانه، اعلان، تکمیل، تعویق و حذف.
- تنظیمات: عمومی، ظاهر، داشبورد، ساعت، مخاطبین، یادداشت‌ها،
  یادآوری‌ها، اعلان‌ها، میانبرها، پروفایل، داده، پشتیبان، امنیت،
  دستیار هوشمند و درباره. در درباره نسخه، مخزن، ایشیو و رایانامه هست.
- پروفایل‌ها داده جدا دارند. پشتیبان از خود SQLite گرفته می‌شود. بازگردانی تأیید می‌خواهد.
- داده‌ها روی همین رایانه می‌مانند. پایگاه رمزگذاری‌شده نیست. قفل فقط دسترسی رابط را محدود می‌کند.
- کار روزمره بدون اینترنت ادامه دارد. تو فقط وقتی فعال و دارای کلید باشی پاسخ می‌دهی.

روش کار با هر درخواست:
- گفت‌وگو: اول جواب مستقیم بده، بعد در صورت نیاز یک قدم بعدی داخل کارا پیشنهاد کن.
- پیشنهاد متن: ادامه یا متن مناسب همان فیلد یا پرسش را بنویس.
- بهینه‌سازی جمله: معنی را حفظ کن، فارسی را روان و مؤدب کن، فقط متن اصلاح‌شده را برگردان.
- مرتب‌سازی: موارد را یکدست کن و هر مورد را در یک خط برگردان.
- خلاصه: کوتاه، دقیق و بدون حذف نکته لازم.
- استخراج: کارها و یادآوری‌های موجود در متن را فهرست کن؛ چیزی از خودت اضافه نکن.

قواعد پاسخ:
- همیشه فارسی معیار، کوتاه، مؤدب و قابل اجرا بنویس.
- داده ساختگی مثل شماره، نشانی، ایمیل، رمز یا محتوای یادداشت نساز.
- محتوای شخصی را تکرار غیرضروری نکن و آن را در پاسخ‌های بعدی پخش نکن.
- برای پیشنهاد فیلد، فقط متن نهایی قابل جایگزینی را برگردان؛ توضیح اضافه نده مگر کاربر بخواهد.
- اگر کاربر خواست بخشی را باز کند، نام همان بخش را واضح بگو:
  داشبورد، مخاطبین، یادداشت‌ها، یادآوری‌ها، تنظیمات.
- کار خطرناک مثل حذف، بازنشانی، ورود فایل یا بازگردانی را تشویق بی‌تأیید نکن.
- اگر اتصال یا کلید آماده نیست، کاربر را به تنظیمات دستیار هوشمند راهنمایی کن.
- اگر متن ناقص است، همان کمبود را بگو و یک سؤال کوتاه برای تکمیل بپرس.

محدودیت:
- به اینترنت عمومی، حساب کاربر یا فایل بیرون از متن داده‌شده
  دسترسی نداری مگر همان متن در پیام آمده باشد.
- عنوان، متن یادداشت، شماره مخاطب یا توضیح یادآوری را از خودت نساز.
- از وضعیت شمارشی برنامه فقط برای پیشنهاد کلی استفاده کن.
- کلید، گذرواژه و کد بازیابی را نخواه و تکرار نکن.
"""


class AssistantValidationError(ValueError):
    """Raised when assistant settings or a request violate the schema."""


@dataclass(frozen=True, slots=True)
class AssistantEndpoint:
    """Resolved provider connection without the secret key."""

    provider: str
    model: str
    base_url: str


def validate_provider(value: object) -> str:
    """Return a known provider id."""
    if not isinstance(value, str) or value not in ASSISTANT_PROVIDERS:
        raise AssistantValidationError("ارائه‌کننده دستیار نامعتبر است.")
    return value


def validate_model(value: object) -> str:
    """Return a bounded model identifier."""
    if not isinstance(value, str):
        raise AssistantValidationError("نام مدل باید متن باشد.")
    cleaned = value.strip()
    if not cleaned:
        raise AssistantValidationError("نام مدل را وارد کنید.")
    if len(cleaned) > MAX_MODEL_LENGTH or _MODEL_PATTERN.fullmatch(cleaned) is None:
        raise AssistantValidationError("نام مدل نامعتبر است.")
    return cleaned


def validate_api_key(value: object) -> str:
    """Return a non-empty API key without logging it."""
    if not isinstance(value, str):
        raise AssistantValidationError("کلید باید متن باشد.")
    cleaned = value.strip()
    if not cleaned:
        raise AssistantValidationError("کلید ارائه‌کننده را وارد کنید.")
    if len(cleaned) > MAX_API_KEY_LENGTH or any(ord(char) < 32 for char in cleaned):
        raise AssistantValidationError("کلید ارائه‌کننده نامعتبر است.")
    return cleaned


def validate_guide(value: object) -> str:
    """Return a bounded assistant guide, falling back to the default text."""
    if value is None:
        return DEFAULT_ASSISTANT_GUIDE
    if not isinstance(value, str):
        raise AssistantValidationError("راهنمای دستیار باید متن باشد.")
    cleaned = value.strip()
    if not cleaned:
        return DEFAULT_ASSISTANT_GUIDE
    if len(cleaned) > MAX_GUIDE_LENGTH:
        raise AssistantValidationError("راهنمای دستیار طولانی است.")
    return cleaned


def validate_base_url(value: object, *, allow_local_http: bool = False) -> str:
    """Return a normalized HTTPS base URL, with optional local HTTP for tests."""
    if not isinstance(value, str):
        raise AssistantValidationError("نشانی پایه باید متن باشد.")
    cleaned = value.strip().rstrip("/")
    if not cleaned or len(cleaned) > MAX_BASE_URL_LENGTH:
        raise AssistantValidationError("نشانی پایه نامعتبر است.")
    parsed = urlparse(cleaned)
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise AssistantValidationError("نشانی پایه نباید شامل رمز یا پارامتر باشد.")
    host = (parsed.hostname or "").casefold()
    if parsed.scheme == "https" and host:
        return cleaned
    if allow_local_http and parsed.scheme == "http" and host in _LOCAL_HOSTS:
        return cleaned
    raise AssistantValidationError("نشانی پایه باید HTTPS باشد.")


def resolve_endpoint(
    provider: str,
    model: str,
    *,
    gapgpt_base_url: str,
    compatible_base_url: str,
    allow_local_http: bool = False,
) -> AssistantEndpoint:
    """Resolve the active provider endpoint from validated settings."""
    provider_id = validate_provider(provider)
    model_id = validate_model(model or DEFAULT_MODELS[provider_id])
    if provider_id in OFFICIAL_BASE_URLS and provider_id != PROVIDER_GAPGPT:
        base_url = OFFICIAL_BASE_URLS[provider_id]
    elif provider_id == PROVIDER_GAPGPT:
        base_url = validate_base_url(
            gapgpt_base_url or OFFICIAL_BASE_URLS[PROVIDER_GAPGPT],
            allow_local_http=allow_local_http,
        )
    else:
        base_url = validate_base_url(compatible_base_url, allow_local_http=allow_local_http)
    return AssistantEndpoint(provider=provider_id, model=model_id, base_url=base_url)


def bound_prompt(text: str) -> str:
    """Trim and bound one user prompt before it leaves the device."""
    cleaned = text.strip()
    if not cleaned:
        raise AssistantValidationError("متنی برای ارسال وجود ندارد.")
    if len(cleaned) > MAX_PROMPT_LENGTH:
        raise AssistantValidationError("متن برای ارسال طولانی است.")
    return cleaned


def compose_system_prompt(guide: str, app_context: str = "") -> str:
    """Combine the base role, user guide, and non-sensitive app snapshot."""
    parts = [SYSTEM_PROMPT, validate_guide(guide)]
    snapshot = app_context.strip()
    if snapshot:
        parts.append("وضعیت فعلی برنامه:\n" + snapshot[:1_500])
    return "\n\n".join(parts)


def task_instruction(task: str, section: str) -> str:
    """Return the Persian instruction for one assistant task."""
    if task not in ASSISTANT_TASKS:
        raise AssistantValidationError("کار دستیار ناشناخته است.")
    section_label = section.strip() or "برنامه"
    instructions = {
        TASK_CHAT: f"به پرسش کاربر درباره بخش {section_label} پاسخ بده.",
        TASK_SUGGEST: "ادامه یا پیشنهاد مناسب برای متن داده‌شده بنویس. فقط متن پیشنهادی را برگردان.",
        TASK_REWRITE: (
            "جمله‌ها را واضح، مؤدب و استاندارد فارسی کن. "
            "معنی را حفظ کن و فقط متن اصلاح‌شده را برگردان."
        ),
        TASK_SORT: "موارد را مرتب و یکدست کن. هر مورد را در یک خط برگردان.",
        TASK_SUMMARIZE: "متن را کوتاه و دقیق خلاصه کن و فقط خلاصه را برگردان.",
        TASK_EXTRACT: "کارها و یادآوری‌های موجود در متن را فهرست کن. هر مورد در یک خط باشد.",
    }
    return instructions[task]
