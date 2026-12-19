"""
Sync a student's registered units into the StudentUnit table.

Called after scraping or after manual unit entry.
Credentials are never persisted — only unit codes/names are saved.
"""
from __future__ import annotations

import re
from django.db import transaction

from apps.timetable.models import AcademicTerm, TimetableSlot, Unit
from apps.units.naming import says_nothing, same_name
from .models import StudentUnit


def _current_term() -> AcademicTerm | None:
    return AcademicTerm.objects.filter(is_current=True).first()


def _normalise_code(raw: str) -> str:
    """'COSC328' and 'COSC 328' both become 'COSC328' for matching."""
    return re.sub(r"\s+", "", raw.upper())


def _strip_group_suffix(code: str) -> str:
    """
    Remove a trailing group label that the PDF parser may have left on a
    unit code before the DB was fixed.  Handles codes like:
        "MATH124GRK"  → "MATH124"
        "PHIL210GRX"  → "PHIL210"
        "COSC160"     → "COSC160"  (no change)
    """
    return re.sub(r"GR[A-Z0-9]$", "", code)


def _candidates(raw_code: str) -> list[Unit]:
    """Every unit with this code, however it's spaced; else, codes saved with a group label stuck on."""
    clean = _normalise_code(raw_code)
    found = [u for u in Unit.objects.filter(code__icontains=re.sub(r"\d.*$", "", clean)[:4] or clean) if _normalise_code(u.code) == clean]
    if not found:
        stripped = _strip_group_suffix(clean)
        if stripped != clean:
            found = [u for u in Unit.objects.filter(code__icontains=stripped[:4]) if _normalise_code(_strip_group_suffix(u.code)) == stripped]
    return found


def _unit_for(raw_code: str, raw_name: str, term: AcademicTerm) -> Unit | None:
    """
    The unit a student registered for. One code can stand for two units ("DIIT 0275" for Desktop
    Applications Development and for Computerized Accounting): then the portal's unit name picks
    the one, so the student sees their own classes only. A code with one unit is that unit, however
    its name is spelt. Among several that fit, the one timetabled this term.
    """
    candidates = _candidates(raw_code)
    if len(candidates) <= 1:
        return candidates[0] if candidates else None
    if raw_name.strip():
        named = [u for u in candidates if not says_nothing(u.name, u.code) and same_name(u.name, raw_name)]
        if named:
            candidates = named
    timetabled = set(
        TimetableSlot.objects.filter(term=term, unit__in=candidates).values_list("unit_id", flat=True).distinct()
    )
    return next((u for u in candidates if u.pk in timetabled), candidates[0])


@transaction.atomic
def sync_units_for_student(user, unit_list: list[dict]) -> dict:
    """
    unit_list: [{"unit_code": "COSC 328", "unit_name": "MOBILE APPS..."}, ...]

    Matches each unit code to an existing Unit in the DB.
    Units that don't exist yet in the DB are skipped (not auto-created)
    — the admin must have uploaded the master timetable first.

    Returns a summary dict.
    """
    term = _current_term()
    if not term:
        raise ValueError(
            "No current academic term is set. Ask the admin to mark a term as current."
        )

    matched = []
    unmatched = []

    for entry in unit_list:
        raw_code = str(entry.get("unit_code") or "").strip()
        if not raw_code:
            continue
        unit = _unit_for(raw_code, str(entry.get("unit_name") or ""), term)

        if unit:
            matched.append(unit)
        else:
            unmatched.append(raw_code)

    # ── Replace this term's enrollments with the fresh list ───────────────────
    existing_ids = set(
        StudentUnit.objects.filter(user=user, term=term).values_list("unit_id", flat=True)
    )
    new_ids = {u.id for u in matched}

    # Remove units no longer registered
    StudentUnit.objects.filter(user=user, term=term).exclude(unit_id__in=new_ids).delete()

    # Add newly registered units
    for unit in matched:
        StudentUnit.objects.get_or_create(user=user, unit=unit, term=term)

    return {
        "term": str(term),
        "synced": [u.code for u in matched],
        "not_found_in_master": unmatched,
        "total_synced": len(matched),
    }
