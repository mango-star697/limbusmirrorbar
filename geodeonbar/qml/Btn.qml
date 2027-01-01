import QtQuick

// 단추. checked 면 골드 글자 + 은은한 골드 발광(여기에만). 마우스 오버는 표면이 밝아진다.
Item {
    id: root
    property string text: ""
    property bool checked: false
    property bool accent: false
    signal clicked()
    implicitHeight: 34
    opacity: enabled ? 1 : 0.5
    implicitWidth: label.implicitWidth + 28

    Rectangle {  // 발광: 켜졌을 때만 보인다
        anchors.fill: parent; anchors.margins: -3
        radius: Tokens.btnRadius + 3
        color: "transparent"; border.width: 3; border.color: Qt.rgba(0.84, 0.65, 0.37, 0.18)
        opacity: root.checked ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Tokens.anim } }
    }
    Rectangle {
        id: face
        anchors.fill: parent
        radius: Tokens.btnRadius
        border.width: 1
        border.color: root.checked ? Tokens.bronze : Qt.rgba(1, 1, 1, 0.04)
        gradient: Gradient {
            GradientStop { position: 0; color: root.checked ? Tokens.onTop : (ma.containsMouse ? Tokens.raisedHoverTop : Tokens.raised) }
            GradientStop { position: 1; color: root.checked ? Tokens.onBot : (ma.containsMouse ? Tokens.raisedHoverBot : Tokens.raisedBot) }
        }
        Behavior on border.color { ColorAnimation { duration: Tokens.anim } }
    }
    Text {
        id: label
        anchors.centerIn: parent
        text: root.text
        font.family: Tokens.font; font.pixelSize: Tokens.fs
        color: (root.checked || root.accent) ? Tokens.champagne : Tokens.text
        Behavior on color { ColorAnimation { duration: Tokens.anim } }
    }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.clicked() }
}
