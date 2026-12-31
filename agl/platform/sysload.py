"""CPU load and RAM in use for the Homeport view, from stdlib reads only: ctypes on Windows, /proc on Linux
and WSL. No new dependency, no extra process (contract section 7). macOS and anything else reads None.

A reading the OS does not give is None; the view turns it into "not reported". Nothing here guesses.
"""

import sys
import threading
import time

PROC_STAT = "/proc/stat"
PROC_MEMINFO = "/proc/meminfo"


def parse_proc_stat(text):
    """(idle, total) jiffies from the first line of /proc/stat. Idle counts iowait too."""
    fields = [int(part) for part in text.splitlines()[0].split()[1:]]
    idle = fields[3] + (fields[4] if len(fields) > 4 else 0)
    return idle, sum(fields)


def parse_meminfo(text):
    """(used, total) bytes from /proc/meminfo: MemTotal minus MemAvailable. None when either line is missing."""
    values = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            values[key] = int(parts[0]) * 1024
    if "MemTotal" not in values or "MemAvailable" not in values:
        return None
    return values["MemTotal"] - values["MemAvailable"], values["MemTotal"]


def cpu_percent(prev, cur):
    """Percent busy between two (idle, total) samples, or None when there is no earlier sample or no time passed."""
    if prev is None or cur is None or cur[1] <= prev[1]:
        return None
    share_idle = (cur[0] - prev[0]) / (cur[1] - prev[1])
    return round(100 * (1 - share_idle), 1)


def _win_cpu_times():
    import ctypes
    from ctypes import wintypes

    class FileTime(ctypes.Structure):
        _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]

    idle, kernel, user = FileTime(), FileTime(), FileTime()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return None

    def as_int(value):
        return (value.high << 32) | value.low

    # Kernel time already includes idle time, so busy = kernel + user - idle.
    return as_int(idle), as_int(kernel) + as_int(user)


def _win_memory():
    import ctypes
    from ctypes import wintypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD),
                    ("total_phys", ctypes.c_ulonglong), ("avail_phys", ctypes.c_ulonglong),
                    ("total_page", ctypes.c_ulonglong), ("avail_page", ctypes.c_ulonglong),
                    ("total_virtual", ctypes.c_ulonglong), ("avail_virtual", ctypes.c_ulonglong),
                    ("avail_extended", ctypes.c_ulonglong)]

    status = MemoryStatus()
    status.length = ctypes.sizeof(MemoryStatus)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return status.total_phys - status.avail_phys, status.total_phys


def _read_file(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def read_cpu_times():
    """(idle, total) counters from the OS now, or None when this OS or read gives none."""
    try:
        if sys.platform == "win32":
            return _win_cpu_times()
        if sys.platform.startswith("linux"):
            return parse_proc_stat(_read_file(PROC_STAT))
    except (OSError, ValueError, IndexError, AttributeError):
        return None
    return None


def read_memory():
    """(used, total) bytes now, or None when this OS or read gives none."""
    try:
        if sys.platform == "win32":
            return _win_memory()
        if sys.platform.startswith("linux"):
            return parse_meminfo(_read_file(PROC_MEMINFO))
    except (OSError, ValueError, AttributeError):
        return None
    return None


class Sampler:
    """Cached CPU and RAM readings. The reader runs at most once per ttl seconds, so extra tabs do not shrink the
    CPU window: the load is the busy share since the previous cached sample."""

    def __init__(self, read_cpu=read_cpu_times, read_mem=read_memory, clock=time.monotonic, ttl=1.0):
        self._read_cpu, self._read_mem, self._clock, self._ttl = read_cpu, read_mem, clock, ttl
        self._lock = threading.Lock()
        self._last_at = None
        self._prev_cpu = None
        self._current = {"cpu_pct": None, "ram_used": None, "ram_total": None}

    def sample(self):
        """{cpu_pct, ram_used, ram_total}: bytes for RAM, percent for CPU, None where not reported."""
        with self._lock:
            now = self._clock()
            if self._last_at is None or now - self._last_at >= self._ttl:
                self._current = self._take()
                self._last_at = now
            return dict(self._current)

    def _take(self):
        cpu_now = _safe(self._read_cpu)
        cpu = cpu_percent(self._prev_cpu, cpu_now)
        self._prev_cpu = cpu_now
        mem = _safe(self._read_mem)
        return {"cpu_pct": cpu, "ram_used": mem[0] if mem else None, "ram_total": mem[1] if mem else None}


def _safe(reader):
    try:
        return reader()
    except Exception:  # noqa: BLE001 - a missing counter reads "not reported", it must never break the page
        return None


SAMPLER = Sampler()
