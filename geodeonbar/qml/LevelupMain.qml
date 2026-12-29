import QtQuick
import QtQuick.Layouts
import "."

// 인격 레벨링 계산기 (QML). 정가 계산기와 같은 토큰 · 컴포넌트. 왼쪽 = 입력, 오른쪽 = 결과.
Rectangle {
    id: root
    color: Tokens.bg
    readonly property var d: bridge.d
    readonly property var v: bridge.d.v
    readonly property bool wide: width >= 820

    Item {
        anchors.fill: parent; anchors.margins: 18; anchors.topMargin: 10; anchors.bottomMargin: 14
        RowLayout {
            id: hd
            width: parent.width; height: 38
            Text { text: "인격 레벨링 계산기"; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 24; font.bold: true }
            Item { Layout.fillWidth: true }
            Btn { text: "실행 취소"; visible: root.d.canUndo; onClicked: bridge.undo() }
            Btn { text: "초기화"; onClicked: bridge.reset() }
        }
        ScrollArea {
            id: outer
            anchors { top: hd.bottom; topMargin: 6; left: parent.left; right: parent.right; bottom: parent.bottom }
            GridLayout {
                width: outer.width - 12
                columns: root.wide ? 2 : 1
                columnSpacing: 18; rowSpacing: 10

                // ---------- 입력 ----------
                Column {
                    Layout.fillWidth: true; Layout.preferredWidth: 5; Layout.alignment: Qt.AlignTop; Layout.row: 0; Layout.column: 0
                    spacing: Tokens.gap
                    Text { text: "01  레벨"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
                    Card {
                        width: parent.width; padding: 12
                        Column {
                            width: parent.width; spacing: 10
                            RowLayout {
                                width: parent.width; spacing: 8
                                Text { text: "현재 Lv."; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                                Field { Layout.preferredWidth: 64; text: root.d.cur; onEdited: (t) => bridge.setField("cur", t) }
                                Text { text: "EXP"; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                                Field { Layout.preferredWidth: 80; text: root.d.exp; onEdited: (t) => bridge.setField("exp", t) }
                                Text { text: root.v.expMax ? "/ " + root.v.expMax.toLocaleString(Qt.locale("en_US"), "f", 0) : "/ -"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                            }
                            HBar { width: parent.width; value: root.v.expFrac }
                            RowLayout {
                                width: parent.width; spacing: 8
                                Text { text: "목표 Lv."; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                                Field { Layout.preferredWidth: 64; text: root.d.tgt; onEdited: (t) => bridge.setField("tgt", t) }
                            }
                        }
                    }
                    Text { text: "02  보유 티켓"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true; topPadding: 2 }
                    Card {
                        width: parent.width; padding: 12
                        Column {
                            width: parent.width; spacing: 8
                            Repeater {
                                model: root.d.tickets
                                RowLayout {
                                    id: trow
                                    required property string modelData
                                    required property int index
                                    width: parent.width; spacing: 8
                                    Text { text: "티켓 " + trow.modelData; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13; Layout.preferredWidth: 70 }
                                    Text { text: root.d.tierExp[trow.index] + " EXP"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                    Item { Layout.fillWidth: true }
                                    Field { Layout.preferredWidth: 90; text: root.d.own[trow.index]; onEdited: (t) => bridge.setOwn(trow.index, t) }
                                    Text { text: "장"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                }
                            }
                        }
                    }
                    Text { text: "03  최적화 방식"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true; topPadding: 2 }
                    Card {
                        width: parent.width; padding: 12
                        Choice { width: parent.width; options: root.d.modes; current: root.d.mode; onPicked: (val) => bridge.setMode(val) }
                    }
                }

                // ---------- 결과 ----------
                Column {
                    Layout.fillWidth: true; Layout.preferredWidth: 6; Layout.alignment: Qt.AlignTop; Layout.row: root.wide ? 0 : 1; Layout.column: root.wide ? 1 : 0
                    spacing: Tokens.gap
                    Text { text: "결과"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
                    Card {
                        width: parent.width; raised: true; padding: 16
                        Column {
                            width: parent.width; spacing: 10
                            Text { visible: root.v.error !== ""; width: parent.width; wrapMode: Text.Wrap; text: root.v.error; color: Tokens.bad; font.family: Tokens.font; font.pixelSize: 13 }
                            Column {
                                visible: root.v.error === ""; width: parent.width; spacing: 8
                                Text { text: root.v.status; color: root.v.ok ? Tokens.ok : Tokens.bad; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
                                Text { text: "필요 경험치"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                Text { text: root.v.need.toLocaleString(Qt.locale("en_US"), "f", 0); color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 38; font.bold: true }
                                HBar { width: parent.width; value: root.v.frac }
                                Text { text: "보유 티켓 경험치 " + root.v.ownedExp.toLocaleString(Qt.locale("en_US"), "f", 0) + "  (" + Math.round(root.v.frac * 100) + "%)"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                            }
                        }
                    }
                    Card {
                        visible: root.v.error === ""; width: parent.width; padding: 12
                        Column {
                            width: parent.width; spacing: 6
                            Text { text: "추천 조합"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 13; font.bold: true }
                            Text { visible: root.v.combo.length === 0; text: "쓸 티켓이 없습니다"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                            Repeater {
                                model: root.v.combo
                                RowLayout {
                                    required property var modelData
                                    width: parent.width
                                    Text { text: "티켓 " + modelData.name; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
                                    Text { text: "잔여 " + modelData.left.toLocaleString(Qt.locale("en_US"), "f", 0) + "장"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12; Layout.leftMargin: 10 }
                                    Item { Layout.fillWidth: true }
                                    Text { text: modelData.use.toLocaleString(Qt.locale("en_US"), "f", 0) + "장"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 20; font.bold: true }
                                }
                            }
                            Rectangle { width: parent.width; height: 1; color: Tokens.line }
                            RowLayout {
                                width: parent.width
                                Text { text: "사용 티켓"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                Text { text: root.v.used.toLocaleString(Qt.locale("en_US"), "f", 0) + "장"; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13; font.bold: true }
                                Item { Layout.fillWidth: true }
                                Text { text: "얻는 경험치"; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                Text { text: root.v.gained.toLocaleString(Qt.locale("en_US"), "f", 0); color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13; font.bold: true }
                                Item { Layout.fillWidth: true }
                                Text { text: root.v.excessTitle; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                                Text { text: root.v.excess.toLocaleString(Qt.locale("en_US"), "f", 0); color: root.v.ok ? Tokens.text : Tokens.bad; font.family: Tokens.font; font.pixelSize: 13; font.bold: true }
                            }
                        }
                    }
                    Card {
                        visible: root.v.error === ""; width: parent.width; padding: 12
                        Column {
                            width: parent.width; spacing: 6
                            Text { text: "한 종류만 쓸 때"; color: Tokens.gold; font.family: Tokens.font; font.pixelSize: 13; font.bold: true }
                            Row {
                                spacing: 18
                                Repeater {
                                    model: root.d.tickets
                                    Column {
                                        required property string modelData
                                        required property int index
                                        Text { text: "티켓 " + modelData; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 11 }
                                        Text { text: root.v.singles[index]; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 14; font.bold: true }
                                    }
                                }
                            }
                        }
                    }
                    Btn { visible: root.d.canFinish; accent: true; text: "레벨링 완료"; onClicked: bridge.finish() }
                    Text { visible: root.d.msg !== ""; width: parent.width; wrapMode: Text.Wrap; text: root.d.msg; color: Tokens.ok; font.family: Tokens.font; font.pixelSize: 12 }
                }
            }
        }
    }
}
