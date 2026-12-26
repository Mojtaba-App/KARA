"""Measure contact and note list/search timings on required dataset sizes."""

from __future__ import annotations

import json
import os
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from kara.application.contacts.service import ContactService
from kara.application.notes.service import NoteService
from kara.domain.contacts import ContactDraft
from kara.domain.notes import NoteDraft
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.contacts import ContactRepository
from kara.infrastructure.database.repositories.notes import NoteRepository
from kara.infrastructure.database.repositories.profiles import ProfileRepository

_CONTACT_SIZES = (1000, 10000, 50000)
_NOTE_SIZE = 1000
_RESULTS: dict[str, object] = {}


def _environment() -> dict[str, str]:
    return {
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python": sys.version.split()[0],
        "cpu_count": str(os.cpu_count() or 0),
        "recorded_at_utc": datetime.now(UTC).isoformat(),
    }


def _insert_contacts(sessions, profile_id: str, count: int) -> float:
    repository = ContactRepository()
    started = time.perf_counter()
    with sessions.begin() as session:
        for index in range(count):
            repository.create(
                session,
                profile_id,
                ContactDraft(
                    first_name=f"مخاطب{index}",
                    last_name="آزمایش",
                    mobile_number=f"0912{index:07d}"[-11:],
                    organization="سازمان نمونه" if index % 7 == 0 else "",
                ),
            )
            if index and index % 1000 == 0:
                session.flush()
    return time.perf_counter() - started


def _insert_notes(sessions, profile_id: str, count: int) -> float:
    repository = NoteRepository()
    started = time.perf_counter()
    with sessions.begin() as session:
        for index in range(count):
            repository.create(
                session,
                profile_id,
                NoteDraft(
                    title=f"یادداشت {index}",
                    body_html=f"<p>متن آزمایشی شماره {index} برای جست\u200cوجو</p>",
                ),
            )
            if index and index % 500 == 0:
                session.flush()
    return time.perf_counter() - started


def test_contact_and_note_dataset_benchmarks(tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "benchmark.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
        profile_id = profile.id
    contacts = ContactService(sessions)
    notes = NoteService(sessions)
    measurements: dict[str, object] = {"environment": _environment(), "contacts": {}, "notes": {}}
    inserted = 0
    for size in _CONTACT_SIZES:
        insert_seconds = _insert_contacts(sessions, profile_id, size - inserted)
        inserted = size
        count_started = time.perf_counter()
        counted = contacts.count(profile_id)
        count_seconds = time.perf_counter() - count_started
        list_started = time.perf_counter()
        page = contacts.list_contacts(profile_id, limit=50)
        list_seconds = time.perf_counter() - list_started
        search_started = time.perf_counter()
        matches = contacts.list_contacts(profile_id, query="مخاطب42", limit=50)
        search_seconds = time.perf_counter() - search_started
        measurements["contacts"][str(size)] = {
            "inserted_total": counted,
            "insert_batch_seconds": round(insert_seconds, 4),
            "count_seconds": round(count_seconds, 4),
            "list_page_seconds": round(list_seconds, 4),
            "search_seconds": round(search_seconds, 4),
            "page_size": len(page),
            "search_hits": len(matches),
        }
        assert counted == size
        assert len(page) == 50
    note_insert_seconds = _insert_notes(sessions, profile_id, _NOTE_SIZE)
    note_count_started = time.perf_counter()
    note_count = notes.count(profile_id)
    note_count_seconds = time.perf_counter() - note_count_started
    note_list_started = time.perf_counter()
    note_page = notes.list_notes(profile_id, limit=50)
    note_list_seconds = time.perf_counter() - note_list_started
    note_search_started = time.perf_counter()
    note_matches = notes.list_notes(profile_id, query="یادداشت 42", limit=50)
    note_search_seconds = time.perf_counter() - note_search_started
    measurements["notes"]["1000"] = {
        "inserted_total": note_count,
        "insert_seconds": round(note_insert_seconds, 4),
        "count_seconds": round(note_count_seconds, 4),
        "list_page_seconds": round(note_list_seconds, 4),
        "search_seconds": round(note_search_seconds, 4),
        "page_size": len(note_page),
        "search_hits": len(note_matches),
    }
    assert note_count == _NOTE_SIZE
    assert len(note_page) == 50
    report_path = tmp_path / "performance-results.json"
    report_path.write_text(json.dumps(measurements, ensure_ascii=False, indent=2), encoding="utf-8")
    engine.dispose()
    _RESULTS.clear()
    _RESULTS.update(measurements)
    print(json.dumps(measurements, ensure_ascii=False, indent=2))
