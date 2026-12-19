"""Global pytest configuration ensuring Qt runs safely in headless offscreen mode."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
