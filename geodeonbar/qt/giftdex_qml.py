"""기프트 도감 (PySide6 + QML). 자료·검색·조합식 계산은 giftcatalog / synthfind / persondata 그대로, 화면만 QML.
그림은 image://gift/<이름> (비율 유지, 키워드 배지 포함) 으로 불러온다."""
from __future__ import annotations

import html
import json
import math
import re
import sys
from pathlib import Path
from typing import Callable, List, Optional
from urllib.parse import quote, unquote

from PySide6.QtCore import Property, QAbstractListModel, QModelIndex, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from .. import effectstages, egoicons, keywordicons, persondata
from ..giftcatalog import used_in
from ..synthfind import ALL, keywords, recipe_tokens, search

QML_DIR = Path(__file__).resolve().parent.parent / "qml"
ROMAN = {1: "Ⅰ", 2: "Ⅱ", 3: "Ⅲ", 4: "Ⅳ", 5: "Ⅴ"}
KW_COLOR = {"화상": "#FF9898", "출혈": "#FFB56B", "진동": "#F5D65C", "파열": "#A6DB70", "침잠": "#AED7FF", "호흡": "#91B9FF", "충전": "#D4A6EF"}


_NUM = re.compile(r"[+\-]?\d+(?:\.\d+)?(?:/\d+)?%?")
_KW = re.compile("|".join(KW_COLOR))


def rich(text: str) -> str:
    """효과 글 보여 주기용 색칠: 수치(3회, 15%, +7.5%)는 금색, 상태 키워드(화상, 출혈 ...)는 키워드 색. 글자 자체는 바꾸지 않는다."""
    out, pos = [], 0
    for m in re.finditer(_NUM.pattern + "|" + _KW.pattern, text):
        out.append(html.escape(text[pos:m.start()]))
        t = m.group(0)
        col = KW_COLOR.get(t, "#E8C27A")
        out.append(f'<font color="{col}">{html.escape(t)}</font>')
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return "".join(out).replace("\n", "<br>")


ALPHA_MIN, ALPHA_DEFAULT = 0.25, 0.70  # 완전히 비면 Windows 가 그 픽셀을 클릭 투과로 처리하므로 바닥을 둔다


def gift_url(name: str, kw: str = "") -> str:
    return "image://gift/" + quote(f"{name}|{kw}", safe="")


def pack_url(pack: str) -> str:
    return "image://pack/" + quote(pack, safe="")


class GiftImages(QQuickImageProvider):
    def __init__(self, icon_of: Callable[[str], object]):
        super().__init__(QQuickImageProvider.Image)
        self.icon_of = icon_of
        # QML 쪽은 동기 로딩 (그림 읽기 스레드와 파이썬이 서로 기다리는 문제를 피한다). 캐시는 Qt 픽스맵 캐시에 맡긴다

    def requestImage(self, id, size, requestedSize):  # noqa: A002
        try:
            name, kw = unquote(id).split("|", 1)
            im = self.icon_of(name)
            if im is None:
                return QImage()
            im = im.convert("RGBA")
            if kw:
                im = keywordicons.badge_for(im, kw)
            im.thumbnail((160, 160))  # 화면 2배까지만, 비율 유지
            return QImage(im.tobytes(), im.width, im.height, QImage.Format_RGBA8888).copy()
        except Exception:  # noqa: BLE001
            return QImage()


class PackImages(QQuickImageProvider):
    """팩 표지 그림: image://pack/<팩 이름>"""

    def __init__(self, cover_of: Callable[[str], object]):
        super().__init__(QQuickImageProvider.Image)
        self.cover_of = cover_of

    def requestImage(self, id, size, requestedSize):  # noqa: A002
        try:
            im = self.cover_of(unquote(id))
            if im is None:
                return QImage()
            im = im.convert("RGBA")
            im.thumbnail((200, 200))
            return QImage(im.tobytes(), im.width, im.height, QImage.Format_RGBA8888).copy()
        except Exception:  # noqa: BLE001
            return QImage()


class ItemModel(QAbstractListModel):
    """목록 카드용 모델. 수백 개짜리 목록을 JS 배열(QVariantMap 묶음)로 넘기면 바뀔 때마다 카드가 다시 만들어지며 네이티브 메모리가 계속 쌓여서, 행 모델로 넘긴다."""
    ROLES = ("name", "tier", "kw", "color", "img")

    def __init__(self):
        super().__init__()
        self.rows: list = []

    def roleNames(self):  # noqa: N802
        return {Qt.UserRole + i: r.encode() for i, r in enumerate(self.ROLES)}

    def rowCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        i = role - Qt.UserRole
        if not index.isValid() or not 0 <= i < len(self.ROLES):
            return None
        return self.rows[index.row()].get(self.ROLES[i], "")

    def set_rows(self, rows: list) -> None:
        if rows == self.rows:
            return  # 같으면 건드리지 않는다 (카드를 다시 만들지 않는다)
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()


HISTORY_MAX = 20  # 이동 기록 상한


class DexBridge(QObject):
    changed = Signal()
    prefsChanged = Signal(str, "QVariant")  # 키, 값 (hub 가 본 프로그램에 알린다)

    def __init__(self, rows: List[dict], pack_of: Optional[Callable] = None):
        super().__init__()
        self.rows = rows
        self.pack_of = pack_of
        self.mode, self.query, self.kw = "gift", "", ALL
        self.sel = 0
        self.shown: List[dict] = []
        self.pconds = list(persondata.CONDITIONS) + list(persondata.KEYWORD_CONDITIONS)
        self.pcond = ""
        self.history: List[dict] = []  # 이동 기록 (뒤로 가기). 최대 HISTORY_MAX 단계
        self.scroll_y = 0.0  # 목록의 현재 스크롤 (QML 이 알려 준다)
        self.scroll_to = 0.0
        self.scroll_seq = 0  # 올라가면 QML 이 scroll_to 로 목록을 되돌린다
        self.stage_idx: dict = {}
        self.combo_open: set = set()
        self.alpha = ALPHA_DEFAULT
        self.translucent = True  # 반투명(켬: 뒤가 비치고 배경 슬라이더로 조절) / 끔: 완전 불투명
        self.model = ItemModel()
        self._d: dict = {}
        self._refresh()

    # ---- 보여 줄 값 ----
    def _label(self, r: dict) -> dict:
        tier = "EX" if r.get("kind") == "EX" else ROMAN.get(r["grade"], "")
        return {"name": r["name"], "tier": tier, "kw": r["keyword"] or "", "color": KW_COLOR.get(r["keyword"], ""), "img": gift_url(r["name"], r["keyword"] or "")}

    def _refresh(self, keep: bool = False) -> None:
        if self.mode == "gift":
            self.shown = search(self.rows, self.query, self.kw)
        if not keep:
            self.sel = 0
        self._build()

    def _build(self) -> None:
        d = {"alpha": self.alpha, "translucent": self.translucent, "mode": self.mode, "query": self.query, "kw": self.kw, "kws": [ALL] + keywords(self.rows),
             "canBack": bool(self.history), "backLabel": self.history[-1]["label"] if self.history else "",
             "scrollSeq": self.scroll_seq, "scrollY": self.scroll_to}
        if self.mode == "gift":
            self.sel = min(self.sel, max(0, len(self.shown) - 1))
            self.model.set_rows([self._label(r) for r in self.shown])
            d["count"] = f"{len(self.shown)}개"
            d["detail"] = self._gift_detail(self.shown[self.sel]) if self.shown else {"empty": "맞는 기프트가 없어요"}
        else:
            self.sel = min(self.sel, max(0, len(self.pconds) - 1))
            self.model.set_rows([{"name": c, "tier": "", "kw": f"인격 {len(persondata.members(c))}개", "color": KW_COLOR.get(c, ""), "img": ""} for c in self.pconds])
            d["count"] = f"{len(self.pconds)}개"
            d["detail"] = self._persona_detail(self.pconds[self.sel]) if self.pconds else {"empty": "고를 조건이 없어요"}
        d["sel"] = self.sel
        self._d = d

    def _ref(self, name: str, kw: str = "") -> dict:
        return {"name": name, "img": gift_url(name, kw)}

    def _gift_detail(self, r: dict) -> dict:
        kind = r.get("kind", "합성")
        tier = "EX" if kind == "EX" else ROMAN.get(r["grade"], "")
        out: dict = {"name": r["name"], "title": f"{tier} {r['name']}".strip(), "img": gift_url(r["name"], r["keyword"] or ""), "kind": kind, "sections": []}
        meta = []
        head = r["keyword"] or (kind if kind != "합성" else "")
        if head:
            meta.append({"text": head, "color": KW_COLOR.get(head, "")})
        enh = {"가능": "강화 가능", "불가": "강화 불가"}.get(r.get("enh", ""), "")
        if enh:
            meta.append({"text": enh, "color": ""})
        if (kind == "특수팩" or r.get("extreme")) and r.get("pack"):
            meta.append({"text": f"{r['pack']} 한정", "color": ""})
        elif r.get("pack"):
            meta.append({"text": r["pack"], "color": ""})
        if r["limit"]:
            import re
            lim = re.sub(r"'([^'\n]+)'", r"\1", r["limit"]).strip()
            if lim and lim not in [m["text"] for m in meta]:
                meta.append({"text": lim, "color": ""})
        out["meta"] = meta
        fc = persondata.formation_condition(r.get("effect") or "")
        out["formation"] = f"편성 조건: {fc[0]} 인격 {fc[1]}명 이상" if fc else ""
        cond = persondata.condition_of_gift(r["name"]) or persondata.condition_from_effect(r.get("effect") or "")
        out["personaCond"] = cond if cond and persondata.members(cond) else ""
        sec = out["sections"]

        def effect(text: str, key: str) -> dict:
            stages = effectstages.split_stages(text)
            if not stages:
                return {"type": "effect", "key": key, "labels": [], "body": effectstages.plain_text(text).strip(), "html": rich(effectstages.plain_text(text).strip()), "cur": 0}
            i = self.stage_idx.get((r["name"], key), 0)
            i = i if 0 <= i < len(stages) else 0
            body = "\n".join(p.strip() for p in stages[i][1].split("\n") if p.strip())
            return {"type": "effect", "key": key, "labels": [s[0] for s in stages], "body": body, "html": rich(body), "cur": i}

        def status_kw(row: dict) -> None:
            if row.get("kw"):
                sec.append({"type": "kwlist", "title": "전용 키워드", "items": [{"name": n, "desc": ds.replace("\n", "  ")} for n, ds in row["kw"]]})

        by_name = {x["name"]: x for x in self.rows}
        if kind == "히든":
            sec.append({"type": "head", "text": "효과"})
            sec.append(effect(r["effect"] or "-", r["name"]))
            self._combos(r, sec)
            return out
        if kind in ("특수팩", "일반", "EX") and r["effect"] and not (r.get("curse_to") or r.get("curse_from")):
            sec.append({"type": "head", "text": "효과"})
            sec.append(effect(r["effect"], r["name"]))
            status_kw(r)
        if kind != "합성" and (r.get("curse_to") or r.get("curse_from")):
            if r["effect"]:
                sec.append({"type": "head", "text": "효과"})
                sec.append(effect(r["effect"], r["name"]))
                status_kw(r)
            other = by_name.get(r.get("curse_to") or r.get("curse_from") or "")
            if other is not None:
                sec.append({"type": "head", "text": "저주 해제 후 바뀌는 기프트" if r.get("curse_to") else "이 기프트로 바뀌기 전 (저주 상태)"})
                sec.append({"type": "refs", "items": [dict(self._ref(other["name"], other["keyword"]), text=f"{ROMAN.get(other['grade'], '')} {other['name']}".strip())]})
                if r.get("curse_to") and other["effect"]:
                    sec.append(effect(other["effect"], other["name"]))
                    status_kw(other)
        if kind != "합성":
            self._combos(r, sec)
            users = used_in(r["name"], self.rows)
            if users:
                sec.append({"type": "head", "text": "합성 재료로 쓰이는 곳"})
                sec.append({"type": "refs", "items": [dict(self._ref(u["name"], u["keyword"]), text=f"{ROMAN.get(u['grade'], '')} {u['name']}".strip()) for u in users]})
            return out
        sec.append({"type": "head", "text": "조합식"})
        if r["recipe"]:
            kw_of = {x["name"]: x["keyword"] for x in self.rows}
            sec.append({"type": "recipe", "tokens": [{"kind": k, "text": p, "img": gift_url(p, kw_of.get(p) or "") if k == "name" else ""} for k, p in recipe_tokens(r, self.rows)]})
            self._packs(r, sec)
        else:
            sec.append({"type": "text", "text": "조합식 없음 (직접 얻거나 강화 상점에서 합성)"})
        sec.append({"type": "head", "text": "효과"})
        sec.append(effect(r["effect"] or "-", r["name"]))
        if r["kw"]:
            sec.append({"type": "kwlist", "title": "전용 키워드", "items": [{"name": n, "desc": ds.replace("\n", "  ")} for n, ds in r["kw"]]})
        self._combos(r, sec)
        return out

    def _packs(self, r: dict, sec: list) -> None:
        if not self.pack_of:
            return
        groups: dict = {}
        for name in r["recipe"]:
            try:
                packs = self.pack_of(name)
            except Exception:  # noqa: BLE001
                packs = []
            for pack_name, _cover in packs:
                groups.setdefault(pack_name, []).append(name)
        if groups:
            sec.append({"type": "packs", "items": [
                {"pack": p, "cover": pack_url(p), "gifts": [{"name": n, "img": gift_url(n)} for n in g]} for p, g in groups.items()]})

    def _combos(self, r: dict, sec: list) -> None:
        try:
            from .. import giftcombos
        except ImportError:
            return
        # 조합 추천(giftcombos)은 Tk 판과 같은 자료지만 보여 주는 방식이 달라, 이 시험판에서는 아직 옮기지 않았다.

    def _persona_detail(self, cond: str) -> dict:
        groups = persondata.by_sinner(cond)
        n = sum(len(g[2]) for g in groups)
        notes = []
        if cond == "탄환 획득·소모":
            notes.append("장착한 E.G.O 와 관계없이 이 인격이면 탄환을 쓰는 인격으로 셉니다. 한 인격은 한 명으로만 셉니다.")
        if cond in persondata.KEYWORD_CONDITIONS:
            notes.append("기본 키워드나 조건부 키워드로 이 키워드를 가진 인격입니다. 도감에 등록된 인격과 키워드만 나옵니다.")
        gl = []
        for no, sname, ids in groups:
            people = []
            for pid in ids:
                cs = []
                for c in persondata.CONDITIONAL.get(pid, ()):
                    if cond in persondata.KEYWORD_CONDITIONS and c.keyword != cond:
                        continue
                    cs.append(f"조건부 {c.keyword} ※ {c.when}")
                people.append({"name": persondata.NAMES[pid], "kws": [{"text": k, "color": KW_COLOR.get(k, "")} for k in persondata.base_keywords(pid)], "conds": cs})
            gl.append({"sinner": sname, "people": people})
        return {"title": cond, "meta": f"수감자 {len(groups)}명, 인격 {n}개", "notes": notes, "groups": gl}

    # ---- QML 로 내보내기 ----
    @Property("QVariantMap", notify=changed)
    def d(self):  # noqa: D401
        return self._d

    @Property(QObject, constant=True)
    def items(self):
        return self.model

    def _emit(self) -> None:
        self._build()
        self.changed.emit()

    @Slot(str)
    def setQuery(self, text):
        self.query = text
        self._refresh()
        self.changed.emit()

    @Slot(str)
    def setKeyword(self, kw):
        self.kw = kw
        self._refresh()
        self.changed.emit()

    @Slot(int)
    def select(self, i):
        self.sel = i
        self._emit()

    @Slot(str, int)
    def pickStage(self, key, i):
        if self.mode == "gift" and self.shown:
            self.stage_idx[(self.shown[self.sel]["name"], key)] = i
            self._emit()

    # ---- 이동 기록 ----
    def _snap(self) -> dict:
        name = self.shown[self.sel]["name"] if self.mode == "gift" and self.shown and self.sel < len(self.shown) else ""
        label = name if self.mode == "gift" else self.pcond
        return {"mode": self.mode, "query": self.query, "kw": self.kw, "pcond": self.pcond,
                "name": name, "sel": self.sel, "scroll": self.scroll_y, "label": label}

    def _push(self) -> None:
        self.history.append(self._snap())
        del self.history[:-HISTORY_MAX]

    @Slot(float)
    def noteScroll(self, y):
        self.scroll_y = max(0.0, float(y))

    @Slot(str)
    def gotoGift(self, name):
        cur = self._snap()
        if not (cur["mode"] == "gift" and cur["query"] == name and cur["kw"] == ALL and cur["name"] == name):
            self._push()
        self.mode, self.query, self.kw = "gift", name, ALL
        self._refresh()
        for i, r in enumerate(self.shown):
            if r["name"] == name:
                self.sel = i
        self._emit()

    @Slot(str)
    def setMode(self, mode):
        if mode == self.mode:
            return
        self.mode = mode
        self.history.clear()
        if mode == "gift":
            self._refresh(keep=True)
        else:
            self.sel = self.pconds.index(self.pcond) if self.pcond in self.pconds else 0
            self._emit()
            return
        self.changed.emit()

    @Slot(str)
    def openPersona(self, cond):
        if self.mode == "gift" and self.shown:
            self._push()
        self.mode = "persona"
        self.pcond = cond
        self.sel = self.pconds.index(cond) if cond in self.pconds else 0
        self._emit()

    @Slot()
    def goBack(self):
        """한 단계 뒤로: 검색어·필터·선택·목록 스크롤까지 그때 모습으로."""
        if not self.history:
            return
        s = self.history.pop()
        self.mode, self.query, self.kw, self.pcond = s["mode"], s["query"], s["kw"], s["pcond"]
        if self.mode == "gift":
            self.shown = search(self.rows, self.query, self.kw)
            self.sel = s["sel"]
            for i, r in enumerate(self.shown):
                if r["name"] == s["name"]:
                    self.sel = i
        else:
            self.sel = self.pconds.index(self.pcond) if self.pcond in self.pconds else 0
        self.scroll_y = self.scroll_to = s["scroll"]
        self.scroll_seq += 1
        self._emit()

    back = goBack
    @Slot(float)
    def setAlpha(self, a):
        self.alpha = max(ALPHA_MIN, min(1.0, float(a)))
        self._emit()
        self.prefsChanged.emit("alpha", self.alpha)

    @Slot(bool)
    def setTranslucent(self, on):
        """반투명 켬/끔. 끄면 배경이 완전 불투명이 된다. 저장된 배경 알파(self.alpha)는 그대로 둬서 다시 켜면 돌아온다.
        Windows 유리(아크릴) 효과는 쓰지 않는다 - 창 투명도는 이 값과 면별 알파만으로 정해진다."""
        self.translucent = bool(on)
        self._emit()
        self.prefsChanged.emit("translucent", self.translucent)

    @Slot(str, "QVariant")
    def setPref(self, key, val):
        self.prefsChanged.emit(key, val)


def make_bridge_from_repo(repo) -> DexBridge:
    from ..giftcatalog import from_repo
    from ..repository import normalize
    from ..synthdata import SYNTH

    def pack_of(name: str):
        key = normalize(name.rstrip("+"))
        if any(normalize(r["name"]) == key for r in SYNTH) or any(normalize(g.name.rstrip("+")) == key for g in repo.general):
            return []
        out, seen = [], set()
        for p in repo.packs:
            if any(normalize(g.name.rstrip("+")) == key for g in p.gifts):
                base = p.pack_name.replace(" BokGak", "").strip()
                if base not in seen:
                    seen.add(base)
                    out.append((base, None))
        return out

    return DexBridge(from_repo(repo), pack_of)


def cover_loader(repo):
    """팩 이름(' BokGak' 뺀 이름) -> 표지 그림. 같은 이름의 팩이 여럿이면 표지가 있는 첫 팩."""
    from ..repository import normalize

    def cover_of(name: str):
        key = normalize(name)
        for p in repo.packs:
            if normalize(p.pack_name.replace(" BokGak", "").strip()) == key:
                img = repo.load_pack_cover(p)
                if img is not None:
                    return img
        return None
    return cover_of


def icon_loader(repo):
    from ..repository import normalize

    def icon_of(name: str):
        img = egoicons.load(name)
        if img is not None:
            return img
        key = normalize(name)
        for p in repo.packs:
            for g in p.gifts:
                if g.icon and normalize(g.name) == key:
                    return repo.load_gift_icon(g)
        return None
    return icon_of


def _clean_prefs(raw) -> dict:
    """도감 설정 파일의 내용을 안전하게 읽는다. 형식이 틀렸거나 값이 이상하면 그 항목만 기본값으로 둔다 (옛 'acrylic' 키는 무시)."""
    pr: dict = {}
    if not isinstance(raw, dict):
        return pr
    a = raw.get("alpha")
    if isinstance(a, (int, float)) and not isinstance(a, bool) and math.isfinite(a):
        pr["alpha"] = max(ALPHA_MIN, min(1.0, float(a)))
    if isinstance(raw.get("translucent"), bool):
        pr["translucent"] = raw["translucent"]
    return pr


def attach_prefs(br: DexBridge, prefs_path: Optional[Path]) -> dict:
    """배경 알파 · 반투명 설정을 파일에 저장하고 불러온다 (설정 파일은 메인 앱만 쓰므로 도감 전용 작은 파일)."""
    pr: dict = {}
    if prefs_path is not None:
        try:
            pr = _clean_prefs(json.loads(Path(prefs_path).read_text(encoding="utf-8")))
        except (OSError, ValueError, RecursionError):  # 없거나 읽을 수 없거나 JSON 이 아님 (UnicodeDecodeError 는 ValueError 계열)
            pr = {}
    br.alpha = pr.get("alpha", ALPHA_DEFAULT)
    br.translucent = pr.get("translucent", True)

    def save_pref(key, val):
        pr[key] = val
        if prefs_path is not None:
            try:
                Path(prefs_path).write_text(json.dumps(pr), encoding="utf-8")
            except OSError:
                pass
    br.prefsChanged.connect(save_pref)
    br._emit()
    return pr


def main(argv=None) -> int:
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    from ..paths import data_dir
    from ..repository import PackRepository
    argv = list(sys.argv[1:] if argv is None else argv)
    app = QGuiApplication(sys.argv[:1])
    repo = PackRepository(data_dir())
    from PySide6.QtGui import QColor, QSurfaceFormat
    fmt = QSurfaceFormat()
    fmt.setAlphaBufferSize(8)
    QSurfaceFormat.setDefaultFormat(fmt)
    view = QQuickView()
    view.setColor(QColor(0, 0, 0, 0))  # 창 전체 opacity 는 건드리지 않는다. 배경 면마다 알파를 따로 준다
    view.engine().addImageProvider("gift", GiftImages(icon_loader(repo)))
    view.engine().addImageProvider("pack", PackImages(cover_loader(repo)))
    view.engine().addImportPath(str(QML_DIR.parent))
    br = make_bridge_from_repo(repo)
    attach_prefs(br, Path(data_dir()).parent / "dex_qml.json")
    if "--query" in argv:
        br.setQuery(argv[argv.index("--query") + 1])
    view.rootContext().setContextProperty("bridge", br)
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(str(QML_DIR / "GiftDexMain.qml")))
    if view.status() == QQuickView.Error:
        for e in view.errors():
            print(e.toString(), file=sys.stderr)
        return 2
    view.setTitle("도감")
    w, h = 1120, 700
    if "--size" in argv:
        w, h = (int(x) for x in argv[argv.index("--size") + 1].split("x"))
    view.resize(w, h)
    view.show()
    if "--alpha" in argv:
        br.setAlpha(float(argv[argv.index("--alpha") + 1]))
    if "--shot" in argv:
        out = argv[argv.index("--shot") + 1]
        QTimer.singleShot(1500, lambda: (view.grabWindow().save(out), app.quit()))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
