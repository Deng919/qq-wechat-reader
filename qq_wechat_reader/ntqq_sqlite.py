"""SQLite pending-byte compatibility for NTQQ's 1024-byte private header.

NTQQ stores SQLite content from file offset 1024.  Its SQLite lock page is at
the physical 1 GiB boundary, which lands on logical page 262144 rather than
standard SQLite's page 262145.  The engine's integrity check uses the standard
page and false-positives on files larger than 1 GiB ("2nd reference to page
262145", "Page 262144: never used", wrong index counts).  Setting SQLite's
process-global SQLITE_TESTCTRL_PENDING_BYTE to 0x40000000 - 1024 for the
duration of an NTQQ decrypted-database open restores the writer's page rule.
"""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from pathlib import Path
import sys

DEFAULT_PENDING_BYTE = 0x40000000
NTQQ_PENDING_BYTE = DEFAULT_PENDING_BYTE - 1024
_SQLITE_TESTCTRL_PENDING_BYTE = 11
_library = None


def _sqlite_library():
    global _library
    if _library is not None:
        return _library
    candidates = []
    try:
        import _sqlite3
        here = Path(_sqlite3.__file__).resolve()
        candidates += [here.parent / "sqlite3.dll",
                       here.parent.parent / "Library" / "bin" / "sqlite3.dll",
                       here.parent.parent / "DLLs" / "sqlite3.dll"]
    except (ImportError, OSError, AttributeError):
        pass
    candidates += [Path(sys.base_prefix) / "Library" / "bin" / "sqlite3.dll",
                   Path(sys.base_prefix) / "DLLs" / "sqlite3.dll"]
    for candidate in candidates:
        if candidate.is_file():
            library = ctypes.CDLL(str(candidate))
            break
    else:
        raise OSError("sqlite3 shared library not found")
    library.sqlite3_test_control.argtypes = [ctypes.c_int, ctypes.c_void_p]
    library.sqlite3_test_control.restype = ctypes.c_int
    _library = library
    return library


def _set_pending_byte(value: int) -> int:
    return _sqlite_library().sqlite3_test_control(
        _SQLITE_TESTCTRL_PENDING_BYTE, ctypes.c_void_p(value)) & 0xFFFFFFFF


@contextmanager
def ntqq_pending_byte():
    """Temporarily let this process's SQLite read NTQQ-layout databases > 1 GiB."""
    if sys.platform != "win32":
        yield
        return
    previous = _set_pending_byte(NTQQ_PENDING_BYTE)
    try:
        yield
    finally:
        _set_pending_byte(previous)
