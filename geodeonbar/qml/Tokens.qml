pragma Singleton
import QtQuick

// 거던바 PC 차세대 UI 디자인 토큰 (Dark Luxury / Soft Neumorphism). 색·크기·시간은 여기서만 정한다.
QtObject {
    // 색 (따뜻한 흑갈색 + 금색): 본문 글자 명암비는 모두 4.5:1 이상 (tools/contrast_check.py 로 다시 계산)
    readonly property color bg: "#151310"
    readonly property color card: "#24201B"
    readonly property color raised: "#342B22"      // 돌출된 표면 (버튼·콤보·검색창의 기본 면)
    readonly property color inset: "#1B1814"       // 파인 표면 (입력창)
    readonly property color bronze: "#8A6D45"
    readonly property color gold: "#E5B86B"
    readonly property color champagne: "#F0D6A3"
    readonly property color text: "#F2E8D8"
    readonly property color sub: "#B5A998"
    readonly property color bad: "#E58C73"
    readonly property color ok: "#8FBF7A"
    readonly property color line: "#3A342B"
    // 도감 면 색 (카드 그라디언트·홈·스크롤바). 값은 위 카드·돌출면과 같은 갈색 계열
    readonly property color track: "#2D2822"       // 슬라이더 홈
    readonly property color thumb: "#413A30"       // 스크롤바 손잡이
    readonly property color cardTop: "#2D2822"
    readonly property color cardBot: "#201C17"
    readonly property color cardHoverTop: "#38322A"
    readonly property color cardHoverBot: "#27231D"
    readonly property color cardOnTop: "#44381F"   // 선택된 카드
    readonly property color cardOnBot: "#32291A"
    // 단추·콤보·입력창 면 (위 raised 가 그라디언트 위쪽)
    readonly property color raisedBot: "#2B241D"
    readonly property color raisedHoverTop: "#3E3429"
    readonly property color raisedHoverBot: "#322A22"
    readonly property color onTop: "#4A3C25"       // 켜진 단추·고른 목록 줄
    readonly property color onBot: "#3A2F1D"
    readonly property color rowHover: "#382F25"    // 목록 줄 마우스 오버
    readonly property color fieldLine: "#8B765D"   // 입력창 테두리
    // 모양
    readonly property int cardRadius: 12
    readonly property int btnRadius: 8
    readonly property int pad: 14
    readonly property int gap: 12
    readonly property int anim: 150                // 마우스 오버·선택 전환 (120~180ms)
    readonly property string font: "Malgun Gothic"
    readonly property int fs: 13
}
