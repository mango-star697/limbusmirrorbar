# 거던바 PC (Geodeonbar PC)

림버스 컴퍼니 거울 던전에서 **테마팩별 고유 에고기프트를 이미 먹었는지** 게임 화면 위에 띄워 주는 오버레이의 **Windows PC 포팅**입니다.
원작: [dbsyhz/Geodeonbar](https://github.com/dbsyhz/Geodeonbar) (안드로이드 앱). 인식 로직·데이터(packs.json, 아이콘)는 원작 것을 그대로 가져왔어요.

## 사용법
1. `Geodeonbar.exe` 실행 (작은 컨트롤 창이 뜹니다)
2. 림버스 컴퍼니를 **창모드 또는 테두리 없는 창모드**로 실행 (독점 전체화면에서는 오버레이가 안 보일 수 있음)
3. 거울 던전에 들어가면 게임 화면 왼쪽에 고유 기프트 아이콘이 뜨고, 먹은 기프트는 **빨간색**으로 표시됩니다.

자동으로 인식하는 화면: `E.G.O 기프트 관측`(시작 기프트 3개), `N층 탐사 중`(층·팩 이름), `E.G.O 기프트를 획득했습니다`(획득 팝업), 보유 기프트 목록.

| 버튼 | 설명 |
|---|---|
| 새 판 초기화 | 새 런을 시작할 때 누르기 (획득 기록 초기화) |
| 미리보기 | 오버레이 모양을 4초간 미리 표시 |
| JSON 다시 로드 | `LimbusOverlay/packs.json`, `icons/` 를 직접 고친 뒤 반영 |
| 데이터 업데이트 | 원작 저장소의 최신 packs.json·아이콘을 내려받아 갱신 |
| 개선된 거던바 받기 | GitHub Releases 의 최신 거던바를 받아 **SHA-256 확인 후** 바꾸고 다시 켜 줌 (설정·데이터 유지). GitHub Actions 로 빌드한 exe 에서만 동작 |
| 현재 화면 진단 저장 | 인식이 이상할 때: 현재 화면 + 인식 영역 + OCR 결과를 `diagnostics/` 에 저장 |

## 요구사항
- Windows 10/11, **한국어 OCR 언어 팩** (한국어 Windows는 보통 설치돼 있음. 없으면 설정 > 시간 및 언어 > 언어 및 지역 > 한국어 > 언어 옵션)
- 화면 내용만 읽습니다 (게임 메모리·파일은 건드리지 않음). 오버레이는 클릭이 그대로 통과하고 캡처에서도 제외됩니다.

## exe 만드는 법
**A. GitHub Actions (PC에 파이썬이 없어도 됨)**
1. 이 폴더 전체를 본인 GitHub 저장소에 올리기 (`.github` 폴더 포함)
2. 저장소의 Actions 탭 > `build-exe` > Run workflow
3. 끝나면 Artifacts 의 `Geodeonbar-win64` (zip) 다운로드 → 압축 풀고 `Geodeonbar.exe` 실행

**B. 내 PC에서 직접**: 파이썬 3.12 설치 후 `build.bat` 더블클릭 → `dist\Geodeonbar\Geodeonbar.exe`

파이썬으로 바로 실행하려면 `run_from_source.bat`.
exe 는 폴더째(`_internal`, `LimbusOverlay` 포함) 보관하세요. 첫 실행 때 Windows Defender 경고가 뜰 수 있어요 (서명 안 된 PyInstaller 프로그램의 흔한 현상).

## 릴리스 / 신뢰 검증
**배포자(저장소 주인)**
1. `geodeonbar/__init__.py` 의 `__version__` 을 올리고 커밋
2. `git tag v0.1.1 && git push --tags` → Actions 가 자동으로 테스트 → exe 빌드 → `SHA256SUMS.txt` 생성 → **빌드 증명(attestation)** → Release 업로드
3. 공식 배포 경로는 **이 저장소의 Releases 하나뿐**이라고 안내하세요. (빌드 증명은 공개 저장소에서 무료)

**사용자 (받은 파일 확인)**
- 해시: `certutil -hashfile Geodeonbar-win64.zip SHA256` → Release 의 `SHA256SUMS.txt` 와 같은지
- 빌드 증명: `gh attestation verify Geodeonbar-win64.zip --repo 소유자/저장소` → "이 저장소의 워크플로로 빌드됨" 확인
- 앱 안의 `개선된 거던바 받기` 버튼은 같은 릴리스의 해시와 일치할 때만 교체합니다. 다만 해시를 같은 릴리스에서 받기 때문에, 저장소 계정이 탈취된 경우까지는 막지 못해요 → 의심되면 위 `gh attestation verify` 로 직접 확인하세요.
- 코드 서명이 없어 SmartScreen 경고가 뜨는 것은 정상입니다.

## 인식이 잘 안 될 때
`현재 화면 진단 저장` 을 누르면 `diagnostics/` 에 `_frame.png`(화면), `_rois.png`(인식 영역 표시), `_ocr.txt`(영역별 OCR 결과)가 저장됩니다. 던전 맵 / 시작 기프트 관측 / 획득 팝업 / 보유 목록 화면에서 하나씩 저장해 두면 영역 비율을 보정하기 쉬워요.
스크린샷 한 장으로도 `Geodeonbar.exe --image 스크린샷.png` 로 같은 진단 파일을 만들 수 있습니다.

## 원작과 달라진 점
- 캡처: MediaProjection → `mss` 로 림버스 창(클라이언트 영역) 캡처. 창은 **프로세스 이름(`LimbusCompany.exe`) 또는 창 제목으로 자동 검색**하고(여러 개면 가장 큰 창), 못 찾으면 주 모니터 전체를 캡처. 컨트롤 창 아래쪽에 '캡처: 프로세스 LimbusCompany.exe (1920x1080)' 처럼 어떤 창을 잡았는지 표시됨. exe 이름이 다르면 `LimbusOverlay/settings.json` 의 `process_names` 를 수정
- OCR: ML Kit → Windows 내장 OCR (Windows.Media.Ocr)
- 오버레이: WindowManager → tkinter 투명 창 (클릭 투과 + 캡처 제외)
- 개선: 획득 팝업이 1프레임만 잡혀도 오버레이가 갱신되도록 수정

## 라이선스 / 주의
원작 저장소에는 라이선스가 명시돼 있지 않습니다. 개인 사용은 괜찮지만, 이 포팅본을 공개 배포하려면 원작자(dbsyhz)에게 먼저 허락을 받으세요. 게임 아이콘 등 자산의 권리는 Project Moon 에 있습니다.
