import QtQuick

// 입력창: 파인 면. 마우스 오버/입력 중에는 테두리가 골드로 전환된다.
Rectangle {
    id: root
    property alias text: input.text
    property alias maximumLength: input.maximumLength
    signal edited(string text)
    implicitWidth: 90; implicitHeight: 34
    radius: Tokens.btnRadius
    color: Tokens.inset
    border.width: 1
    border.color: input.activeFocus ? Tokens.bronze : (hov.hovered ? Tokens.line : "transparent")
    Behavior on border.color { ColorAnimation { duration: Tokens.anim } }
    HoverHandler { id: hov }
    TextInput {
        id: input
        anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
        verticalAlignment: TextInput.AlignVCenter; horizontalAlignment: TextInput.AlignRight
        color: Tokens.text; selectionColor: Tokens.bronze; selectedTextColor: Tokens.champagne
        font.family: Tokens.font; font.pixelSize: Tokens.fs + 1
        inputMethodHints: Qt.ImhDigitsOnly
        clip: true
        onTextEdited: root.edited(text)
    }
}
