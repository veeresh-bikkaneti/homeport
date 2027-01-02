"""Which file pip installs from. requirements.lock pins and hashes everything; see scripts/make_lock.py."""

import os

FIRST, LAST = (3, 12), (3, 14)  # the Pythons the lock was made for


def install_args(project_dir, version, system, machine):
    """(arguments after `pip install`, a note to show or None)."""
    lock = os.path.join(project_dir, "requirements.lock")
    intel_mac = system == "darwin" and machine == "x86_64"  # cryptography ships no wheel for it
    if os.path.exists(lock) and FIRST <= tuple(version[:2]) <= LAST and not intel_mac:
        return ["--require-hashes", "-r", lock], None
    return (["-r", os.path.join(project_dir, "requirements.txt")],
            "  Installing without hash checks: requirements.lock does not cover this computer.")
