import QtQuick
import QtQuick.Layouts
import "."

// 기프트 도감 (QML). 왼쪽 = 검색 + 이미지 카드 목록, 오른쪽 = 상세 (목록과 분리된 패널). 선택된 카드에만 골드 강조.
Rectangle {
    id: root
    color: Tokens.bg
    readonly property var d: bridge.d
    readonly property var det: bridge.d.detail
    readonly property bool wide: width >= 760
    function kwColor(c) { return c !== "" ? c : Tokens.text }

    Item {
        anchors.fill: parent; anchors.margins: 16; anchors.topMargin: 10; anchors.bottomMargin: 14
        RowLayout {
            id: hd
            width: parent.width; height: 38; spacing: 8
            Text { text: "도감"; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 24; font.bold: true }
            Item { Layout.fillWidth: true }
            Btn { text: "기프트"; checked: root.d.mode === "gift"; onClicked: bridge.setMode("gift") }
            Btn { text: "인격 조건"; checked: root.d.mode === "persona"; onClicked: bridge.setMode("persona") }
        }
        RowLayout {
            anchors { top: hd.bottom; topMargin: 8; left: parent.left; right: parent.right; bottom: parent.bottom }
            spacing: 14
            // ---------- 목록 ----------
            Item {
                Layout.preferredWidth: root.wide ? Math.min(430, parent.width * 0.46) : parent.width
                Layout.fillHeight: true
                visible: root.wide || !root.det.name
                Column {
                    id: lhead
                    width: parent.width; spacing: 8
                    Field { width: parent.width; visible: root.d.mode === "gift"; numeric: false; placeholder: "이름 · 재료 · 효과 검색 (예: IV, 화상, 합성)"; text: root.d.query; onEdited: (t) => bridge.setQuery(t) }
                    RowLayout {
                        width: parent.width; spacing: 8
                        Combo {
                            Layout.fillWidth: true; visible: root.d.mode === "gift"
                            model: root.d.kws; currentIndex: Math.max(0, root.d.kws.indexOf(root.d.kw))
                            onActivated: (i) => bridge.setKeyword(root.d.kws[i])
                        }
                        Item { Layout.fillWidth: true; visible: root.d.mode !== "gift" }
                        Text { text: root.d.count; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 }
                    }
                }
                ScrollArea {
                    id: listScroll
                    anchors { top: lhead.bottom; topMargin: 8; left: parent.left; right: parent.right; bottom: parent.bottom }
                    Flow {
                        id: grid
                        width: listScroll.width - 12; spacing: 8
                        readonly property bool cards: root.d.mode === "gift"
                        readonly property int cols: Math.max(2, Math.floor((width + spacing) / 110))
                        readonly property real cw: cards ? (width - spacing * (cols - 1)) / cols : width
                        Repeater {
                            model: root.d.items
                            Rectangle {
                                id: card
                                required property var modelData
                                required property int index
                                readonly property bool on: index === root.d.sel
                                width: grid.cw; height: grid.cards ? grid.cw + 30 : 40
                                radius: Tokens.cardRadius - 2
                                color: on ? "#3A3022" : (ma.containsMouse ? "#2D2E2B" : Tokens.card)
                                border.width: on ? 1 : 0; border.color: Tokens.gold
                                Behavior on color { ColorAnimation { duration: Tokens.anim } }
                                Image {
                                    visible: grid.cards
                                    anchors { top: parent.top; topMargin: 6; left: parent.left; right: parent.right }
                                    height: grid.cw - 12; source: modelData.img; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true
                                }
                                Text {
                                    visible: grid.cards
                                    anchors { bottom: parent.bottom; bottomMargin: 4; left: parent.left; right: parent.right; leftMargin: 4; rightMargin: 4 }
                                    horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                                    text: (modelData.tier ? modelData.tier + " " : "") + modelData.name
                                    color: card.on ? Tokens.champagne : Tokens.text; font.family: Tokens.font; font.pixelSize: 11
                                }
                                RowLayout {
                                    visible: !grid.cards
                                    anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                                    Text { text: modelData.name; color: card.on ? Tokens.champagne : Tokens.text; font.family: Tokens.font; font.pixelSize: 13; Layout.fillWidth: true; elide: Text.ElideRight }
                                    Text { text: modelData.kw; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 11 }
                                }
                                MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: bridge.select(card.index) }
                            }
                        }
                    }
                }
            }
            // ---------- 상세 ----------
            Card {
                Layout.fillWidth: true; Layout.fillHeight: true; raised: true; padding: 14
                visible: root.wide || root.det.name !== undefined || root.det.title !== undefined
                ScrollArea {
                    id: ds
                    anchors.fill: parent
                    Column {
                        width: ds.width - 12; spacing: 8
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
                        Btn { visible: (root.det.personaCond || "") !== ""; text: "조건에 맞는 인격 보기"; onClicked: bridge.openPersona(root.det.personaCond) }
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
                        Btn { visible: (root.det.ret || "") !== "" && root.det.groups !== undefined; text: "← " + (root.det.ret || "") + " 기프트로 돌아가기"; onClicked: bridge.back() }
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
            Text { width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.25; text: modelData.body; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
        }
    }
    Component {
        id: recipeC
        Flow {
            spacing: 6
            Repeater {
                model: modelData.tokens
                Row {
                    required property var modelData
                    spacing: 4
                    Image { visible: modelData.kind === "name"; width: 26; height: 26; source: modelData.img; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true }
                    Text { anchors.verticalCenter: parent.verticalCenter; text: modelData.text; color: Tokens.text; font.family: Tokens.font; font.pixelSize: 13 }
                }
            }
        }
    }
    Component {
        id: packsC
        Column {
            spacing: 2
            Repeater { model: modelData.items; Text { required property var modelData; text: modelData.pack + "    " + modelData.gifts.join(", "); color: Tokens.sub; font.family: Tokens.font; font.pixelSize: 12 } }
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
                    Image { width: 26; height: 26; source: modelData.img; fillMode: Image.PreserveAspectFit; asynchronous: false; smooth: true }
                    Text { anchors.verticalCenter: parent.verticalCenter; text: modelData.text; color: Tokens.champagne; font.family: Tokens.font; font.pixelSize: 13; font.underline: refMa.containsMouse
                        MouseArea { id: refMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bridge.gotoGift(modelData.name) } }
                }
            }
        }
    }
}
