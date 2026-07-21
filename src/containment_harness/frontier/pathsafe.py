"""Path confinement helper for generated test outputs under docs/85 correction F009.

This helper keeps generated test output inside an approved temporary root so the offline suite
cannot write outside its sandbox. It rejects absolute child paths and parent traversal, resolves
symlinks so a symlinked escape is caught, and verifies the resolved candidate remains under the
resolved root. It does not depend on the process working directory.
"""

from __future__ import annotations

import os


def confine_path(root: str, rel: str) -> str:
    """Resolve rel under root and return the confined absolute path, or raise on escape.

    A None or empty relative path, an absolute child path, or any resolved candidate outside the
    resolved root is rejected. Symlinks are resolved before the containment check.
    """
    if root is None or root == "":
        raise ValueError("output root must be a non-empty path")
    if rel is None or rel == "":
        raise ValueError("relative path must be non-empty")
    if os.path.isabs(rel):
        raise ValueError("child path must be relative, not absolute: %s" % rel)
    resolved_root = os.path.realpath(root)
    candidate = os.path.realpath(os.path.join(resolved_root, rel))
    if candidate != resolved_root and not candidate.startswith(resolved_root + os.sep):
        raise ValueError("path escapes the approved output root: %s" % rel)
    return candidate
