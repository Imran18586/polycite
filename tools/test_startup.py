"""Check the window API surface, scheduler, helper lifecycle and failure handling offline."""
import os
import threading
import time
import tempfile
import json
import sqlite3
import sys
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from polycite import app as A
from webview.event import Event, EventContainer
from webview.util import inject_pywebview

class WindowStandin:
    def __init__(self):
        self._js_api=A.WindowApi()
        self._js_api._window=self
        self._functions={}
        self._expose_lock=threading.Lock()
        self.events=EventContainer()
        for name in ("before_load","_pywebviewready","loaded"):
            setattr(self.events,name,Event(self))
        self._visited=False
    @property
    def native(self):
        self._visited=True
        return None
    def run_js(self,js):
        self._out=js
    def destroy(self):
        raise AssertionError("unexpected destroy")

w=WindowStandin()
with patch("webview.util.load_js_files",return_value=("", "%(functions)s")):
    inject_pywebview("edgechromium",w)
    assert w.events.loaded.wait(5)
assert not w._visited
assert {entry["func"] for entry in json.loads(w._out)}=={"desktop_ready","finish_close","pick_folder"}
print("PASS pywebview skipped native properties and exposed only the intended methods")

with tempfile.TemporaryDirectory() as td, patch.object(A.wordaddin,"config_dir",return_value=str(Path(td)/"config")), \
        patch.dict(os.environ, POLYCITE_LIBRARY=str(Path(td)/"Library")), patch.object(A.wordaddin,"keep_ready",return_value=True):
    os.environ.pop("POLYCITE_NO_WORD",None)
    waiting=threading.Event()
    resume=threading.Event()
    def delay_word():
        waiting.set()
        resume.wait(5)
    with patch.object(A, "_start_word",side_effect=delay_word),patch.object(A,"_watch_downloads"),patch.object(A,"_watch_pdfs"):
        started=time.monotonic()
        A._start_services()
        assert waiting.wait(2) and time.monotonic()-started<3
        resume.set()
    print("PASS library opens while Word integration is delayed")
    test=A.app.test_client()
    headers={A.TOKEN_HEADER:A.session_token()}
    def post(path,data):
        return test.post("/api/window/"+path,json=data,headers=headers).get_json()
    def get(path):
        return test.get("/api/window/"+path,headers=headers).get_json()
    assert not post("hello",{"pid":123})["existing"]
    assert post("hello",{"pid":124})["existing"]
    assert get("ping?pid=123&ready=1")["focus"]
    assert get("state")["ready"]
    post("bye",{"pid":124})
    assert get("state")["pid"]==123
    post("bye",{"pid":123})
    assert not get("state")["window"]
    with patch.object(A,"_running_helper",return_value=None):
        started=time.monotonic()
        assert A._wait_for_helper(.12) is None and time.monotonic()-started<1
    print("PASS bounded helper wait, second launch and stale close handling")
    with patch.object(A,"_http",return_value={}) as request,patch.object(A,"_open_browser") as opened, \
            patch.object(A,"_new_window",side_effect=RuntimeError("test renderer initialization error")):
        assert A.run_window(8790)
        opened.assert_called_once_with("http://127.0.0.1:8790/")
        assert request.call_args.args[2]["browser"]
    print("PASS browser fallback preserves the active helper")
    lib=A.lib()
    lib.set_setting("test",1)
    try:
        lib._x("INSERT INTO settings(key,value) VALUES('test','2')")
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("expected duplicate key")
    assert not lib.db.in_transaction and lib.setting("test")==1
    lib.backup(str(Path(td)/"copy.zip"))
    lib.close()
    print("PASS failed write rolled back before backup")
