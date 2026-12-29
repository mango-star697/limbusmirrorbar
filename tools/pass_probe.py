"""같은 화면을 같은 순서로 반복(순회)했을 때 각 순회가 끝난 시점의 RSS. STRESS_ROOT 로 수정 전/후 트리를 고른다.
python tools/pass_probe.py out.json"""
import os, sys, json, time, tempfile
from pathlib import Path
out=sys.argv[1]; sys.argv=sys.argv[:1]
ROOT=Path(os.environ.get("STRESS_ROOT",Path(__file__).resolve().parent.parent))
src=(Path(__file__).resolve().parent/"stress_qt.py").read_text(encoding="utf-8").replace("\nmain()\n","\n")
ns={"__name__":"st","__file__":str(ROOT/"tools"/"stress_qt.py")}; exec(compile(src,"s","exec"),ns)
pump,sample,make_view,close_view=ns["pump"],ns["sample"],ns["make_view"],ns["close_view"]
from geodeonbar.paths import data_dir
from geodeonbar.repository import PackRepository
from geodeonbar.qt import giftdex_qml as D, jeongga_qml as J
repo=PackRepository(data_dir()); res={"root":str(ROOT),"dex":[],"persona":[],"ego":[]}
def nrows(b):
    try: return b.model.rowCount()
    except AttributeError: return len(b.d["items"])
b=D.make_bridge_from_repo(repo); v=make_view("GiftDexMain.qml",b,[("gift",D.GiftImages(D.icon_loader(repo)))]); pump(100)
n=nrows(b); res["dex_start"]=sample()["rss"]
for p in range(6):
    for i in range(n): b.select(i); pump(2)
    res["dex"].append(sample()["rss"]); print("도감 순회%d(기프트 %d개) rss %.0f"%(p+1,n,res["dex"][-1]),flush=True)
close_view(v,b)
jb=J.Bridge(Path(tempfile.mkdtemp())/"j.json"); jv=make_view("JeonggaMain.qml",jb,[("portrait",J.Portraits())]); pump(60)
res["persona_start"]=sample()["rss"]
for kind,key in (("3성 인격","persona"),("E.G.O","ego")):
    jb.setTarget(0,"kind",[k["value"] for k in jb.d["kinds"] if k["value"]==kind][0]); pump(10)
    for p in range(6):
        cnt=0
        for s in jb.d["sinners"]:
            jb.setTarget(0,"sinner",s); pump(3)
            for name in jb.d["targets"][0]["personas"][1:]:
                jb.setTarget(0,"persona",name); pump(3); cnt+=1
        res[key].append(sample()["rss"]); print("%s 순회%d(%d개) rss %.0f"%(kind,p+1,cnt,res[key][-1]),flush=True)
close_view(jv,jb)
Path(out).write_text(json.dumps(res)); os._exit(0)
