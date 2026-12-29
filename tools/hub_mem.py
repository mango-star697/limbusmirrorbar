"""공유 Qt 허브: 도구를 열고 닫는 것을 반복한 뒤 허브 프로세스 메모리가 돌아오는지 측정한다."""
import os, sys, time, tempfile, json
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); os.environ.setdefault("QT_QUICK_BACKEND", "software")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import psutil
from geodeonbar import qthub
DATA = Path(__file__).resolve().parent.parent / "LimbusOverlay"
tmp = Path(tempfile.mkdtemp())
h = qthub.HubClient("software")
def wait(pred, t=30):
    seen=[]; end=time.time()+t
    while time.time()<end:
        h.drain(seen.append)
        if pred(seen): return seen
        time.sleep(0.05)
    raise SystemExit("timeout %s"%seen)
def rss(): return psutil.Process(h.proc.pid).memory_info().rss/1e6
def open_all():
    h.open("jeongga", path=str(tmp/"j.json")); h.open("levelup", state={}); h.open("dex", data_dir=str(DATA), user_icon_dir="", prefs=str(tmp/"d.json")); h.open("mini", prefs=str(tmp/"m.json"))
    wait(lambda s: {e.get("tool") for e in s if e.get("evt")=="opened"}>={"jeongga","levelup","dex","mini"}); time.sleep(1.5)
def close_all():
    for t in ("jeongga","levelup","dex","mini"): h.send({"cmd":"close","tool":t})
    wait(lambda s: {e.get("tool") for e in s if e.get("evt")=="closed"}>={"jeongga","levelup","dex","mini"}); time.sleep(1.5)
open_all(); r_open=rss(); close_all(); r0=rss(); print("처음 4개 열림 %.0f MB / 닫은 직후 %.0f MB"%(r_open,r0),flush=True)
for i in range(30):
    open_all(); close_all()
r30=rss(); print("30회 열고 닫은 뒤 %.0f MB (처음 닫은 직후 대비 %+.0f)"%(r30,r30-r0),flush=True)
for sec in (60,300):
    time.sleep(sec-(0 if sec==60 else 60)); print("  %ds 뒤 %.0f MB"%(sec,rss()),flush=True)
h.stop(); print("종료 후 프로세스:", h.proc.poll() is not None)
