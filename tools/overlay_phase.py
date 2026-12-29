"""실사용 마지막 상태 측정 (xvfb 필요): 오버레이만 → 도구(정가·레벨링·도감·미니) 반복 사용 → 모두 닫고 오버레이만 5분 → 다음 순회.
앱 프로세스와 Qt 허브 프로세스의 RSS 를 따로 기록한다. STRESS_ROOT 로 수정 전/후 트리를 고른다.
python tools/overlay_phase.py out.json [사이클수=15] [유지초=300]"""
import os, sys, json, shutil, tempfile, time
from pathlib import Path
out=sys.argv[1]; NC=int(sys.argv[2]) if len(sys.argv)>2 else 15; HOLD=float(sys.argv[3]) if len(sys.argv)>3 else 300; sys.argv=sys.argv[:1]
ROOT=Path(os.environ.get("STRESS_ROOT",Path(__file__).resolve().parent.parent))
os.environ["QT_QPA_PLATFORM"]="offscreen"; os.environ["QT_QUICK_BACKEND"]="software"
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/"tests"))
import psutil
from PIL import Image
from geodeonbar.capture import Frame
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.ui import App
import geodeonbar.worker as W; W.EARLY_END_IGNORE=0.0
from test_startscreen import ROI_POS, end_frames, make_frame
FX=ROOT/"tests"/"fixtures"
def load(n): return Image.open(FX/n).convert("RGB").resize((1920,1080))
FR=[make_frame("start_roi.webp",ROI_POS,(1920,1080)), Image.new("RGB",(1920,1080),(14,12,10)), load("fusion_acquire.jpg"), load("ego_choice.jpg"), load("pass_screen.webp"), end_frames()[1].resize((1920,1080))]
class Ocr:
    def recognize(self,img): return ""
class Grab:
    mode="map"; i=0
    def grab(self): self.i+=1; return Frame(FR[(self.i//20)%len(FR)],0,0,1920,1080)  # 실제 게임처럼 초당 몇 장 (느리게)
    def close(self): pass
tmp=Path(tempfile.mkdtemp()); data=tmp/"LimbusOverlay"; shutil.copytree(ROOT/"LimbusOverlay",data)
st=Settings.load(data); st.interval=0.5; st.qt_tools=True; st.qt_render="software"
g=Grab(); app=App(PackRepository(data),st,lambda:Ocr(),lambda:g,tmp/"diag"); app.worker.interval=0.5
me=psutil.Process(); rows=[]; t0=time.time()
def run(sec):
    end=time.time()+sec
    while time.time()<end: app.root.update(); time.sleep(0.02)
def snap(tag):
    kids=me.children(recursive=True); r=dict(tag=tag,t=time.time()-t0,app=me.memory_info().rss/1e6,hub=sum(k.memory_info().rss for k in kids)/1e6,procs=len(kids),threads=me.num_threads(),fds=me.num_fds())
    rows.append(r); Path(out).write_text(json.dumps(rows)); print("%-18s 앱 %.0f MB 허브 %.0f MB(프로세스 %d) 스레드 %d 핸들 %d"%(tag,r["app"],r["hub"],r["procs"],r["threads"],r["fds"]),flush=True)
def close_all():
    for t in ("levelup","jeongga","dex","mini"): app._hub().send({"cmd":"close","tool":t})
def use(n):
    for c in range(n):
        app.open_levelup(); app.open_jeongga(); app.open_synth(); app.open_mini(); run(4)
        app._new_run(); run(1)
        close_all(); run(3); app._leave_mini()
run(5); snap("A 오버레이만"); run(60); snap("A +60초")
for rnd in (1,2):
    use(NC); snap("B%d 사용 직후(%d회)"%(rnd,NC))
    run(5); snap("C%d 닫고 5초"%rnd)
    for sec in (60,HOLD):
        run(sec if sec==60 else sec-60); snap("C%d 오버레이만 %ds"%(rnd,sec))
app.close(); time.sleep(2); print("종료 후 남은 자식 프로세스:",len(me.children(recursive=True)),flush=True)
os._exit(0)
