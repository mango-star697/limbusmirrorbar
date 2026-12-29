"""인격 그림 캐시 상한(192)을 넘기는 서로 다른 그림(인격+E.G.O)을 돌려 메모리 안정·재호출 속도·선명도를 본다."""
import os, sys, time, json
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import psutil, urllib.parse as U
from PySide6.QtGui import QGuiApplication; app=QGuiApplication([])
from geodeonbar.qt import jeongga_qml as J
from geodeonbar.jeonggamodel import SINNERS, personas_of
from geodeonbar import identityimgs as I
ids=[]
for kind in ("3성 인격","2성 인격","1성 인격","E.G.O"):
    try:
        for s in SINNERS:
            for p in personas_of(s,kind)[1:]: ids.append(U.quote(f"{s}|{kind}|{p}",safe=""))
    except Exception as e: print("skip",kind,e)
ids=list(dict.fromkeys(ids)); print("서로 다른 그림",len(ids))
pr=psutil.Process(); pv=J.Portraits(); out=[]
def rss(): return pr.memory_info().rss/1e6
r0=rss(); first=[]
for rnd in range(8):
    t=time.perf_counter(); lat=[]
    for i in ids:
        a=time.perf_counter(); pv.requestImage(i,None,None); lat.append((time.perf_counter()-a)*1000)
    out.append(dict(round=rnd,rss=rss(),cache=len(pv._cache),avg_ms=sum(lat)/len(lat),max_ms=max(lat)))
    print("라운드%d rss %.0f MB 캐시 %d 평균 %.1f ms 최대 %.1f ms"%(rnd,out[-1]["rss"],out[-1]["cache"],out[-1]["avg_ms"],out[-1]["max_ms"]),flush=True)
# 쫓겨난 그림 재호출 시간, 선명도(같은 입력이면 같은 픽셀)
ev=ids[0]; a=time.perf_counter(); im1=pv.requestImage(ev,None,None); t_re=(time.perf_counter()-a)*1000
pv2=J.Portraits(); im2=pv2.requestImage(ev,None,None)
print("쫓겨난 그림 재호출 %.1f ms, 새로 만든 것과 픽셀 동일: %s, 크기 %dx%d"%(t_re,im1==im2,im1.width(),im1.height()))
json.dump(out,open("/tmp/cache_probe.json","w"))
