import QtQuick

// 입력창: 파인 면. 마우스 오버/입력 중에는 테두리가 골드로 전환된다.
Rectangle {
    id: root
    property alias text: input.text
    property alias maximumLength: input.maximumLength
    property bool numeric: true       // false 면 글자 입력(왼쪽 정렬)
    property string placeholder: ""
    property bool live: !numeric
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
        verticalAlignment: TextInput.AlignVCenter; horizontalAlignment: root.numeric ? TextInput.AlignRight : TextInput.AlignLeft
        color: Tokens.text; selectionColor: Tokens.bronze; selectedTextColor: Tokens.champagne
        font.family: Tokens.font; font.pixelSize: Tokens.fs + 1
        inputMethodHints: root.numeric ? Qt.ImhDigitsOnly : Qt.ImhNone
        clip: true
        onTextEdited: root.edited(text + preeditText)
        onPreeditTextChanged: if (activeFocus && root.live) root.edited(text + preeditText)  // 한글은 글자가 완성되기 전(ㅈ → 저)에도 바로 찾는다
    }
    Text { visible: input.text === "" && !input.activeFocus; anchors.fill: input; verticalAlignment: Text.AlignVCenter; text: root.placeholder; color: Tokens.sub; font: input.font; elide: Text.ElideRight }
}
