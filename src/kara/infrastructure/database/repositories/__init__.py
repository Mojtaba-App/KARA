"""Profile-aware persistence repositories."""

from kara.infrastructure.database.repositories.activity import ActivityRepository
from kara.infrastructure.database.repositories.contacts import ContactRepository
from kara.infrastructure.database.repositories.notes import NoteRepository
from kara.infrastructure.database.repositories.preferences import PreferenceRepository
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.database.repositories.reminders import ReminderRepository

__all__ = [
    "ActivityRepository",
    "ContactRepository",
    "NoteRepository",
    "PreferenceRepository",
    "ProfileRepository",
    "ReminderRepository",
]
