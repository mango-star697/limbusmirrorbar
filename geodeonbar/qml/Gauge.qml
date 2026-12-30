import QtQuick

// 원형 게이지: 샴페인 → 골드 → 브론즈로 도는 원뿔 그라데이션, 둥근 끝. 값이 바뀌면 부드럽게 따라간다.
Item {
    id: root
    property real value: 0          // 0~1
    property real shown: value
    property int thickness: 14
    Behavior on shown { NumberAnimation { duration: 450; easing.type: Easing.OutCubic } }
    onShownChanged: cv.requestPaint()
    onWidthChanged: cv.requestPaint()
    onHeightChanged: cv.requestPaint()
    Canvas {
        id: cv
        anchors.fill: parent
        onPaint: {
            var c = getContext("2d"); c.clearRect(0, 0, width, height)
            var r = Math.min(width, height) / 2 - root.thickness / 2 - 1, cx = width / 2, cy = height / 2
            c.lineWidth = root.thickness; c.lineCap = "round"
            c.strokeStyle = String(Tokens.thumb); c.beginPath(); c.arc(cx, cy, r, 0, Math.PI * 2); c.stroke()
            var v = Math.max(0, Math.min(1, root.shown))
            if (v <= 0.002) return
            var g = c.createConicalGradient(cx, cy, -Math.PI / 2)
            g.addColorStop(0.0, String(Tokens.bronze)); g.addColorStop(0.35, String(Tokens.gold)); g.addColorStop(0.75, String(Tokens.champagne)); g.addColorStop(1.0, String(Tokens.gold))
            c.strokeStyle = g; c.beginPath(); c.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * v); c.stroke()
        }
    }
}
