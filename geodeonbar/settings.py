"""사용자 설정 (투명도/아이콘 크기 등). 데이터 폴더의 settings.json 에 저장."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List


@dataclass
class Settings:
    alpha: float = 0.85
    icon_scale: float = 1.0
    ui_scale: float = 1.4  # 설정 창 글자 크기 배율
    ui_scale_user: bool = False  # 사용자가 글자 크기를 직접 골랐는가 (아니면 화면 높이에 맞춰 처음 배율을 정한다)
    overlay_side: str = "left"  # 오버레이가 붙는 쪽 (left/right)
    overlay_y: float = 0.25  # 게임 화면 높이 기준 세로 위치 (0~0.85)
    hide_when_inactive: bool = True  # 게임이 맨 앞이 아니면 오버레이 숨김
    auto_stopwatch: bool = True  # 편성 확인 화면이 사라지면 스톱워치 자동 시작
    auto_schema: bool = True  # 고난 선택 화면이 뜨면 카드 수치를 자동으로 읽어 계산기에 넣기
    auto_new_run: bool = True  # 스톱워치가 멈추거나 탐사 완료 화면이 나오면 새 판을 자동으로 시작
    startup_update_check: bool = True  # 켤 때 새 버전이 있는지 한 번 확인
    startup_pack_check: bool = True  # 켤 때 새 팩 정보가 올라왔는지 이틀에 한 번 확인
    pack_check_day: str = ""  # 마지막으로 확인한 날짜 (이틀에 한 번만)
    auto_update: bool = False  # 켤 때 개선된 거던바가 있으면 묻지 않고 받아서 바꾸기
    auto_update_tag: str = ""  # 자동으로 한 번 시도한 버전 (같은 버전을 다시 자동으로 시도하지 않는다 -> 재시작 반복 방지)
    synth_alpha: float = 0.93  # 합성 기프트 효과 창 투명도 (유리창처럼 비침)
    synth_topmost: bool = True  # 합성 기프트 효과 창을 게임 위에 항상 띄우기
    synth_glass: bool = False  # 합성 기프트 효과 창 유리 효과(Windows 11 아크릴, 실험)
    synth_glass_level: float = 0.25  # 유리 효과일 때 본문 차콜 농도 (0~0.5)
    interval: float = 0.8  # 캡처/인식 주기(초)
    window_titles: List[str] = field(default_factory=lambda: ["LimbusCompany", "Limbus Company"])
    process_names: List[str] = field(default_factory=lambda: ["LimbusCompany.exe"])  # 작업 관리자의 프로세스 이름
    monitor: int = 1  # 게임 창을 못 찾았을 때 캡처할 모니터 (1=주 모니터)
    fallback_fullscreen: bool = True
    qt_tools: bool = False  # 시험: 정가 계산기 · 레벨링 계산기 · 기프트 도감을 PySide6/QML 창(별도 프로세스 하나)으로 연다. 끄면 예전 Tkinter 창 (settings.json 에서 직접 켠다)
    qt_render: str = "auto"  # QML 그리기: auto(GPU 가속, 안 되면 자동으로 software) / software
    diag_agreed: bool = False  # 성능 진단 참여(선택). 기본은 미동의
    diag_decided: bool = False  # 동의창에서 선택을 마쳤는가 (미동의도 선택이다)
    diag_policy_version: int = 0  # 선택할 때의 수집 정책 버전. 정책 버전이 올라가면 다시 묻는다
    levelup: dict = field(default_factory=dict)  # 인격 레벨링 계산기: 마지막으로 입력한 레벨·경험치·보유 티켓·최적화 방식
    path: Path = field(default=Path("settings.json"), repr=False)

    @classmethod
    def load(cls, data_dir: Path) -> "Settings":
        path = Path(data_dir) / "settings.json"
        s = cls(path=path)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            for k, v in raw.items():
                if k != "path" and hasattr(s, k):
                    setattr(s, k, v)
        except (OSError, ValueError):
            pass
        s.alpha = min(max(float(s.alpha), 0.25), 0.95)
        s.icon_scale = min(max(float(s.icon_scale), 0.5), 3.0)
        s.ui_scale = min(max(float(s.ui_scale), 0.9), 2.6)
        s.ui_scale_user = bool(s.ui_scale_user)
        s.overlay_side = s.overlay_side if s.overlay_side in ("left", "right") else "left"
        s.overlay_y = min(max(float(s.overlay_y), 0.0), 0.85)
        s.synth_alpha = min(max(float(s.synth_alpha), 0.9), 1.0)
        s.auto_update = bool(s.auto_update)
        s.auto_update_tag = str(s.auto_update_tag or "")
        s.synth_glass = bool(s.synth_glass)
        s.synth_glass_level = min(max(float(s.synth_glass_level), 0.0), 0.5)
        s.interval = 0.8 if abs(float(s.interval) - 1.2) < 1e-9 else float(s.interval)  # 예전 기본값은 새 기본값으로
        s.interval = min(max(s.interval, 0.3), 5.0)
        s.qt_tools = bool(s.qt_tools)
        s.qt_render = s.qt_render if s.qt_render in ("auto", "software") else "auto"
        s.levelup = s.levelup if isinstance(s.levelup, dict) else {}
        s.diag_agreed, s.diag_decided = bool(s.diag_agreed), bool(s.diag_decided)
        s.diag_policy_version = int(s.diag_policy_version) if isinstance(s.diag_policy_version, int) else 0
        return s

    def save(self) -> None:
        try:
            d = asdict(self)
            d.pop("path", None)
            self.path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
