"""pip install for setup.bat and setup.sh: the hashed lock where it covers this computer."""
import platform
import subprocess  # noqa: TID251 - a setup script: it only runs pip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agl.core import deps_lock  # noqa: E402

args, note = deps_lock.install_args(str(ROOT), sys.version_info, sys.platform, platform.machine())
if note:
    print(note)  # noqa: T201
sys.exit(subprocess.call([sys.executable, "-m", "pip", "install", *args]))
