pragma Singleton
import QtQuick

// 거던바 PC 차세대 UI 디자인 토큰 (Dark Luxury / Soft Neumorphism). 색·크기·시간은 여기서만 정한다.
QtObject {
    // 색: 본문 글자 명암비는 모두 4.5:1 이상 (카드 #252624 기준: 기본 글자 ~12:1, 보조 ~6.4:1, 골드 ~7.5:1)
    readonly property color bg: "#191A19"
    readonly property color card: "#252624"
    readonly property color raised: "#30312E"      // 돌출된 표면 (버튼 등)
    readonly property color inset: "#1D1E1C"       // 파인 표면 (입력창)
    readonly property color bronze: "#806644"
    readonly property color gold: "#D6A65E"
    readonly property color champagne: "#F0D6A3"
    readonly property color text: "#E8E4DC"
    readonly property color sub: "#AAA69C"
    readonly property color bad: "#E58C73"
    readonly property color ok: "#8FBF7A"
    readonly property color line: "#33342F"
    // 모양
    readonly property int cardRadius: 12
    readonly property int btnRadius: 8
    readonly property int pad: 14
    readonly property int gap: 12
    readonly property int anim: 150                // 마우스 오버·선택 전환 (120~180ms)
    readonly property string font: "Malgun Gothic"
    readonly property int fs: 13
}
