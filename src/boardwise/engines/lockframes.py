"""Pure coordinate conversion and proof for ``userLocks``.

This module does not place a part.  The production compilers own that.  It only
states the two frames a compiled page exposes and checks that a lock written in
one of them names the point it claims to name.
"""

from __future__ import annotations

from math import isfinite

from boardwise.core.layoutplan import LayoutPart
from boardwise.core.presentationspec import (
    LOCK_SCOPE_MODULE,
    LOCK_SCOPE_PAGE,
    UserLock,
)


TOL = 1e-6


class LockFrameError(ValueError):
    """A lock's stated scope and its coordinates describe different points."""


def _validate(part_id: str, scope: str, *values: float) -> None:
    if not isinstance(part_id, str) or not part_id.strip():
        raise LockFrameError("a lock needs a part id")
    if scope not in (LOCK_SCOPE_MODULE, LOCK_SCOPE_PAGE):
        raise LockFrameError(f"unknown lock scope {scope!r}")
    if not all(type(v) in (float, int) and isfinite(v) for v in values):
        raise LockFrameError(f"{part_id}: expected finite lock coordinates and rotation")


def lock_at_page_point(
    part_id: str,
    point: tuple[float, float],
    *,
    scope: str,
    frame_origin: tuple[float, float],
    rotation: float = 0.0,
) -> UserLock:
    """Write a lock for a point measured in the page frame."""
    _validate(part_id, scope, *point, *frame_origin, rotation)
    if scope == LOCK_SCOPE_PAGE:
        return UserLock(part_id, point[0], point[1], scope=scope)
    return UserLock(
        part_id,
        point[0] - frame_origin[0],
        point[1] - frame_origin[1],
        rotation,
        scope=scope,
    )


def locked_page_point(
    lock: UserLock, frame_origin: tuple[float, float]
) -> tuple[float, float]:
    """Read a lock in the page frame using its own scope."""
    _validate(lock.part_id, lock.scope, lock.x, lock.y, lock.rotation, *frame_origin)
    if lock.is_page:
        if lock.rotation != 0:
            raise LockFrameError("a page lock cannot specify rotation")
        return (lock.x, lock.y)
    return (lock.x + frame_origin[0], lock.y + frame_origin[1])


def check_lock_matches_part(lock: UserLock, part: LayoutPart, frame_origin: tuple[float, float]) -> None:
    """Refuse a lock whose scope interprets its coordinates at another point."""
    if lock.part_id != part.part_id:
        raise LockFrameError(f"lock for {lock.part_id!r} cannot prove {part.part_id!r}")
    _validate(part.part_id, lock.scope, part.x, part.y, part.rotation)
    actual = locked_page_point(lock, frame_origin)
    expected = (part.x, part.y)
    if abs(actual[0] - expected[0]) > TOL or abs(actual[1] - expected[1]) > TOL:
        name = "page" if lock.is_page else "module"
        raise LockFrameError(
            f"presentationSpec.userLocks[{lock.part_id}@{name}] reads as page "
            f"{actual}, not baseline page {expected}; frame origin is "
            f"{frame_origin}"
        )
    if not lock.is_page and abs(lock.rotation - part.rotation) > TOL:
        raise LockFrameError(
            f"presentationSpec.userLocks[{lock.part_id}@module] rotation "
            f"{lock.rotation} differs from baseline rotation {part.rotation}"
        )
