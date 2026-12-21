"""Zero-dependency unified-diff parser and patch applier (stdlib only)."""
from .patch import (  # noqa: F401
    PatchError,
    apply_patch,
    parse_patch,
    reverse_patch,
)

__version__ = "1.0.0"
