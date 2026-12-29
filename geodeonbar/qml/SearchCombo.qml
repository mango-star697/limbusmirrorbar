import QtQuick
import QtQuick.Controls.Basic
import "search.js" as S

// 검색 드롭다운 (인격 · E.G.O 선택 공용). 열면 맨 위 입력란에 바로 포커스 -> 글자를 치면 그 자리에서 걸러진다.
// 부분 일치 / 띄어쓰기 무시 / 초성 검색, ↑↓ Enter 로 고르고 Esc 로 닫는다. model 은 이미 수감자·등급·위험 등급으로 걸러진 글자 목록.
// 첫 항목(안내 글, 예: "인격 선택")은 검색어가 없을 때만 보이고, 고르면 activated(0) 으로 '비움'을 알린다.
Item {
    id: root
    property var model: []
    property int currentIndex: 0
    property string emptyText: "검색 결과가 없습니다"
    property string placeholder: "이름 검색 (초성 가능)"
    signal activated(int index)
    implicitHeight: 34
    readonly property string currentText: (model && currentIndex >= 0 && currentIndex < model.length) ? model[currentIndex] : ""
    property var results: []
    property int hi: 0

    function refilter() {
        var q = input.text + (input.preeditText || "")   // 한글 조합 중인 글자도 바로 반영
        var all = S.filter(model, q)
        if (S.norm(q) !== "") all = all.filter(function (r) { return r.index !== 0 })
        results = all
        hi = 0
    }
    function choose(k) {
        if (k < 0 || k >= results.length) return
        var idx = results[k].index
        pop.close()
        root.activated(idx)
    }

    Rectangle {
        id: face
        anchors.fill: parent
        radius: Tokens.btnRadius; color: Tokens.inset; border.width: 1
        border.color: pop.visible ? Tokens.bronze : (ma.containsMouse ? Tokens.line : "transparent")
        Behavior on border.color { ColorAnimation { duration: Tokens.anim } }
        Text {
            anchors { left: parent.left; right: parent.right; leftMargin: 10; rightMargin: 28; verticalCenter: parent.verticalCenter }
            text: root.currentText; color: root.currentIndex === 0 ? Tokens.sub : Tokens.text
            font.family: Tokens.font; font.pixelSize: Tokens.fs; elide: Text.ElideRight
        }
        Canvas {
            x: parent.width - width - 10; y: (parent.height - height) / 2; width: 10; height: 6
            onPaint: { var c = getContext("2d"); c.clearRect(0, 0, width, height); c.fillStyle = "#D6A65E"; c.beginPath(); c.moveTo(0, 0); c.lineTo(10, 0); c.lineTo(5, 6); c.closePath(); c.fill() }
        }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: pop.opened ? pop.close() : pop.open() }
    }

    Popup {
        id: pop
        y: root.height + 4; width: root.width
        padding: 6
        height: Math.min(box.implicitHeight + 12, 320)
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        onAboutToShow: { input.text = ""; root.refilter(); root.hi = Math.max(0, root.currentIndex) }
        onOpened: { input.forceActiveFocus(); list.positionViewAtIndex(0, ListView.Beginning) }
        background: Rectangle { radius: Tokens.cardRadius - 2; color: Tokens.card; border.width: 1; border.color: Tokens.line }
        contentItem: Column {
            id: box
            spacing: 6
            Rectangle {
                width: parent.width; height: 32; radius: 6; color: Tokens.inset
                border.width: 1; border.color: input.activeFocus ? Tokens.bronze : "transparent"
                TextInput {
                    id: input
                    anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                    verticalAlignment: TextInput.AlignVCenter
                    color: Tokens.text; selectionColor: Tokens.bronze; selectedTextColor: Tokens.champagne
                    font.family: Tokens.font; font.pixelSize: Tokens.fs
                    clip: true
                    onTextChanged: root.refilter()
                    onPreeditTextChanged: root.refilter()
                    Keys.onPressed: (e) => {
                        if (e.key === Qt.Key_Down) { root.hi = Math.min(root.results.length - 1, root.hi + 1); list.positionViewAtIndex(root.hi, ListView.Contain); e.accepted = true }
                        else if (e.key === Qt.Key_Up) { root.hi = Math.max(0, root.hi - 1); list.positionViewAtIndex(root.hi, ListView.Contain); e.accepted = true }
                        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { root.choose(root.hi); e.accepted = true }
                        else if (e.key === Qt.Key_Escape) { pop.close(); e.accepted = true }
                    }
                    Text { visible: input.text === "" && input.preeditText === ""; anchors.fill: parent; verticalAlignment: Text.AlignVCenter; text: root.placeholder; color: Tokens.sub; font: input.font }
                }
            }
            Text {
                visible: root.results.length === 0
                width: parent.width; height: 36; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                text: root.emptyText; color: Tokens.sub; font.family: Tokens.font; font.pixelSize: Tokens.fs
            }
            ListView {
                id: list
                visible: root.results.length > 0
                width: parent.width; height: Math.min(contentHeight, 270)
                clip: true; model: root.results; boundsBehavior: Flickable.StopAtBounds
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: list.width; height: 32; radius: 6
                    color: root.hi === index ? "#4A3C25" : (m2.containsMouse ? "#34352F" : "transparent")
                    Behavior on color { ColorAnimation { duration: Tokens.anim } }
                    Text {
                        anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
                        verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; text: modelData.text
                        color: root.hi === index ? Tokens.champagne : (modelData.index === 0 ? Tokens.sub : Tokens.text); font.family: Tokens.font; font.pixelSize: Tokens.fs
                    }
                    MouseArea { id: m2; anchors.fill: parent; hoverEnabled: true; onEntered: root.hi = index; onClicked: root.choose(index) }
                }
            }
        }
    }
}
