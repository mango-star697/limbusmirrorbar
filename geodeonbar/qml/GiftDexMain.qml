import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Controls.Basic
import "."

// 기프트 도감 (QML). 왼쪽 = 검색 + 이미지 카드 목록, 오른쪽 = 상세 (목록과 분리된 패널). 선택된 카드에만 골드 강조.
Rectangle {
    id: root
    readonly property real a: bridge.d.translucent ? bridge.d.alpha : 1.0   // 전체 배경 (반투명을 끄면 완전 불투명)
    readonly property real cardA: a + (1 - a) * 0.33              // 카드 (기본 70% -> 80%)
    readonly property real panelA: a + (1 - a) * 0.60             // 상세 패널 (기본 70% -> 88%)
    color: Qt.alpha(Tokens.bg, a)                                  // 흑갈색, 면 자체의 알파만 (글자·그림은 100%)
    readonly property var d: bridge.d
    readonly property var det: bridge.d.detail
    readonly property bool wide: width >= 760
    property bool showDetail: false      // 좁은 창에서만: 목록 먼저, 카드를 고르면 상세 (← 목록으로)
    property real pendingY: -1           // 뒤로 가기로 되돌릴 목록 스크롤 (목록이 보일 때 적용)
    readonly property int scrollSeq: bridge.d.scrollSeq
    onScrollSeqChanged: { pendingY = bridge.d.scrollY; restoreTimer.restart() }
    function applyScroll() {
        if (pendingY < 0 || !lst.visible) return
        var max = Math.max(0, grid.contentHeight - grid.height)
        gslide.stop(); grid.contentY = Math.min(pendingY, max); pendingY = -1
    }
    Timer { id: restoreTimer; interval: 40; onTriggered: root.applyScroll() }
    function kwColor(c) { return c !== "" ? c : Tokens.text }

    Item {
        anchors.fill: parent; anchors.margins: 16; anchors.topMargin: 10; anchors.bottomMargin: 14
        MouseArea {  // 머리줄을 끌면 창이 움직인다 (창 틀이 없거나 가려져도 이동 가능). 버튼·슬라이더는 위에서 따로 동작
            id: dragArea
            x: 0; y: -10; width: parent.width; height: 48; z: -1; acceptedButtons: Qt.LeftButton
            property point g0; property point w0
            onPressed: (m) => { g0 = mapToGlobal(m.x, m.y); w0 = Qt.point(Window.window.x, Window.window.y) }
            onPositionChanged: (m) => {
                if (!pressed) return
                var g = mapToGlobal(m.x, m.y)
                Window.window.x = Math.round(w0.x + g.x - g0.x)
                Window.window.y = Math.round(w0.y + g.y - g0.y)
            }
            onDoubleClicked: Window.window.visibility = (Window.window.visibility === Window.Maximized ? Window.Windowed : Window.Maximized)
        }
        RowLayout {
            id: hd
            width: parent.width; height: 38; spacing: 8
            Text { text: "도감"; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 24; font.bold: true }
            Item { Layout.fillWidth: true }
            Text { text: "배경"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12; opacity: root.d.translucent ? 1 : 0.4 }
            Item {
                id: sl; objectName: "alphaSlider"; Layout.preferredWidth: 110; Layout.preferredHeight: 24
                enabled: root.d.translucent; opacity: enabled ? 1 : 0.4   // 반투명이 꺼지면 비활성(흐리게, 입력 안 받음)
                readonly property real v: (bridge.d.alpha - 0.25) / 0.75   // 저장된 값 (꺼져 있어도 손잡이는 그 자리)
                Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 6; radius: 3; color: Tokens.track
                    Rectangle { width: parent.width * sl.v; height: parent.height; radius: 3; color: Tokens.bronze } }
                Rectangle { x: (sl.width - width) * sl.v; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; radius: 7; color: Tokens.champagne; border.width: 1; border.color: Tokens.bronze }
                MouseArea { anchors.fill: parent; function setv(mx) { bridge.setAlpha(0.25 + 0.75 * Math.max(0, Math.min(1, mx / width))) }
                    onPressed: (m) => setv(m.x); onPositionChanged: (m) => { if (pressed) setv(m.x) } }
            }
            Text { text: Math.round(bridge.d.alpha * 100) + "%"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12; Layout.preferredWidth: 32; opacity: root.d.translucent ? 1 : 0.4 }
            Btn { objectName: "translucentBtn"; text: "반투명"; checked: root.d.translucent; onClicked: bridge.setTranslucent(!root.d.translucent) }
            Btn { text: "기프트"; checked: root.d.mode === "gift"; onClicked: { root.showDetail = false; bridge.setMode("gift") } }
            Btn { text: "인격 조건"; checked: root.d.mode === "persona"; onClicked: { root.showDetail = false; bridge.setMode("persona") } }
            Btn { text: "–"; onClicked: Window.window.showMinimized() }   // 창 틀이 없어 최소화·닫기를 직접 둔다
            Btn { text: "×"; onClicked: Window.window.close() }
        }
        RowLayout {
            anchors { top: hd.bottom; topMargin: 8; left: parent.left; right: parent.right; bottom: parent.bottom }
            spacing: 14
            // ---------- 목록 ----------
            Item {
                id: lst; objectName: "dexList"
                Layout.preferredWidth: root.wide ? Math.min(430, parent.width * 0.46) : parent.width
                Layout.fillHeight: true
                visible: root.wide || !root.showDetail
                onVisibleChanged: if (visible) restoreTimer.restart()
                Column {
                    id: lhead
                    width: parent.width; spacing: 8
                    Field { width: parent.width; visible: root.d.mode === "gift"; numeric: false; placeholder: "기프트 이름 · 재료 · 효과 검색 (예: IV, 화상, 합성)"; text: root.d.query; onEdited: (t) => bridge.setQuery(t) }
                    RowLayout {
                        width: parent.width; spacing: 8
                        Combo {
                            raised: true
                            Layout.fillWidth: true; visible: root.d.mode === "gift"
                            model: root.d.kws; currentIndex: Math.max(0, root.d.kws.indexOf(root.d.kw))
                            onActivated: (i) => bridge.setKeyword(root.d.kws[i])
                        }
                        Item { Layout.fillWidth: true; visible: root.d.mode !== "gift" }
                        Text { text: root.d.count; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                    }
                }
                GridView {   // 보이는 카드만 만든다 (기프트가 수백 개여도 그림·객체가 화면 분량만 메모리에 있다)
                    id: grid; objectName: "dexGrid"
                    anchors { top: lhead.bottom; topMargin: 8; left: parent.left; right: parent.right; bottom: parent.bottom }
                    clip: true; boundsBehavior: Flickable.StopAtBounds; cacheBuffer: 240
                    readonly property bool cards: root.d.mode === "gift"
                    readonly property real avail: width - 12
                    readonly property int cols: cards ? Math.max(2, Math.floor((avail + 8) / 118)) : 1
                    readonly property real cw: (avail - 8 * (cols - 1)) / cols
                    cellWidth: cw + 8; cellHeight: (cards ? cw + 36 : 40) + 8
                    model: bridge.items
                    Connections { target: bridge.items; function onModelReset() { grid.positionViewAtBeginning() } }
                    onContentYChanged: if (lst.visible && root.pendingY < 0) bridge.noteScroll(contentY)   // 이동 기록에 목록 위치를 남긴다
                    NumberAnimation { id: gslide; target: grid; property: "contentY"; duration: 160; easing.type: Easing.OutCubic }
                    WheelHandler {
                        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                        onWheel: (e) => {
                            var max = Math.max(0, grid.contentHeight - grid.height)
                            var base = gslide.running ? gslide.to : grid.contentY
                            gslide.stop(); gslide.from = grid.contentY
                            gslide.to = Math.max(0, Math.min(max, base - e.angleDelta.y * 0.6)); gslide.start()
                        }
                    }
                    ScrollBar.vertical: ScrollBar {
                        policy: grid.contentHeight > grid.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                        implicitWidth: 8
                        contentItem: Rectangle { implicitWidth: 6; radius: 3; color: parent.pressed || parent.hovered ? Tokens.bronze : Tokens.thumb }
                        background: Item {}
                    }
                    delegate: Item {
                        id: cell
                        required property string name
                        required property string tier
                        required property string kw
                        required property string img
                        required property int index
                        width: grid.cellWidth; height: grid.cellHeight
                        Rectangle {
                            id: card
                            readonly property bool on: cell.index === root.d.sel
                            width: grid.cw; height: grid.cards ? grid.cw + 36 : 40
                            radius: Tokens.cardRadius - 2
                            gradient: Gradient {
                                GradientStop { position: 0; color: Qt.alpha(card.on ? Tokens.cardOnTop : (ma.containsMouse ? Tokens.cardHoverTop : Tokens.cardTop), root.cardA) }
                                GradientStop { position: 1; color: Qt.alpha(card.on ? Tokens.cardOnBot : (ma.containsMouse ? Tokens.cardHoverBot : Tokens.cardBot), root.cardA) }
                            }
                            border.width: on ? 1 : 0; border.color: Tokens.champagne
                            Rectangle {  // 상단 빛 반사
                                x: parent.radius; y: 1; width: parent.width - parent.radius * 2; height: 1
                                gradient: Gradient { orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: "transparent" }
                                    GradientStop { position: 0.5; color: Qt.rgba(0.94, 0.84, 0.64, 0.28) }
                                    GradientStop { position: 1; color: "transparent" } }
                            }
                            Image {
                                visible: grid.cards
                                anchors { top: parent.top; topMargin: 6; left: parent.left; right: parent.right }
                                height: grid.cw - 12; source: cell.img; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true
                                sourceSize.width: 160; sourceSize.height: 160
                            }
                            Text {
                                visible: grid.cards
                                anchors { bottom: parent.bottom; bottomMargin: 4; left: parent.left; right: parent.right; leftMargin: 4; rightMargin: 4 }
                                horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                                text: (cell.tier ? cell.tier + " " : "") + cell.name
                                color: card.on ? Tokens.champagne : Tokens.text; font.family: Tokens.font; font.pixelSize: 13
                            }
                            RowLayout {
                                visible: !grid.cards
                                anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                                Text { text: cell.name; color: card.on ? Tokens.champagne : Tokens.text; font.family: Tokens.font; font.pixelSize: 13; Layout.fillWidth: true; elide: Text.ElideRight }
                                Text { text: cell.kw; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 11 }
                            }
                            MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: { bridge.select(cell.index); root.showDetail = true } }
                        }
                    }
                }
            }
            // ---------- 상세 ----------
            Card {
                objectName: "dexDetail"
                Layout.fillWidth: true; Layout.fillHeight: true; raised: true; padding: 14; alpha: root.panelA
                visible: root.wide || root.showDetail
                ScrollArea {
                    id: ds
                    anchors.fill: parent
                    Column {
                        width: ds.width - 12; spacing: 8
                        Row {
                            spacing: 8; visible: !root.wide || root.d.canBack
                            Btn { objectName: "listBtn"; visible: !root.wide; text: "← 목록으로"; onClicked: root.showDetail = false }
                            Btn { objectName: "backBtn"; visible: root.d.canBack; text: "← 뒤로" + (root.d.backLabel ? " (" + root.d.backLabel + ")" : ""); onClicked: bridge.goBack() }
                        }
                        Text { visible: root.det.empty !== undefined; text: root.det.empty || ""; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 13 }
                        // 기프트 머리말
                        Row {
                            visible: root.det.name !== undefined; spacing: 12
                            Image { width: 64; height: 64; source: root.det.img || ""; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true }
                            Column {
                                spacing: 3
                                Text { text: root.det.title || ""; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 20; font.bold: true }
                                Repeater { model: root.det.meta || []; Text { required property var modelData; text: modelData.text; color: root.kwColor(modelData.color); font.family: Tokens.font; font.pixelSize: 12 } }
                            }
                        }
                        Text { visible: (root.det.formation || "") !== ""; text: root.det.formation || ""; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 13 }
                        Btn { visible: (root.det.personaCond || "") !== ""; text: "조건에 맞는 인격 보기"; onClicked: { root.showDetail = true; bridge.openPersona(root.det.personaCond) } }
                        Repeater {
                            model: root.det.sections || []
                            Loader {
                                id: ld
                                required property var modelData
                                width: parent.width
                                sourceComponent: modelData.type === "head" ? headC : modelData.type === "effect" ? effC : modelData.type === "text" ? textC
                                    : modelData.type === "recipe" ? recipeC : modelData.type === "packs" ? packsC : modelData.type === "kwlist" ? kwC : refsC
                            }
                        }
                        // 인격 조건 상세
                        Text { visible: root.det.groups !== undefined; text: root.det.title || ""; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 20; font.bold: true }
                        Text { visible: root.det.groups !== undefined; text: root.det.meta || ""; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                        Repeater { model: root.det.notes || []; Text { required property string modelData; width: ds.width - 12; wrapMode: Text.Wrap; text: modelData; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 } }
                        Repeater {
                            model: root.det.groups || []
                            Column {
                                id: gcol
                                required property var modelData
                                width: ds.width - 12; spacing: 4
                                Text { text: gcol.modelData.sinner; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true; topPadding: 6 }
                                Repeater {
                                    model: gcol.modelData.people
                                    Column {
                                        id: pcol
                                        required property var modelData
                                        width: parent.width; spacing: 1
                                        Row {
                                            spacing: 10
                                            Text { text: pcol.modelData.name; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                                            Repeater { model: pcol.modelData.kws; Text { required property var modelData; text: modelData.text; color: root.kwColor(modelData.color); font.family: Tokens.font; font.pixelSize: 12 } }
                                        }
                                        Repeater { model: pcol.modelData.conds; Text { required property string modelData; leftPadding: 12; width: pcol.width; wrapMode: Text.Wrap; text: modelData; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 11 } }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    Component { id: headC; Text { text: modelData.text; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true; topPadding: 6 } }
    Component { id: textC; Text { width: parent.width; wrapMode: Text.Wrap; text: modelData.text; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 } }
    Component {
        id: effC
        Column {
            spacing: 6
            Row {
                visible: modelData.labels.length > 0; spacing: 6
                Repeater { model: modelData.labels; Btn { required property string modelData; required property int index; text: modelData; checked: index === parent.parent.parent.modelData.cur; onClicked: bridge.pickStage(parent.parent.parent.modelData.key, index) } }
            }
            Text { width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.45; textFormat: Text.StyledText; text: modelData.html; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
        }
    }
    Component {
        id: recipeC
        Flow {
            spacing: 6
            Repeater {
                model: modelData.tokens
                Item {
                    id: rtok
                    required property var modelData
                    width: rrow.implicitWidth; height: 40
                    Row {
                        id: rrow
                        spacing: 4
                        Image { visible: rtok.modelData.kind === "name"; width: 40; height: 40; source: rtok.modelData.img; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: rtok.modelData.text; color: rtok.modelData.kind === "name" ? Tokens.champagne : Tokens.text; font.family: Tokens.font; font.pixelSize: 13
                            font.underline: rtok.modelData.kind === "name" && rma.containsMouse }
                    }
                    MouseArea { id: rma; anchors.fill: parent; enabled: rtok.modelData.kind === "name"; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { root.showDetail = true; bridge.gotoGift(rtok.modelData.text) } }
                }
            }
        }
    }
    Component {
        id: packsC
        Column {
            spacing: 8
            Repeater {
                model: modelData.items
                Row {
                    required property var modelData
                    spacing: 10
                    Rectangle {  // 팩 표지
                        width: 64; height: 64; radius: 8; color: Tokens.inset; border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.06); clip: true
                        Image { anchors.fill: parent; anchors.margins: 2; source: modelData.cover; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true }
                    }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter; spacing: 4
                        Text { text: modelData.pack; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 13; font.bold: true }
                        Flow {  // 이 팩에서 나오는 재료(에고 기프트) 그림
                            width: 340; spacing: 8
                            Repeater {
                                model: modelData.gifts
                                Row {
                                    required property var modelData
                                    spacing: 4
                                    Image { width: 28; height: 28; source: modelData.img; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true }
                                    Text { anchors.verticalCenter: parent.verticalCenter; text: modelData.name; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12; font.underline: pgMa.containsMouse
                                        MouseArea { id: pgMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { root.showDetail = true; bridge.gotoGift(modelData.name) } } }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    Component {
        id: kwC
        Column {
            spacing: 4
            Text { text: modelData.title; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true; topPadding: 6 }
            Repeater {
                model: modelData.items
                Column {
                    required property var modelData
                    width: parent.width
                    Text { text: modelData.name; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 13; font.bold: true }
                    Text { width: parent.width; wrapMode: Text.Wrap; text: modelData.desc; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 12 }
                }
            }
        }
    }
    Component {
        id: refsC
        Flow {
            spacing: 10
            Repeater {
                model: modelData.items
                Row {
                    required property var modelData
                    spacing: 4
                    Image { width: 34; height: 34; source: modelData.img; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true }
                    Text { anchors.verticalCenter: parent.verticalCenter; text: modelData.text; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 13; font.underline: refMa.containsMouse
                        MouseArea { id: refMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { root.showDetail = true; bridge.gotoGift(modelData.name) } } }
                }
            }
        }
    }

    // ---- 크기 조절 손잡이 (오른쪽 아래) ----
    Item {
        anchors { right: parent.right; bottom: parent.bottom } width: 20; height: 20; z: 10
        Canvas { anchors.fill: parent; onPaint: { var c = getContext("2d"); c.clearRect(0, 0, 20, 20); c.strokeStyle = Tokens.bronze; c.lineWidth = 1.5
            c.beginPath(); c.moveTo(16, 7); c.lineTo(7, 16); c.moveTo(16, 11); c.lineTo(11, 16); c.stroke() } }
        MouseArea {  // 크기 조절은 Windows 가 직접 처리하게 맡긴다 (직접 계산해 계속 바꾸면 반투명 창에 세로줄이 남는다)
            anchors.fill: parent; cursorShape: Qt.SizeFDiagCursor
            onPressed: Window.window.startSystemResize(Qt.RightEdge | Qt.BottomEdge)
        }
    }
}
