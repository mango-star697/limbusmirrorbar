"""OCR 워커 루프 + 오버레이 반복 (xvfb 필요). 실제 App/Worker 를 돌리고 가짜 화면 캡처(시작/획득/선택/종료/빈 화면)를 계속 먹인다.
OCR 글자 읽기는 Windows 전용이라 가짜(빈 문자열) — 화면 감지·팝업 처리·기록·진단 저장 경로의 자원 사용을 본다.
매 주기: 미니↔메인 전환, 정가·레벨링·도감 동시 열기/닫기, 새 판 시작·기록 초기화, 허브 종료 후 재실행.
python tools/ocr_soak.py out.json 분"""
import os, sys, json, shutil, tempfile, time
from pathlib import Path
out=sys.argv[1]; minutes=float(sys.argv[2]); sys.argv=sys.argv[:1]
ROOT=Path(__file__).resolve().parent.parent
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
FR=[make_frame("start_roi.webp",ROI_POS,(1920,1080)), Image.new("RGB",(1920,1080),(14,12,10)), load("fusion_acquire.jpg"), load("ego_choice.jpg"), load("pass_screen.webp"),
    load("giftpanel_obs.jpg"), end_frames()[1].resize((1920,1080)), load("bless_0.jpg")]
class Ocr:
    def recognize(self, img): return ""
class Grab:
    mode="map"; i=0
    def grab(self):
        self.i+=1; return Frame(FR[(self.i//3)%len(FR)],0,0,1920,1080)
    def close(self): pass
tmp=Path(tempfile.mkdtemp()); data=tmp/"LimbusOverlay"; shutil.copytree(ROOT/"LimbusOverlay",data)
st=Settings.load(data); st.interval=0.05; st.qt_tools=True; st.qt_render="software"
g=Grab(); app=App(PackRepository(data),st,lambda:Ocr(),lambda:g,tmp/"diag"); app.worker.interval=0.05
me=psutil.Process(); rows=[]; t0=time.time(); step=[0]; me.cpu_percent(None)
def tree():
    ps=[me]+me.children(recursive=True); rss=sum(p.memory_info().rss for p in ps)/1e6
    return rss, sum(p.num_threads() for p in ps), sum((p.num_fds() if hasattr(p,"num_fds") else 0) for p in ps), len(ps)
def snap(tag):
    rss,th,fd,n=tree(); cpu=sum(p.cpu_percent(None) for p in [me]+me.children(recursive=True))
    diag=sum(f.stat().st_size for f in (tmp/"diag").rglob("*") if f.is_file())/1e6 if (tmp/"diag").exists() else 0
    r=dict(t=time.time()-t0,rss=rss,threads=th,fds=fd,procs=n,cpu=cpu,diag_mb=diag,frames=g.i,tag=tag); rows.append(r); Path(out).write_text(json.dumps(rows))
    print("%5.1f분 %-10s rss %.0f MB(프로세스 %d) thr %d fd %d cpu %.0f%% 프레임 %d 진단폴더 %.1f MB"%(r["t"]/60,tag,rss,n,th,fd,cpu,g.i,diag),flush=True)
ACT=["mini","full","levelup","jeongga","dex","newrun","clear","closeall","hubrestart"]
def cycle():
    a=ACT[step[0]%len(ACT)]; step[0]+=1
    try:
        if a=="mini": app.open_mini()
        elif a=="full": app._leave_mini(); app._hub().send({"cmd":"close","tool":"mini"})
        elif a=="levelup": app.open_levelup()
        elif a=="jeongga": app.open_jeongga()
        elif a=="dex": app.open_synth()
        elif a=="newrun": app._new_run()
        elif a=="clear": app.routes.clear_current(); app._refresh_routes(keep=False)
        elif a=="closeall":
            for t in ("levelup","jeongga","dex","mini"): app._hub().send({"cmd":"close","tool":t})
        elif a=="hubrestart":
            app._hub().stop(); app._qthub=None  # 허브 종료 후 다음 열기에서 새로 실행
    except Exception as e: print("act",a,"err",repr(e)[:120],flush=True)
    if time.time()-t0<minutes*60: app.root.after(8000,cycle)
    else: snap("end"); app.close()
def sampler():
    snap("run")
    if time.time()-t0<minutes*60: app.root.after(30000,sampler)
snap("start"); app.root.after(3000,cycle); app.root.after(30000,sampler)
app.run(); snap("closed")
time.sleep(3); rss,th,fd,n=tree(); print("앱 종료 후 남은 자식 프로세스:",n-1,flush=True)
os._exit(0)
