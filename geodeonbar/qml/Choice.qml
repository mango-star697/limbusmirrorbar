import QtQuick

// 같은 모양의 선택 단추 줄 (하나만 켜진다)
Row {
    id: root
    property var options: []      // [{label, value}]
    property var current: ""
    signal picked(var value)
    spacing: 6
    Repeater {
        model: root.options
        Btn {
            required property var modelData
            width: (root.width - root.spacing * (root.options.length - 1)) / root.options.length
            text: modelData.label
            checked: String(modelData.value) === String(root.current)
            onClicked: root.picked(modelData.value)
        }
    }
}
