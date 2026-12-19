"""Bounded Undo/Redo stack (max 50 steps) for immutable POS states."""

from __future__ import annotations

from collections import deque
from typing import Generic, TypeVar

T = TypeVar("T")


class UndoRedoStack(Generic[T]):
    """Generic bounded Undo/Redo manager supporting up to 50 immutable snapshots."""

    def __init__(self, initial_state: T, max_steps: int = 50) -> None:
        if max_steps <= 0:
            raise ValueError("max_steps must be positive")
        self._max_steps = max_steps
        self._current: T = initial_state
        self._undo_stack: deque[T] = deque(maxlen=max_steps)
        self._redo_stack: deque[T] = deque(maxlen=max_steps)

    @property
    def max_steps(self) -> int:
        """Maximum retained undo history length."""
        return self._max_steps

    @property
    def current(self) -> T:
        """Current active state."""
        return self._current

    @property
    def can_undo(self) -> bool:
        """Return True if at least one previous snapshot exists."""
        return len(self._undo_stack) > 0

    @property
    def can_redo(self) -> bool:
        """Return True if at least one undone snapshot can be restored."""
        return len(self._redo_stack) > 0

    @property
    def undo_count(self) -> int:
        """Number of available undo steps."""
        return len(self._undo_stack)

    @property
    def redo_count(self) -> int:
        """Number of available redo steps."""
        return len(self._redo_stack)

    def push(self, next_state: T) -> T:
        """Record a state transition and clear redo history."""
        self._undo_stack.append(self._current)
        self._current = next_state
        self._redo_stack.clear()
        assert len(self._undo_stack) <= self._max_steps
        return self._current

    def undo(self) -> T:
        """Revert to the most recent snapshot if available."""
        if not self._undo_stack:
            return self._current
        self._redo_stack.append(self._current)
        self._current = self._undo_stack.pop()
        assert len(self._redo_stack) <= self._max_steps
        return self._current

    def redo(self) -> T:
        """Re-apply the most recently undone snapshot if available."""
        if not self._redo_stack:
            return self._current
        self._undo_stack.append(self._current)
        self._current = self._redo_stack.pop()
        assert len(self._undo_stack) <= self._max_steps
        return self._current

    def reset(self, new_initial_state: T) -> T:
        """Clear both undo and redo stacks with a fresh initial state."""
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._current = new_initial_state
        return self._current
