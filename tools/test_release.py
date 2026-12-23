"""Offline release tests. No access to a user's library or a live update channel."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch, Mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from polycite import app as A, updates as U

def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected input to be rejected")

def run(folder):
    with patch.object(A, "_token_file", return_value=str(folder/"session.key")), \
         patch.object(A, "downloads_dir", return_value=str(folder/"Downloads")), \
         patch.dict(os.environ, {"POLYCITE_LIBRARY":str(folder/"Library")}), \
         patch.object(U,"REPOSITORY",""):
        c = A.app.test_client()
        h = {A.TOKEN_HEADER:A.session_token()}
        def post(route, data):
            return c.post("/api/"+route,json=data,headers=h)
        assert c.post("/api/updates",json={}).status_code==403
        assert post("updates",{"configure":"https://example.invalid"}).status_code==400
        repo="publisher/polycite-releases"
        assert post("updates",{"configure":repo,"settings":True}).json["repo"]==repo
        assert post("updates",{"settings":True}).json["repo"]==repo
        with patch.object(U,"REPOSITORY",repo):
            assert post("updates",{"configure":"other/repo"}).status_code==400
        assert post("updates",{"configure":""}).json["available"] is False
        print("PASS channel settings and request authorization")
        lib=A.lib()
        lib.set_setting("online_keys", {"key":"private-api-key"})
        i=lib.add({"title":"First","type":"book"})
        j=lib.add({"title":"Second","type":"book"})
        fid=lib.add_file_bytes(i,"test.pdf",b"attachment")
        nid=lib.save_note(i,"My notes",tags=["test"])
        assert post("notes",{"id":nid,"item_id":j,"html":"wrong"}).status_code==409
        assert c.put("/api/items/999",json={"item":{}},headers=h).status_code==404
        r=post("backup",{"name":"Research 2026"})
        assert r.status_code==200,r.data
        a=Path(r.json["path"])
        assert a.name=="PolyCite - Research 2026.zip"
        with zipfile.ZipFile(a) as z:
            assert b"private-api-key" not in z.read("library.sqlite")
            assert any(x.startswith("files/") for x in z.namelist())
        assert lib.setting("online_keys")["key"]=="private-api-key"
        rejected(lambda:lib.backup(str(folder/"Library"/"unsafe.zip")))
        lib.update(i,{"title":"Changed"})
        r=c.post("/api/restore",headers=h,data={"file":(io.BytesIO(a.read_bytes()),"copy.zip")})
        assert r.status_code==200,r.data
        assert A.lib().get(i)["title"]=="First" and A.lib().notes(i)[0]["html"]=="My notes"
        assert A.lib().setting("online_keys")["key"]=="private-api-key"
        assert Path(A.lib().file_path(fid)).read_bytes()==b"attachment"
        assert Path(r.json["previous"]).is_dir() and Path(r.json["safety"]).exists()
        A.lib().close()
        A.LIB=None
        print("PASS named ZIP, API key exclusion, attachment and note restoration, safety copy and stale edits")
        assert U.version("v1.10.0")>U.version("1.9.9")
        rejected(lambda:U.version("v1.1.0-beta"))
        sample=b"test installer"
        sha=hashlib.sha256(sample).hexdigest()
        name="PolyCite-1.0.1-Setup-windows.exe"
        url=f"https://github.com/{repo}/releases/download/v1.0.1/{name}"
        data=dict(tag_name="v1.0.1",assets=[dict(name=name,browser_download_url=url,size=len(sample),digest="sha256:"+sha)])
        def get(u):
            if u==url:
                return io.BytesIO(sample)
            assert u==f"https://api.github.com/repos/{repo}/releases/latest"
            return io.BytesIO(json.dumps(data).encode())
        with patch.object(U.platform,"system",return_value="Darwin"),patch.object(U.platform,"machine",return_value="arm64"):
            assert U.filename("1.0.1")=="PolyCite-1.0.1-mac-AppleSilicon.pkg"
        with patch.object(U.platform,"system",return_value="Windows"),patch.object(U,"_get",side_effect=get):
            assert U.check(repo)["available"]
            data["prerelease"]=True
            assert not U.check(repo)["available"]
            data["prerelease"]=False
            data["tag_name"]="v1.0.0"
            assert not U.check(repo)["available"]
            data["tag_name"]="v1.0.1"
            data["assets"][0]["browser_download_url"]="https://other.invalid/file"
            assert not U.check(repo)["available"]
            data["assets"][0]["browser_download_url"]=url
            data["assets"][0]["digest"]="sha256:"+"0"*64
            rejected(lambda:U.download("1.0.1",folder,repo))
            assert not list(folder.glob("PolyCite-*"))
            data["assets"][0]["digest"]="sha256:"+sha
            assert Path(U.download("1.0.1",folder,repo)).read_bytes()==sample
        print("PASS stable version comparison, platform selection, foreign URLs, corrupt and valid downloads")
        win=A.WindowApi()
        win._window=Mock()
        flag=threading.Event()
        win._window.evaluate_js.side_effect=lambda js:flag.set() if "polyciteClose" in js else None
        assert win._intercept_close() is False and flag.wait(3)
        flag.clear()
        win._window.destroy.side_effect=flag.set
        assert win.finish_close() and flag.wait(3)
        assert win._intercept_close() is True
        print("PASS desktop close interception and explicit approval")

with tempfile.TemporaryDirectory() as d:
    run(Path(d))
