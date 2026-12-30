import QtQuick

// 가로 막대 (둥근 끝, 값이 바뀌면 부드럽게)
Item {
    id: root
    property real value: 0   // 0~1
    implicitHeight: 8
    Rectangle { anchors.fill: parent; radius: height / 2; color: Tokens.track }
    Rectangle {
        height: parent.height; radius: height / 2
        width: Math.max(height, parent.width * Math.max(0, Math.min(1, root.value)))
        Behavior on width { NumberAnimation { duration: 350; easing.type: Easing.OutCubic } }
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: Tokens.bronze }
            GradientStop { position: 1; color: Tokens.gold }
        }
    }
}
