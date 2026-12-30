import QtQuick
import QtQuick.Layouts
import "."

// 정가 계산기 (QML 시험판). 왼쪽 = 입력, 오른쪽 = 결과(위계: 결과가 더 크고 밝다). 1280x720 에서 스크롤 없이 보이는 것이 목표.
Rectangle {
    id: root
    color: Tokens.bg
    readonly property var d: bridge.d
    readonly property bool wide: width >= 900

    Item {
        anchors.fill: parent; anchors.margins: 18; anchors.topMargin: 10; anchors.bottomMargin: 14
        RowLayout {
            id: hd
            width: parent.width; height: 38
            Text { text: "정가 계산기"; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 24; font.bold: true }
            Text { text: "E.G.O SHARD EXCHANGE PLANNER"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 11; Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 6 }
            Item { Layout.fillWidth: true }
            Btn { text: "초기화"; onClicked: bridge.reset() }
        }
        ScrollArea {   // 좁은 창(한 줄 배치)에서는 페이지 전체가 스크롤된다. 넓을 때는 스크롤 없음
            id: outer
            anchors { top: hd.bottom; topMargin: 6; left: parent.left; right: parent.right; bottom: parent.bottom }
        GridLayout {
            width: outer.width - 12
            height: root.wide ? outer.height : implicitHeight
            columns: root.wide ? 2 : 1
            columnSpacing: 18; rowSpacing: 10

            // ---------- 입력 ----------
            ScrollArea {
                id: left
                Layout.fillWidth: true; Layout.fillHeight: root.wide
                Layout.preferredHeight: root.wide ? -1 : left.contentHeight
                Layout.preferredWidth: 6; Layout.row: root.wide ? 0 : 1; Layout.column: 0
                Column {
                    width: left.width - 12
                    spacing: Tokens.gap
                    RowLayout {
                        width: parent.width
                        Text { text: "01  정가 대상"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
                        Item { Layout.fillWidth: true }
                        Btn { text: "+  정가 대상 추가"; onClicked: bridge.addTarget() }
                    }
                    Repeater {
                        model: root.d.targets
                        Card {
                            id: tcard
                            required property var modelData
                            required property int index
                            width: parent.width
                            padding: 12
                            Row {
                                spacing: 12
                                width: parent.width
                                Rectangle {
                                    width: 77; height: 96; radius: 8; color: Tokens.inset
                                    Image {
                                        anchors.fill: parent; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true
                                        source: tcard.modelData.persona ? "image://portrait/" + encodeURIComponent(tcard.modelData.sinner + "|" + tcard.modelData.kind + "|" + tcard.modelData.persona) : ""
                                    }
                                }
                                Column {
                                    width: parent.width - 89
                                    spacing: 6
                                    RowLayout {
                                        width: parent.width
                                        Combo { Layout.preferredWidth: 130; model: root.d.sinners; currentIndex: root.d.sinners.indexOf(tcard.modelData.sinner)
                                            onActivated: (i) => bridge.setTarget(tcard.index, "sinner", root.d.sinners[i]) }
                                        Item { Layout.fillWidth: true }
                                        Text { text: "필요 파편  " + tcard.modelData.need; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 13; font.bold: true }
                                        Btn { visible: root.d.targets.length > 1; implicitWidth: 34; text: "×"; onClicked: bridge.removeTarget(tcard.index) }
                                    }
                                    Choice { width: parent.width; options: root.d.kinds; current: tcard.modelData.kind; onPicked: (v) => bridge.setTarget(tcard.index, "kind", v) }
                                    SearchCombo {
                                        width: parent.width
                                        emptyText: "검색 결과가 없습니다"
                                        model: tcard.modelData.personas
                                        currentIndex: Math.max(0, tcard.modelData.personas.indexOf(tcard.modelData.persona))
                                        onActivated: (i) => bridge.setTarget(tcard.index, "persona", i === 0 ? "" : tcard.modelData.personas[i])
                                    }
                                }
                            }
                        }
                    }
                    Text { text: "02  보유 자원"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true; topPadding: 2 }
                    Card {
                        width: left.width - 12; padding: 12
                        Column {
                            width: parent.width; spacing: 8
                            Repeater {
                                model: root.d.rows
                                Column {
                                    id: orow
                                    required property var modelData
                                    width: parent.width; spacing: 4
                                    RowLayout {
                                        width: parent.width
                                        Text { text: orow.modelData.sinner + " 자아 파편"; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
                                        Item { Layout.fillWidth: true }
                                        Text { text: "/ " + orow.modelData.need; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                        Field { Layout.preferredWidth: 84; text: orow.modelData.owned; onEdited: (t) => bridge.setOwned(orow.modelData.sinner, t) }
                                    }
                                    HBar { width: parent.width; value: orow.modelData.need ? orow.modelData.have / orow.modelData.need : 1 }
                                    Text { width: parent.width; horizontalAlignment: Text.AlignRight; text: orow.modelData.short ? orow.modelData.short + "개 부족" : "충분합니다"
                                        color: orow.modelData.short ? Tokens.bad : Tokens.ok; font.family: Tokens.font; font.pixelSize: 12 }
                                }
                            }
                            Rectangle { width: parent.width; height: 1; color: Tokens.line }
                            RowLayout {
                                width: parent.width
                                Text { text: "자아 파편 선택 상자"; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                                Item { Layout.fillWidth: true }
                                Field { Layout.preferredWidth: 84; text: root.d.boxes; onEdited: (t) => bridge.setField("boxes", t) }
                            }
                            RowLayout {
                                width: parent.width; spacing: 8
                                Text { Layout.fillWidth: true; wrapMode: Text.Wrap; text: root.d.boxMsg; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                Btn { text: root.d.readingBox ? "읽는 중..." : "화면에서 읽기"; enabled: !root.d.readingBox; onClicked: bridge.requestRead("box") }
                            }
                        }
                    }
                    Text { text: "03  림버스 패스"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true; topPadding: 2 }
                    Card {
                        width: left.width - 12; padding: 12
                        Column {
                            width: parent.width; spacing: 8
                            RowLayout {
                                width: parent.width; spacing: 8
                                Text { text: "Lv."; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                                Field { Layout.preferredWidth: 64; text: root.d.level; onEdited: (t) => bridge.setField("level", t) }
                                Text { text: "EXP"; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                                Field { Layout.preferredWidth: 44; text: root.d.xp; onEdited: (t) => bridge.setField("xp", t) }
                                Text { text: "/ 10"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                Choice { Layout.fillWidth: true; options: [{label: "무료", value: "free"}, {label: "유료", value: "paid"}]; current: root.d.paid; onPicked: (v) => bridge.setField("paid", v) }
                            }
                            RowLayout {
                                width: parent.width; spacing: 8
                                Text { Layout.fillWidth: true; wrapMode: Text.Wrap; text: root.d.passMsg; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                Btn { text: root.d.readingPass ? "읽는 중..." : "화면에서 읽기"; enabled: !root.d.readingPass; onClicked: bridge.requestRead("pass") }
                            }
                        }
                    }
                }
            }

            // ---------- 결과 ----------
            ScrollArea {   // 결과 칸: 창이 낮아 넘칠 때만 이 칸이 스크롤된다
                id: right
                Layout.fillWidth: true; Layout.fillHeight: root.wide; Layout.preferredWidth: 5; Layout.alignment: Qt.AlignTop
                Layout.preferredHeight: root.wide ? -1 : right.contentHeight
                Layout.row: 0; Layout.column: root.wide ? 1 : 0
            Column {
                width: right.width - 12
                spacing: Tokens.gap
                Row {
                    id: top
                    width: parent.width; spacing: Tokens.gap
                    Card {
                        id: gcard
                        width: Math.round((parent.width - Tokens.gap) * 0.5); padding: 14
                        Column {
                            width: parent.width; spacing: 4
                            Text { text: "보유 자아 파편"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14 }
                            Item {
                                width: parent.width; height: Math.min(parent.width, 170)
                                Gauge { anchors.centerIn: parent; width: parent.height; height: parent.height; value: root.d.pct; thickness: 13 }
                                Column {
                                    anchors.centerIn: parent; spacing: 0
                                    Text { anchors.horizontalCenter: parent.horizontalCenter; text: root.d.haveSum; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 38; font.bold: true }
                                    Text { anchors.horizontalCenter: parent.horizontalCenter; text: "/ " + root.d.needSum + " 파편"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 13 }
                                }
                            }
                            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: root.d.pctText + " 달성"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 15 }
                        }
                    }
                    Card {
                        width: parent.width - gcard.width - Tokens.gap; height: gcard.height; padding: 14
                        Column {
                            width: parent.width; spacing: 8
                            Text { text: "추가 필요 상자"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14 }
                            Row {
                                spacing: 4
                                Text { text: root.d.extra[1]; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 30; font.bold: true }
                                Text { text: "개 (평균)"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 13; anchors.baseline: parent.children[0].baseline }
                            }
                            Rectangle { width: parent.width; height: 1; color: Tokens.line }
                            Repeater {
                                model: [{n: "최소", i: 0}, {n: "평균", i: 1}, {n: "확정", i: 2}]
                                RowLayout {
                                    id: brow
                                    required property var modelData
                                    width: parent.width; spacing: 8
                                    Text { text: brow.modelData.n; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13; Layout.preferredWidth: 30 }
                                    HBar { Layout.fillWidth: true; value: Math.max(root.d.extra[2], 1) > 0 ? root.d.extra[brow.modelData.i] / Math.max(root.d.extra[2], 1) : 0 }
                                    Text { text: root.d.extra[brow.modelData.i]; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13; Layout.preferredWidth: 44; horizontalAlignment: Text.AlignRight }
                                }
                            }
                            Text { text: root.d.boxNote; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 11 }
                        }
                    }
                }
                Card {
                    width: parent.width; padding: 12
                    RowLayout {
                        width: parent.width; spacing: 12
                        Rectangle {
                            width: 46; height: 46; radius: 23; color: Tokens.raised
                            Canvas {
                                anchors.centerIn: parent; width: 18; height: 24
                                onPaint: { var c = getContext("2d"); c.clearRect(0,0,width,height); c.strokeStyle = String(Tokens.gold); c.lineWidth = 1.6; c.lineJoin = "round"
                                    c.beginPath(); c.moveTo(2,1); c.lineTo(16,1); c.lineTo(16,5); c.lineTo(9,12); c.lineTo(16,19); c.lineTo(16,23); c.lineTo(2,23); c.lineTo(2,19); c.lineTo(9,12); c.lineTo(2,5); c.closePath(); c.stroke()
                                    c.fillStyle = String(Tokens.gold); c.beginPath(); c.moveTo(5,20); c.lineTo(13,20); c.lineTo(9,16); c.closePath(); c.fill() }
                            }
                        }
                        Column {
                            spacing: 0
                            Text { text: "추가 거울 던전 예상 횟수"; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                            Text { text: root.d.runs; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 26; font.bold: true }
                        }
                        Item { Layout.fillWidth: true }
                        Text { Layout.maximumWidth: 200; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignRight; text: root.d.runsNote
                            color: root.d.isNote ? Tokens.bad : Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                    }
                }
                Card {
                    width: parent.width; padding: 12
                    Column {
                        width: parent.width; spacing: 8
                        Text { text: "04  주간 보너스"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
                        RowLayout {
                            width: parent.width; spacing: 10
                            Text { text: "남은 횟수"; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                            Choice { Layout.fillWidth: true; options: [{label: "0", value: 0}, {label: "1", value: 1}, {label: "2", value: 2}, {label: "3", value: 3}]; current: root.d.remain; onPicked: (v) => bridge.setField("remain", v) }
                        }
                        Choice { width: parent.width; options: root.d.modes; current: root.d.mode; onPicked: (v) => bridge.setField("mode", v) }
                    }
                }
            }
            }
        }
    }
    }
}
