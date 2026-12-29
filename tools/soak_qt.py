"""장시간 연속 실행(하나의 프로세스): 유휴/사용 모의를 번갈아 하며 메모리·CPU·스레드·핸들·응답속도를 주기적으로 JSON 에 기록한다.
python tools/soak_qt.py out.json 분 [샘플간격초]   (강제 GC·재시작 없음)"""
import os, sys, time, json, tempfile
from pathlib import Path
out_path=sys.argv[1]; minutes=float(sys.argv[2]); every=float(sys.argv[3]) if len(sys.argv)>3 else 30
sys.argv=sys.argv[:1]
ROOT=Path(os.environ.get("STRESS_ROOT",Path(__file__).resolve().parent.parent))
src=(ROOT/"tools"/"stress_qt.py").read_text(encoding="utf-8").replace("\nmain()\n","\n")
ns={"__name__":"st","__file__":str(ROOT/"tools"/"stress_qt.py")}; exec(compile(src,"s","exec"),ns)
pump,sample,make_view,close_view=ns["pump"],ns["sample"],ns["make_view"],ns["close_view"]
import psutil
from geodeonbar.paths import data_dir
from geodeonbar.repository import PackRepository
from geodeonbar.qt import giftdex_qml as D, jeongga_qml as J, levelup_qml as LV
repo=PackRepository(data_dir()); tmp=Path(tempfile.mkdtemp()); proc=psutil.Process()
rows=[]; lat={"dex":[], "persona":[]}; start=time.time(); mode="idle"; proc.cpu_percent(None)
def snap():
    s=sample(); s["t"]=time.time()-start; s["mode"]=mode
    s["cpu"]=proc.cpu_percent(None)
    for k in lat:
        s["lat_"+k]=(sum(lat[k])/len(lat[k])) if lat[k] else None; lat[k]=[]
    rows.append(s); Path(out_path).write_text(json.dumps(rows),encoding="utf-8")
    print("%5.1f분 %-6s rss %.0f MB cpu %.0f%% thr %d fd %d py %.1f dex %s ms persona %s ms"%(s["t"]/60,mode,s["rss"],s["cpu"],s["threads"],s["fds"],s["py_mb"],
        None if s["lat_dex"] is None else round(s["lat_dex"],1), None if s["lat_persona"] is None else round(s["lat_persona"],1)),flush=True)
last=0
def tick():
    global last
    if time.time()-last>=every: snap(); last=time.time()
snap(); last=time.time()
end=start+minutes*60; kws=["화상","출혈","진동","IV","합성","일반","EX","불꽃","ㅎㅅ",""]; cyc=0
while time.time()<end:
    # 사용 구간 ~60초: 도감 → 정가 → 레벨링을 열어 조작하고 닫는다
    mode="active"
    b=D.make_bridge_from_repo(repo); v=make_view("GiftDexMain.qml",b,[("gift",D.GiftImages(D.icon_loader(repo)))]); pump(100)
    n=b.model.rowCount()
    for i in range(150):
        a=time.perf_counter(); b.select((cyc*150+i)%n); pump(2); lat["dex"].append((time.perf_counter()-a)*1000)
        if i%10==0: b.setQuery(kws[i//10%len(kws)]); pump(5); n=max(1,b.model.rowCount())
        tick()
    b.setQuery(""); close_view(v,b)
    jb=J.Bridge(tmp/"j.json"); jv=make_view("JeonggaMain.qml",jb,[("portrait",J.Portraits())]); pump(60)
    for i in range(150):
        names=jb.d["targets"][0]["personas"][1:]
        a=time.perf_counter(); jb.setTarget(0,"persona",names[(cyc*150+i)%len(names)]); pump(3); lat["persona"].append((time.perf_counter()-a)*1000)
        if i%7==0: jb.setTarget(0,"sinner",jb.d["sinners"][(i//7+cyc)%len(jb.d["sinners"])])
        tick()
    close_view(jv,jb)
    lb=LV.LevelBridge(None); lv=make_view("LevelupMain.qml",lb); pump(60)
    for i in range(40): lb.setField("cur",str(1+i%30)); lb.setField("tgt",str(31+i%20)); pump(3); tick()
    close_view(lv,lb)
    cyc+=1
    # 유휴 구간 60초 (창 모두 닫힘, 이벤트만 처리)
    mode="idle"; t0=time.time()
    while time.time()-t0<60 and time.time()<end:
        pump(1); time.sleep(0.05); tick()   # 유휴: 실제 앱처럼 이벤트만 처리하고 쉰다
snap(); print("끝",flush=True); os._exit(0)
