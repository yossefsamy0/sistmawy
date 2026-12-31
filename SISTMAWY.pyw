"""SISTMAWY — دوس مرتين للتشغيل."""
import os, sys, traceback
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
try:
    import PySide6  # noqa
except ImportError:
    # بيئة medstore الجاهزة على الجهاز فيها PySide6 — شغّل بيها من غير تنزيل
    venv_py = r"D:\Projects\_YOUSSEF\01-الشغل\مشاريع\medstore_pos1\medstore_pos\venv\Scripts\pythonw.exe"
    if os.path.exists(venv_py) and os.path.abspath(sys.executable) != os.path.abspath(venv_py):
        os.execv(venv_py, [venv_py, os.path.abspath(__file__)])
try:
    from app.ui import run
    run()
except Exception:
    with open(os.path.join(BASE, "error.log"), "w", encoding="utf-8") as f:
        f.write(traceback.format_exc())
    raise
