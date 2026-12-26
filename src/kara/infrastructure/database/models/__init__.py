"""SQLAlchemy model metadata used by Alembic."""

from kara.infrastructure.database.models.activity import ActivityLog
from kara.infrastructure.database.models.application_metadata import ApplicationMetadata
from kara.infrastructure.database.models.backup import BackupHistory
from kara.infrastructure.database.models.base import Base
from kara.infrastructure.database.models.contact import (
    Contact,
    ContactCategory,
    ContactCustomField,
    ContactTag,
    ContactTagRelation,
)
from kara.infrastructure.database.models.note import (
    Note,
    NoteCategory,
    NoteRecovery,
    NoteTag,
    NoteTagRelation,
    NoteTemplate,
)
from kara.infrastructure.database.models.preference import DashboardLayoutRecord, UserPreference
from kara.infrastructure.database.models.profile import Profile
from kara.infrastructure.database.models.reminder import Reminder
from kara.infrastructure.database.models.security import AppLock

__all__ = [
    "ActivityLog",
    "AppLock",
    "ApplicationMetadata",
    "BackupHistory",
    "Base",
    "Contact",
    "ContactCategory",
    "ContactCustomField",
    "ContactTag",
    "ContactTagRelation",
    "DashboardLayoutRecord",
    "Note",
    "NoteCategory",
    "NoteRecovery",
    "NoteTag",
    "NoteTagRelation",
    "NoteTemplate",
    "Profile",
    "Reminder",
    "UserPreference",
]
