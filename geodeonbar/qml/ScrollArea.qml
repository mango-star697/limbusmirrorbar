import QtQuick
import QtQuick.Controls.Basic

// 부드러운 스크롤 영역 + 통일된 얇은 스크롤바
Flickable {
    id: root
    default property alias content: holder.data
    contentWidth: width
    contentHeight: holder.childrenRect.height
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    Item { id: holder; width: root.width - 12; height: childrenRect.height }
    NumberAnimation { id: slide; target: root; property: "contentY"; duration: 160; easing.type: Easing.OutCubic }
    WheelHandler {
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: (e) => {
            var max = Math.max(0, root.contentHeight - root.height)
            var base = slide.running ? slide.to : root.contentY
            slide.stop(); slide.from = root.contentY
            slide.to = Math.max(0, Math.min(max, base - e.angleDelta.y * 0.6)); slide.start()
        }
    }
    ScrollBar.vertical: ScrollBar {
        policy: root.contentHeight > root.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
        implicitWidth: 8
        contentItem: Rectangle { implicitWidth: 6; radius: 3; color: parent.pressed || parent.hovered ? Tokens.bronze : Tokens.thumb; Behavior on color { ColorAnimation { duration: Tokens.anim } } }
        background: Item {}
    }
}
