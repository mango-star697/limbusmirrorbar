import QtQuick

// 카드: 위에서 아래로 살짝 어두워지는 면 + 위쪽 하이라이트 한 줄 + 부드러운 그림자(겹친 반투명 사각형, 셰이더 없이 가볍게)
Item {
    id: root
    default property alias content: inner.data
    property int padding: Tokens.pad
    property bool raised: false
    property real alpha: 1.0          // 배경 면의 불투명도 (글자·그림은 따로 그려지므로 영향 없음)
    implicitHeight: inner.implicitHeight + padding * 2
    implicitWidth: inner.implicitWidth + padding * 2

    Repeater {
        model: 4
        Rectangle {
            required property int index
            x: -index; y: 2 + index * 1.5; width: root.width + index * 2; height: root.height
            radius: Tokens.cardRadius + index
            color: "#000000"; opacity: (0.10 - index * 0.02) * root.alpha
        }
    }
    Rectangle {
        id: face
        anchors.fill: parent
        radius: Tokens.cardRadius
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.alpha(root.raised ? Tokens.raised : Qt.lighter(Tokens.card, 1.06), root.alpha) }
            GradientStop { position: 1.0; color: Qt.alpha(root.raised ? Qt.darker(Tokens.raised, 1.1) : Tokens.card, root.alpha) }
        }
        border.width: 1
        border.color: Qt.rgba(1, 1, 1, 0.045)
    }
    Rectangle {  // 상단 하이라이트
        x: Tokens.cardRadius; y: 1; width: parent.width - Tokens.cardRadius * 2; height: 1
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: "transparent" }
            GradientStop { position: 0.5; color: Qt.rgba(0.94, 0.84, 0.64, 0.22) }
            GradientStop { position: 1.0; color: "transparent" }
        }
    }
    Item {
        id: inner
        x: root.padding; y: root.padding
        width: root.width - root.padding * 2
        height: root.height - root.padding * 2
        implicitHeight: childrenRect.height
        implicitWidth: childrenRect.width
    }
}
