"""SISTMAWY paths: resources vs user data.

Two different worlds, kept apart on purpose:

- Resources (logo, icon) ship with the program. In a PyInstaller build
  they live inside the bundle (``sys._MEIPASS``); from source they live
  in the project folder.
- User data (database, logs, backups) must survive updates and
  reinstalls, so a frozen exe keeps it in ``%LOCALAPPDATA%\\SISTMAWY``
  -- never inside the install folder and never in the PyInstaller temp
  folder, which is deleted on exit. Running from source keeps the old
  behaviour (``data/`` next to the code) so existing installs and the
  test suite are untouched.

``SISTMAWY_DATA_DIR`` overrides the data home (support/debugging).
"""
import os
import shutil
import sys

APP_NAME = "SISTMAWY"
APP_VERSION = "1.0.0"


def is_frozen():
    """True when running as a PyInstaller-built exe."""
    return bool(getattr(sys, "frozen", False))


def project_root():
    """Folder holding main.py / SISTMAWY.pyw when running from source."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def exe_dir():
    """Folder holding the exe (frozen) or the project root (source)."""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return project_root()


def resource_dir():
    """Folder holding bundled resources (logo, icon)."""
    if is_frozen():
        return getattr(sys, "_MEIPASS", exe_dir())
    return project_root()


def resource_path(*parts):
    return os.path.join(resource_dir(), *parts)


def data_home():
    """Folder that owns data/, logs/ and backups/ for this run."""
    override = os.environ.get("SISTMAWY_DATA_DIR", "").strip()
    if override:
        return os.path.abspath(override)
    if is_frozen():
        base = (os.environ.get("LOCALAPPDATA")
                or os.environ.get("APPDATA")
                or os.path.join(os.path.expanduser("~"), "AppData", "Local"))
        return os.path.join(base, APP_NAME)
    return project_root()


def db_path():
    return os.path.join(data_home(), "data", "sistmawy.db")


def log_path():
    return os.path.join(data_home(), "logs", "sistmawy.log")


def backups_dir():
    return os.path.join(data_home(), "backups")


def ensure_legacy_db():
    """First frozen run: adopt a database sitting next to the exe.

    Older portable copies kept ``data/sistmawy.db`` beside the program.
    If the exe finds one and the safe data home has none yet, copy it
    over (the original stays where it is) so no shop loses its data by
    upgrading to the installed version. Returns the copied path or None.
    """
    if not is_frozen() or os.environ.get("SISTMAWY_DATA_DIR"):
        return None
    target = db_path()
    if os.path.exists(target):
        return None
    legacy = os.path.join(exe_dir(), "data", "sistmawy.db")
    if not os.path.exists(legacy):
        return None
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(legacy, target)
    return target
