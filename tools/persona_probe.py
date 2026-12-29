"""정가 계산기 인격 선택 메모리 변형 측정. python tools/persona_probe.py MODE [N]
MODE: two(인격 2개 번갈아) seq(서로 다른 인격 순차 후 반복) noimg(이미지 끔) fixed(고정 1장) real(기본, 수감자·종류도 바꿈)"""
import os, sys, gc, json, tempfile, time
from pathlib import Path
ROOT = Path(os.environ.get("STRESS_ROOT", Path(__file__).resolve().parent.parent))
sys.argv_ = sys.argv[:]
mode = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
sys.argv = sys.argv[:1]
sys.path.insert(0, str(ROOT / "tools")); sys.path.insert(0, str(ROOT))
import importlib.util
spec = importlib.util.spec_from_file_location("st", ROOT / "tools" / "stress_qt.py")
src = (ROOT / "tools" / "stress_qt.py").read_text(encoding="utf-8").replace("\nmain()\n", "\n")
ns = {"__name__": "st", "__file__": str(ROOT / "tools" / "stress_qt.py")}
exec(compile(src, "stress_qt.py", "exec"), ns)
pump, sample, make_view, close_view = ns["pump"], ns["sample"], ns["make_view"], ns["close_view"]
from PySide6.QtGui import QImage
from geodeonbar.qt import jeongga_qml as J
from geodeonbar import identityimgs, egoimgs

class Fixed(J.Portraits):
    def __init__(self):
        super().__init__(); self.img = None
    def requestImage(self, id, size, rs):
        if self.img is None:
            self.img = QImage(154, 192, QImage.Format_RGBA8888); self.img.fill(0xff336699)
        return self.img
class NoImg(J.Portraits):
    def requestImage(self, id, size, rs): return QImage()
prov = {"noimg": NoImg, "fixed": Fixed}.get(mode, J.Portraits)()
tmp = Path(tempfile.mkdtemp())
jb = J.Bridge(tmp / "j.json")
jv = make_view("JeonggaMain.qml", jb, [("portrait", prov)])
pump(60)
t = jb.d["targets"][0]
kind0 = t["kind"]
# 모든 (수감자, 인격) 목록
from geodeonbar.jeonggamodel import personas_of
allp = []
for s in jb.d["sinners"]:
    for p in personas_of(s, kind0)[1:] if True else []:
        allp.append((s, p))
def setp(s, p):
    jb.setTarget(0, "sinner", s); jb.setTarget(0, "persona", p); pump(3)
def snap(tag, i):
    r = sample(); r.update(tag=tag, i=i); return r
out = [snap("start", 0)]
for k in range(N):
    if mode == "two":
        s, p = allp[k % 2]
    elif mode == "seq":
        s, p = allp[k % min(len(allp), 200)]
    else:
        s, p = allp[(k * 7) % len(allp)]
    setp(s, p)
    if k % (N // 10 or 1) == 0: out.append(snap("run", k))
out.append(snap("end", N))
print(mode, "personas", len(allp), "rss %.0f -> %.0f MB  py %.1f -> %.1f" % (out[0]["rss"], out[-1]["rss"], out[0]["py_mb"], out[-1]["py_mb"]), flush=True)
wait = os.environ.get("WAIT")
if wait:
    for sec in map(int, wait.split(",")):
        time.sleep(sec if False else 0)
    t0 = time.time()
    for mark in map(int, wait.split(",")):
        while time.time() - t0 < mark: pump(200)
        out.append(snap("wait%ds" % mark, mark)); print("  after %ds: rss %.0f" % (mark, out[-1]["rss"]), flush=True)
Path(f"/tmp/pp_{mode}.json").write_text(json.dumps(out))
os._exit(0)
