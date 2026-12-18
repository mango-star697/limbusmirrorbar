# 거던바 PC — E.G.O 기프트 원본 아이콘 팩

## 구성 및 적용
- 일반 기본형 200개(EX 2개 포함), 추가 특수팩 기본형 4개, 강화형 175개, 융합 결과 61개. 총 PNG 440개(서로 다른 원본 265개).
- ZIP을 모두 **같은 작업 폴더**에 풀면 한글명 PNG와 `fusion/` 하위 폴더가 합쳐집니다. 앱 연결은 Claude가 담당합니다.
- `manifest.json`의 `assets[].filename`은 압축 내부 상대 경로입니다. `archive`는 소속 ZIP, `wiki_file_url`은 원본 PNG URL, `wiki_file_page`는 파일 설명 페이지입니다.
- 게임 이름은 `korean`으로 연결하세요. Windows 파일명 금지문자(예: 콜론)는 사용자가 승인한 전각 기호(：)로 치환했습니다. 한글 표시명은 치환하지 않았습니다.
- 강화 단계는 위키 강화 표의 실제 단계만 포함했습니다. 위키가 기본형과 같은 이미지를 쓰는 경우 원본 PNG 바이트를 그대로 복사해 `_plus`, `_plus2`로 분리했습니다. 그림 위에 강화 표시를 추가하거나 변환하지 않았습니다.
- PNG는 원본 URL의 `format=original` 응답을 그대로 기록하고, 위키 원본 크기·PNG 포맷·투명 알파 채널·SHA-256을 검증했습니다. ZIP을 풀어도 원본 바이트가 동일합니다.
- `duplicates`는 repo `LimbusOverlay/icons/`에 같은 한글 파일명이 이미 있는 항목 135개입니다. 새 ZIP에는 넣지 않았습니다. 기존 파일은 본 작업에서 변경하지 않았습니다.
- `unmatched`는 이름·파일명 불일치 또는 원본 누락을 기록합니다. 현재 1개는 위키 파일명 차이만 있는 해결된 기록이며 실제 미확보 항목은 0개입니다. 자세한 상태는 `unmatched_details`를 확인하세요. `download_failures`는 명칭은 확인했으나 원본 저장에 실패한 별도 항목 0개입니다.
- 일반(General 및 Cursed) I~V 등급과 융합 결과에 추가해, 후속 요청의 EX 2개(어떤 철학, 부)와 특수팩 IV 등급 4개를 포함했습니다. 나머지 특수팩 단독 항목은 기존 중복 목록만 조사했습니다.
- 동일 ID의 영문·한국어 게임 로컬라이즈 데이터로 우선 매칭했습니다. 누락된 일부 융합은 저장소의 고유 조합식+등급 일치 또는 일·한·영 대조표와 저장소 표기의 일치로 확인했습니다. 두 저주·축복 기프트는 림버스 거울 수첩의 영문/한글 페이지에서 등급·출현 팩·효과가 일치하는 항목으로 대조했습니다. ID가 검증되지 않은 경우 `game_id: null`을 유지합니다.

## 추가 에셋 (supplement-01)
- `ego-gift-icons-supplement-01.zip`에 후속 요청 6개를 담았습니다. 기존 ZIP 8개는 그대로 유지합니다.
- 6개 모두 게임 로컬라이즈 ID로 검증했고, 위키 원본 256×256 투명 PNG를 변경 없이 넣었습니다.
- `앙갚음 장부 : 번외`는 위키 원본 파일명에서 콜론 대신 하이픈을 사용하는 것으로 확인했습니다. `unmatched`에 차이를 기록했으나 원본은 정상 매칭 및 수록되었습니다. Windows 파일명 규칙에 따라 실제 파일은 `앙갚음 장부 ： 번외.png`입니다. 앱 표기 및 매칭은 manifest의 `korean`을 사용하세요.

## 출처 및 이용 조건
- 이미지·게임의 저작권은 Project Moon 및/또는 해당 권리자에게 있습니다. 거던바 PC는 비공식 팬 유틸리티입니다.
- 이미지 원본 및 등급 출처: [Limbus Company Wiki — List of E.G.O Gifts](https://limbuscompany.wiki.gg/wiki/List_of_E.G.O_Gifts), [Fusion](https://limbuscompany.wiki.gg/wiki/List_of_E.G.O_Gifts/Fusion), [Enhance](https://limbuscompany.wiki.gg/wiki/List_of_E.G.O_Gifts/Enhance). 이미지별 파일 페이지 및 원본 URL은 manifest에 기록했습니다.
- [위키 저작권 정책](https://limbuscompany.wiki.gg/wiki/Limbus_Company_Wiki:Copyrights)과 [라이선스 템플릿](https://limbuscompany.wiki.gg/wiki/Template:License)을 확인했습니다. 위키가 작성한 텍스트·자체 제작 콘텐츠에는 일반적으로 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)이 적용됩니다. 해당 콘텐츠를 재사용할 경우 위키/기여자 출처, 라이선스 링크, 변경 사항을 명시하고 동일 라이선스 조건을 준수해야 합니다.
- 게임 원본 이미지는 위키 자체의 공정이용 설명에 해당하며, CC BY-SA 이미지로 간주하지 않습니다. 본 팩의 PNG 재배포는 프로젝트 소유자가 2026-12-18 Project Moon의 별도 재배포 허락을 받았다고 확인한 범위에 근거합니다. 그 허락의 구체적 문서나 조건은 GPT가 독립 검증하지 않았으므로, 프로젝트 소유자가 실제 허락 조건을 유지·준수해야 합니다.
- 한글·영문명 대조: [LocalizeLimbusCompany EN](https://github.com/LocalizeLimbusCompany/LocalizeLimbusCompany/tree/main/EN), [KR](https://github.com/LocalizeLimbusCompany/LocalizeLimbusCompany/tree/main/KR), [일·한·영 용어 대조표](https://wikiwiki.jp/lcbwiki/%E4%B8%80%E8%A6%A7%E8%A1%A8/%E3%82%B2%E3%83%BC%E3%83%A0%E5%86%85%E7%94%A8%E8%AA%9E%E8%A8%80%E8%AA%9E%E5%88%A5%E4%B8%80%E8%A6%A7), [림버스 거울 수첩 영문](https://limbustrack.com/en/gifts)·[한글](https://limbustrack.com/ko/gifts), 기존 repo 합성 데이터. 게임 ID/명칭 및 등급만 연결했고 설명문을 복제하지 않았습니다.
