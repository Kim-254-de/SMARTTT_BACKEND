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
