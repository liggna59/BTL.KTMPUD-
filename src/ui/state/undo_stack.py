"""UI state re-export and CartHistory wrapper over 50-step UndoRedoStack."""

from __future__ import annotations

from src.core.models import CartState
from src.core.undo_stack import UndoRedoStack


class CartHistory:
    """Manages immutable ``CartState`` snapshots for Ctrl+Z / Ctrl+Y up to 50 steps."""

    def __init__(self, initial: CartState | None = None) -> None:
        self._stack = UndoRedoStack[CartState](initial or CartState(), max_steps=50)

    @property
    def current(self) -> CartState:
        """Return current immutable CartState."""
        return self._stack.current

    @property
    def can_undo(self) -> bool:
        """Return True when at least one previous state exists."""
        return self._stack.can_undo

    @property
    def can_redo(self) -> bool:
        """Return True when at least one undone state can be restored."""
        return self._stack.can_redo

    @property
    def undo_count(self) -> int:
        """Number of stored undo snapshots (<= 50)."""
        return self._stack.undo_count

    def apply(self, new_state: CartState) -> CartState:
        """Record ``new_state`` if changed from current; no-op when identical."""
        if new_state == self._stack.current:
            return self._stack.current
        return self._stack.push(new_state)

    def undo(self) -> CartState:
        """Undo to previous CartState."""
        return self._stack.undo()

    def redo(self) -> CartState:
        """Redo most recently undone CartState."""
        return self._stack.redo()

    def reset(self, state: CartState | None = None) -> CartState:
        """Clear history and reset to empty or given CartState."""
        return self._stack.reset(state or CartState())


__all__ = ["CartHistory", "CartState", "UndoRedoStack"]
