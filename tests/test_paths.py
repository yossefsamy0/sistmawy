import os, sys, tempfile
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import paths


def test_source_run_keeps_data_next_to_code():
    with mock.patch.dict(os.environ, {}, clear=False):
        os.environ.pop("SISTMAWY_DATA_DIR", None)
        assert not paths.is_frozen()
        assert paths.data_home() == paths.project_root()
        assert paths.db_path().endswith(os.path.join("data", "sistmawy.db"))
        assert paths.resource_path("assets", "logo.png").endswith(
            os.path.join("assets", "logo.png"))


def test_data_dir_override_wins():
    tmp = tempfile.mkdtemp()
    with mock.patch.dict(os.environ, {"SISTMAWY_DATA_DIR": tmp}):
        assert paths.data_home() == tmp
        assert paths.db_path() == os.path.join(tmp, "data", "sistmawy.db")
        assert paths.log_path() == os.path.join(tmp, "logs", "sistmawy.log")
        assert paths.backups_dir() == os.path.join(tmp, "backups")


def test_frozen_run_uses_localappdata_and_bundle_resources():
    local = tempfile.mkdtemp()
    bundle = tempfile.mkdtemp()
    env = {"LOCALAPPDATA": local}
    with mock.patch.dict(os.environ, env, clear=False), \
            mock.patch.object(sys, "frozen", True, create=True), \
            mock.patch.object(sys, "_MEIPASS", bundle, create=True):
        os.environ.pop("SISTMAWY_DATA_DIR", None)
        assert paths.is_frozen()
        assert paths.data_home() == os.path.join(local, "SISTMAWY")
        # Data must never land in the bundle/temp folder: it is deleted.
        assert not paths.db_path().startswith(bundle)
        assert paths.resource_dir() == bundle
        assert paths.resource_path("SISTMAWY.ico") == os.path.join(
            bundle, "SISTMAWY.ico")


def test_legacy_db_adopted_once_on_first_frozen_run():
    local = tempfile.mkdtemp()
    exe_home = tempfile.mkdtemp()
    legacy = os.path.join(exe_home, "data", "sistmawy.db")
    os.makedirs(os.path.dirname(legacy))
    with open(legacy, "wb") as f:
        f.write(b"shop-data")
    env = {"LOCALAPPDATA": local}
    with mock.patch.dict(os.environ, env, clear=False), \
            mock.patch.object(sys, "frozen", True, create=True), \
            mock.patch.object(sys, "executable",
                              os.path.join(exe_home, "SISTMAWY.exe")):
        os.environ.pop("SISTMAWY_DATA_DIR", None)
        copied = paths.ensure_legacy_db()
        assert copied == os.path.join(local, "SISTMAWY", "data",
                                      "sistmawy.db")
        with open(copied, "rb") as f:
            assert f.read() == b"shop-data"
        # Original stays put, and a second run never overwrites.
        assert os.path.exists(legacy)
        with open(copied, "wb") as f:
            f.write(b"newer")
        assert paths.ensure_legacy_db() is None
        with open(copied, "rb") as f:
            assert f.read() == b"newer"
