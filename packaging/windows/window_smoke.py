"""Verify the installed Windows GUI and the real JS bridge in a disposable profile."""
import ctypes
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

def wait_for(probe, label, timeout=70):
    deadline = time.monotonic() + timeout
    last = ""
    while time.monotonic() < deadline:
        try:
            result = probe()
            if result:
                print("PASS", label, flush=True)
                return result
        except (OSError, ValueError, KeyError) as exc:
            last = str(exc)
        time.sleep(0.4)
    raise RuntimeError(f"Timeout waiting for {label}. {last}")

def find_window(pid):
    user = ctypes.WinDLL("user32", use_last_error=True)
    callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.EnumWindows.argtypes = [callback, w.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    user.IsWindowVisible.argtypes = [w.HWND]
    user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    user.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT,
                                         ctypes.POINTER(ctypes.c_size_t)]
    user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    handles = []
    @callback
    def collect(hwnd, _):
        owner = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        title = ctypes.create_unicode_buffer(256)
        user.GetWindowTextW(hwnd, title, len(title))
        if owner.value == pid and user.IsWindowVisible(hwnd) and title.value.startswith("PolyCite"):
            handles.append(hwnd)
        return True
    user.EnumWindows(collect, 0)
    for hwnd in handles:
        result = ctypes.c_size_t()
        if user.SendMessageTimeoutW(hwnd, 0, 0, 0, 2, 3500, ctypes.byref(result)):
            return user, hwnd

def run(exe):
    base = Path(tempfile.mkdtemp(prefix="pc-window-"))
    env = dict(os.environ, USERPROFILE=str(base), HOME=str(base), APPDATA=str(base/"Roaming"),
               LOCALAPPDATA=str(base/"Local"), POLYCITE_LIBRARY=str(base/"Library"), POLYCITE_NO_WORD="1")
    for key in ("POLYCITE_NO_BROWSER", "POLYCITE_BROWSER", "POLYCITE_SINGLE"):
        env.pop(key, None)
    for d in ("Roaming", "Local", "Documents", "Downloads"):
        (base/d).mkdir()
    config = base/"Roaming"/"PolyCite"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def call(path, data=None):
        info = json.loads((config/"running.json").read_text(encoding="utf-8"))
        token = (config/"session.key").read_text(encoding="utf-8").strip()
        req = urllib.request.Request("http://127.0.0.1:"+str(int(info["port"]))+path,
                                     data=None if data is None else json.dumps(data).encode(),
                                     headers={"X-PolyCite-Token":token, "Content-Type":"application/json"})
        with opener.open(req, timeout=3) as response:
            return json.load(response)
    def ready():
        state = call("/api/window/state")
        return state["pid"] if state.get("bg") and state.get("ready") else 0
    try:
        for label in ("first launch", "reopen"):
            subprocess.Popen([exe], env=env, cwd=base)
            pid = wait_for(ready, label+" loaded the library and called Python through WebView2")
            user, hwnd = wait_for(lambda:find_window(pid), label+" responds to Windows messages", 15)
            user.IsZoomed.argtypes = [w.HWND]
            for command, maximized in ((0xF030, True), (0xF120, False)):
                assert user.PostMessageW(hwnd, 0x0112, command, 0)
                wait_for(lambda:bool(user.IsZoomed(hwnd)) == maximized and find_window(pid),
                         label+(" maximizes" if maximized else " restores"),15)
            assert user.PostMessageW(hwnd, 0x0010, 0, 0), "Could not request a normal close"
            wait_for(lambda:call("/api/window/state").get("pid") == 0, label+" closed normally", 20)
        print("WINDOW TEST PASSED")
    except Exception:
        log = base/"Local"/"PolyCite"/"PolyCite.log"
        if log.exists():
            print(log.read_text(encoding="utf8",errors="replace")[-2800:])
        raise
    finally:
        try:
            call("/api/quit", {"all":True})
        except Exception:
            pass
        time.sleep(3)
        shutil.rmtree(base, ignore_errors=True)

if __name__ == "__main__":
    run(str(Path(sys.argv[1]).resolve()))
