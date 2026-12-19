"""
Telling units apart by name when one code stands for two units: a department may use "DIIT 0275"
for Desktop Applications Development and for Computerized Accounting. The Timetable Generator
publishes both, and a student syncing from the portal gets the one whose name matches theirs.
Same test as the Generator and Smart Attendance use.
"""

from __future__ import annotations

import re

_SKIP = {"and", "the"}


def _words(name: str) -> set[str]:
    words = (w[:-1] if w.endswith("s") else w for w in re.split(r"[^a-z]+", (name or "").lower()))
    return {w for w in words if len(w) > 2 and w not in _SKIP}


def compact(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def says_nothing(name: str, code: str) -> bool:
    """A unit named only by its code (as a timetable upload leaves one), or not named at all."""
    return not _words(name) or compact(name) == compact(code)


def same_name(a: str, b: str) -> bool:
    """'System analysis and design' is 'Systems Analysis and Design'; 'Computer Graphics' isn't 'E-Commerce'."""
    x, y = _words(a), _words(b)
    if not x or not y:
        return True
    return len(x & y) / min(len(x), len(y)) >= 0.6


_SMALL = {"and", "the", "of", "in", "to", "for", "on", "with", "a", "an"}


def _tag(name: str) -> str:
    """'Computerized Accounting' -> 'CA'; 'Desktop Applications Development' -> 'DAD'."""
    words = [w for w in re.split(r"[^A-Za-z]+", name or "") if w and w.lower() not in _SMALL]
    return "".join(w[0] for w in words).upper()[:4] or compact(name)[:4]


def class_unit_code(unit) -> str:
    """
    A unit's code as Smart Attendance knows the class: the plain code, except for a second unit
    with the same code (another name), which gets a short tag from its name: "DIIT 0275 (CA)". The
    oldest unit with the code keeps the plain code, so the classes Smart Attendance already has
    stay as they are. Attendance keeps each class by this code (at most 32 characters there).
    """
    from apps.units.models import Unit

    letters = re.sub(r"\d.*$", "", compact(unit.code))[:4] or compact(unit.code)
    same = [u for u in Unit.objects.filter(code__icontains=letters).only("id", "code", "name") if compact(u.code) == compact(unit.code)]
    if len(same) < 2 or min(u.pk for u in same) == unit.pk:
        return unit.code
    others = {_tag(u.name) for u in same if u.pk != unit.pk}
    tag = _tag(unit.name)
    if tag in others:
        tag = compact(unit.name)[:6] or str(unit.pk)
    return f"{unit.code} ({tag})"
