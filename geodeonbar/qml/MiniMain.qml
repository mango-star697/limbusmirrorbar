import QtQuick
import QtQuick.Window
import "."

// 미니 오버레이: 층 / 난이도 / 팩 / 진행 시간 / 보유 기프트 / 키워드별 개수. 배경 면에만 알파를 주고 글자·아이콘은 100%.
Item {
    id: root
    readonly property var d: bridge.d
    readonly property real a: d.alpha
    property bool settingsOpen: false
    property real now: 0
    readonly property real shown: d.elapsed + (d.running ? now : 0)
    function fmt(sec) {
        var s = Math.floor(sec), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60
        return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m + ":" + (r < 10 ? "0" : "") + r
    }
    Connections { target: bridge; function onChanged() { root.now = 0 } }
    Timer { interval: 1000; repeat: true; running: root.d.running && !root.d.collapsed; onTriggered: root.now += 1 }

    Rectangle {  // 본체
        anchors.fill: parent; anchors.margins: 1
        radius: 16
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.rgba(0.125, 0.13, 0.125, root.a) }
            GradientStop { position: 1; color: Qt.rgba(0.082, 0.086, 0.082, root.a) }
        }
        border.width: 1; border.color: Qt.rgba(0.94, 0.84, 0.64, 0.10)
        Rectangle {  // 상단 하이라이트
            x: 16; y: 1; width: parent.width - 32; height: 1
            gradient: Gradient { orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: 0.5; color: Qt.rgba(0.94, 0.84, 0.64, 0.30) }
                GradientStop { position: 1; color: "transparent" } }
        }

        // ---- 이동: 본체 어디든 끌면 창이 움직인다 (버튼·슬라이더 등은 위에 있어 따로 동작) ----
        MouseArea {
            id: dragArea
            anchors.fill: parent; z: -1; acceptedButtons: Qt.LeftButton
            property point g0; property point w0
            onPressed: (m) => { g0 = mapToGlobal(m.x, m.y); w0 = Qt.point(Window.window.x, Window.window.y) }
            onPositionChanged: (m) => {
                if (!pressed) return
                var g = mapToGlobal(m.x, m.y)
                Window.window.x = Math.round(w0.x + g.x - g0.x)
                Window.window.y = Math.round(w0.y + g.y - g0.y)
            }
        }

        // ---- 머리줄 ----
        Item {
            id: head
            x: 12; y: 6; width: parent.width - 24; height: 30
            Text { x: 0; anchors.verticalCenter: parent.verticalCenter; text: "GEODEONBAR MINI"; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 13; font.letterSpacing: 0.5 }
            Row {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 4
                Repeater {
                    model: [
                        { t: "📌", on: root.d.topmost, tip: "항상 위", act: 0 },
                        { t: "⚙", on: root.settingsOpen, tip: "설정", act: 1 },
                        { t: root.d.collapsed ? "▢" : "–", on: false, tip: "접기/펼치기", act: 2 },
                        { t: "×", on: false, tip: "닫고 전체 보기", act: 3 }
                    ]
                    Rectangle {
                        required property var modelData
                        width: 26; height: 24; radius: 7
                        color: hm.containsMouse ? "#34352F" : "transparent"
                        Behavior on color { ColorAnimation { duration: Tokens.anim } }
                        Text { anchors.centerIn: parent; text: modelData.t; font.pixelSize: modelData.act === 0 ? 12 : 15; color: modelData.on ? Tokens.gold : Tokens.sub; font.family: Tokens.font }
                        MouseArea { id: hm; anchors.fill: parent; hoverEnabled: true
                            onClicked: { if (modelData.act === 0) bridge.setTopmost(!root.d.topmost); else if (modelData.act === 1) root.settingsOpen = !root.settingsOpen
                                else if (modelData.act === 2) bridge.setCollapsed(!root.d.collapsed); else bridge.goFull() } }
                    }
                }
            }
        }
        Rectangle { x: 12; y: 37; width: parent.width - 24; height: 1; color: Tokens.line; visible: !root.d.collapsed }

        // ---- 접힌 줄: 층 + 시간 ----
        Row {
            visible: root.d.collapsed
            x: 14; y: 34; spacing: 10
            Text { text: "F" + root.d.floorText; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
            Text { text: root.fmt(root.shown); color: Tokens.text; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
            Text { text: root.d.pack; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12; elide: Text.ElideRight }
        }

        // ---- 본문 ----
        Item {
            visible: !root.d.collapsed && !root.settingsOpen
            x: 12; y: 44; width: parent.width - 24; height: parent.height - 56
            Row {
                id: top
                spacing: 10; height: 62
                Rectangle {
                    width: 62; height: 62; radius: 12; color: Qt.rgba(0.17, 0.17, 0.15, Math.min(1, root.a + 0.1)); border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.04)
                    Column { anchors.centerIn: parent; spacing: 0
                        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "FLOOR"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 10 }
                        Text { anchors.horizontalCenter: parent.horizontalCenter; text: root.d.floorText; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 26; font.bold: true } }
                }
                Column {
                    width: parent.parent.width - 72; spacing: 2; anchors.verticalCenter: parent.verticalCenter
                    Text { text: root.d.hasState ? root.d.difficulty : "대기 중"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 11; visible: text !== "" }
                    Text { width: parent.width; text: root.d.pack || "팩 정보 없음"; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 15; font.bold: true; elide: Text.ElideRight }
                    Text { text: "⏱ " + root.fmt(root.shown); color: Tokens.text; font.family: Tokens.font; font.pixelSize: 17; font.bold: true }
                }
            }
            Rectangle {
                id: gifts
                y: top.height + 6; width: parent.width; height: 74; radius: 12
                color: Qt.rgba(0.14, 0.145, 0.135, Math.min(1, root.a + 0.05)); border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.04)
                Text { x: 10; y: 5; text: "보유 기프트"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 11 }
                Text { anchors { right: parent.right; rightMargin: 10 } y: 3; text: root.d.total + "개"; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
                Row {
                    x: 8; y: 24; spacing: 4
                    Repeater {
                        model: root.d.kws
                        Column {
                            required property var modelData
                            width: (gifts.width - 16 - 24) / 7; spacing: 1
                            Rectangle { width: parent.width; height: 26; radius: 7; color: Qt.rgba(1, 1, 1, 0.04); border.width: 1; border.color: Qt.rgba(Qt.color(modelData.color).r, Qt.color(modelData.color).g, Qt.color(modelData.color).b, 0.35)
                                Text { anchors.centerIn: parent; text: modelData.count; color: modelData.color; font.family: Tokens.font; font.pixelSize: 13 } }
                            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: modelData.name; color: modelData.color; font.family: Tokens.font; font.pixelSize: 10 }
                        }
                    }
                }
            }
            Row {
                y: top.height + gifts.height + 12; spacing: 8; width: parent.width
                Repeater {
                    model: [{ t: "📖  기프트 도감", act: 0 }, { t: "⤢  전체 보기", act: 1 }]
                    Rectangle {
                        required property var modelData
                        width: (parent.width - 8) / 2; height: 32; radius: 10
                        color: bm.containsMouse ? Qt.rgba(0.2, 0.2, 0.18, Math.min(1, root.a + 0.1)) : Qt.rgba(0.16, 0.165, 0.15, Math.min(1, root.a + 0.1))
                        Behavior on color { ColorAnimation { duration: Tokens.anim } }
                        Text { anchors.centerIn: parent; text: modelData.t; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 12; font.bold: true }
                        MouseArea { id: bm; anchors.fill: parent; hoverEnabled: true; onClicked: modelData.act === 0 ? bridge.openDex() : bridge.goFull() }
                    }
                }
            }
        }

        // ---- 설정 ----
        Column {
            visible: !root.d.collapsed && root.settingsOpen
            x: 14; y: 46; width: parent.width - 28; spacing: 10
            Row { spacing: 8
                Text { text: "투명도"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter }
                Item { id: sl; width: parent.parent.width - 110; height: 24
                    readonly property real v: (root.a - 0.35) / 0.65
                    Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 6; radius: 3; color: "#30312B"; Rectangle { width: parent.width * sl.v; height: 6; radius: 3; color: Tokens.bronze } }
                    Rectangle { x: (sl.width - 14) * sl.v; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; radius: 7; color: Tokens.champagne }
                    MouseArea { anchors.fill: parent; function setv(mx) { bridge.setAlpha(0.35 + 0.65 * Math.max(0, Math.min(1, mx / width))) }
                        onPressed: (m) => setv(m.x); onPositionChanged: (m) => { if (pressed) setv(m.x) } } }
                Text { text: Math.round(root.a * 100) + "%"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter }
            }
            Row { spacing: 8
                Rectangle { width: 150; height: 30; radius: 9; color: root.d.clickthrough ? "#4A3C25" : "#2A2B28"; border.width: 1; border.color: root.d.clickthrough ? Tokens.bronze : Qt.rgba(1, 1, 1, 0.05)
                    Text { anchors.centerIn: parent; text: root.d.clickthrough ? "클릭 통과 켜짐" : "클릭 통과 꺼짐"; color: root.d.clickthrough ? Tokens.champagne : Tokens.text; font.family: Tokens.font; font.pixelSize: 12 }
                    MouseArea { anchors.fill: parent; onClicked: bridge.setClickThrough(!root.d.clickthrough) } }
                Text { anchors.verticalCenter: parent.verticalCenter; width: 150; wrapMode: Text.Wrap; text: "켜면 클릭이 게임으로 통과합니다. " + root.d.hotkey + " 로 풀 수 있습니다."; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 10 }
            }
        }

        // ---- 크기 조절 손잡이 ----
        Item {
            visible: !root.d.collapsed
            anchors { right: parent.right; bottom: parent.bottom } width: 18; height: 18
            Canvas { anchors.fill: parent; onPaint: { var c = getContext("2d"); c.clearRect(0, 0, 18, 18); c.strokeStyle = "#806644"; c.lineWidth = 1.5
                c.beginPath(); c.moveTo(14, 6); c.lineTo(6, 14); c.moveTo(14, 10); c.lineTo(10, 14); c.stroke() } }
            MouseArea { anchors.fill: parent; cursorShape: Qt.SizeFDiagCursor; onPressed: Window.window.startSystemResize(Qt.RightEdge | Qt.BottomEdge) }
        }
    }
}
