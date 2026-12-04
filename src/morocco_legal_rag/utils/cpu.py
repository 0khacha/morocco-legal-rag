"""Physical CPU core count, without extra dependencies."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path


def physical_cores() -> int:
    """Number of physical CPU cores (not SMT threads); falls back to the logical count."""
    try:
        if sys.platform == "win32":
            count = _windows_cores()
        elif sys.platform == "darwin":  # pragma: no cover - macOS only
            out = subprocess.run(
                ["/usr/sbin/sysctl", "-n", "hw.physicalcpu"],
                capture_output=True,
                text=True,
                check=True,
            )
            count = int(out.stdout.strip())
        else:
            count = _linux_cores()
    except (OSError, ValueError, subprocess.SubprocessError):  # pragma: no cover
        count = 0
    return count or os.cpu_count() or 1


def _linux_cores(root: Path = Path("/sys/devices/system/cpu")) -> int:
    """Distinct (package, core) pairs in sysfs; 0 if unavailable."""
    cores = set()
    for topology in root.glob("cpu[0-9]*/topology"):
        package = (topology / "physical_package_id").read_text().strip()
        core = (topology / "core_id").read_text().strip()
        cores.add((package, core))
    return len(cores)


def _windows_cores() -> int:  # pragma: no cover - Windows only
    if sys.platform != "win32":  # also tells mypy the rest is Windows-only (ctypes.WinDLL)
        raise OSError("Windows only")
    from ctypes import wintypes

    class _Info(ctypes.Structure):
        _fields_ = [
            ("ProcessorMask", ctypes.c_size_t),
            ("Relationship", ctypes.c_int),
            ("Reserved", ctypes.c_ulonglong * 2),
        ]

    kernel32 = ctypes.WinDLL("kernel32")
    length = wintypes.DWORD(0)
    kernel32.GetLogicalProcessorInformation(None, ctypes.byref(length))
    count = length.value // ctypes.sizeof(_Info)
    buffer = (_Info * count)()
    if not kernel32.GetLogicalProcessorInformation(buffer, ctypes.byref(length)):
        return 0
    relation_processor_core = 0
    return sum(1 for info in buffer if info.Relationship == relation_processor_core)
