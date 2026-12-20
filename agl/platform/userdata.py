"""Where this tool keeps its own small files (the fail ledger, the Hugging Face cache) on the user's machine.

One place, one override: HOMEPORT_HOME wins, then ANTIGRAVITY_LOCAL_HOME (the name before the
rename, still honored). Else ~/.homeport, unless ~/.antigravity-local already exists from an
install made before the rename, in which case that folder keeps being used so nothing is orphaned.
Callers pass `home=` or `env=` so tests never touch the real one. The folder is not created here;
writers make it on first use.
"""
import os
import sys
from pathlib import Path


def data_dir(home=None, env=None):
    use_registry = env is None and home is None
    env = os.environ if env is None else env
    for key in ("HOMEPORT_HOME", "ANTIGRAVITY_LOCAL_HOME"):
        custom = (env.get(key) or "").strip()
        if custom:
            return Path(custom)
    if use_registry and sys.platform == "win32":
        for key in ("HOMEPORT_HOME", "ANTIGRAVITY_LOCAL_HOME"):
            exists, custom = get_user_env(key)
            if exists and (custom or "").strip():
                return Path(custom.strip())
    base = Path(home or os.path.expanduser("~"))
    old = base / ".antigravity-local"
    return old if old.is_dir() else base / ".homeport"


def _broadcast_env_change():
    """Notify running Explorer/new terminals that HKCU\\Environment changed. Never raises."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd_broadcast = 0xFFFF
        wm_settingchange = 0x001A
        smto_abortifhung = 0x0002
        result = ctypes.c_size_t()
        ctypes.windll.user32.SendMessageTimeoutW(
            hwnd_broadcast, wm_settingchange, 0, "Environment", smto_abortifhung, 2000, ctypes.byref(result))
    except OSError:
        pass


def get_user_env(name):
    """Read a user-scope env var from HKCU\\Environment. Returns (exists, value)."""
    if sys.platform != "win32":
        return False, None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ) as key:
            val, _kind = winreg.QueryValueEx(key, name)
            return True, str(val)
    except FileNotFoundError:
        return False, None
    except OSError:
        return False, None


def set_user_env(name, value):
    """Set a user-scope env var in HKCU\\Environment with no admin rights. Returns (had_old, old_value)."""
    if sys.platform != "win32":
        return False, None
    import winreg
    had_old, old_val, reg_type = False, None, winreg.REG_SZ
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        try:
            raw_old, old_type = winreg.QueryValueEx(key, name)
            had_old, old_val, reg_type = True, str(raw_old), old_type
        except FileNotFoundError:
            pass
        winreg.SetValueEx(key, name, 0, reg_type, str(value))
    _broadcast_env_change()
    return had_old, old_val


def restore_user_env(name, old_value=None):
    """Restore a user-scope env var to old_value, or delete it when old_value is None. True on success."""
    if sys.platform != "win32":
        os.environ.pop(name, None) if old_value is None else os.environ.__setitem__(name, str(old_value))
        return True
    import winreg
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
            if old_value is None:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
                os.environ.pop(name, None)
            else:
                kind = winreg.REG_EXPAND_SZ if "%" in str(old_value) else winreg.REG_SZ  # keep %VAR% values expandable
                winreg.SetValueEx(key, name, 0, kind, str(old_value))
                os.environ[name] = str(old_value)
    except OSError:
        return False
    _broadcast_env_change()
    return True
