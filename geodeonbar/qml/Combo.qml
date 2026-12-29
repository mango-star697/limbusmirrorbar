import QtQuick
import QtQuick.Controls.Basic

// 드롭다운: 입력창·단추와 같은 면/테두리/전환. 목록도 같은 카드 질감.
ComboBox {
    id: control
    implicitHeight: 34
    font.family: Tokens.font; font.pixelSize: Tokens.fs
    background: Rectangle {
        radius: Tokens.btnRadius; color: Tokens.inset; border.width: 1
        border.color: control.popup.visible ? Tokens.bronze : (control.hovered ? Tokens.line : "transparent")
        Behavior on border.color { ColorAnimation { duration: Tokens.anim } }
    }
    contentItem: Text {
        leftPadding: 10; rightPadding: 28
        text: control.displayText; font: control.font; color: Tokens.text
        verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
    }
    indicator: Canvas {
        x: control.width - width - 10; y: (control.height - height) / 2; width: 10; height: 6
        onPaint: { var c = getContext("2d"); c.clearRect(0, 0, width, height); c.fillStyle = "#D6A65E"; c.beginPath(); c.moveTo(0, 0); c.lineTo(10, 0); c.lineTo(5, 6); c.closePath(); c.fill() }
    }
    delegate: ItemDelegate {
        id: dlg
        required property var modelData
        required property int index
        width: control.width; height: 32
        contentItem: Text { text: dlg.modelData; font: control.font; color: dlg.highlighted ? Tokens.champagne : Tokens.text; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
        background: Rectangle { radius: 6; color: dlg.highlighted ? "#4A3C25" : "transparent" }
        highlighted: control.highlightedIndex === index
    }
    popup: Popup {
        y: control.height + 4; width: control.width; padding: 4
        implicitHeight: Math.min(contentItem.implicitHeight + 8, 260)
        contentItem: ListView { clip: true; implicitHeight: contentHeight; model: control.popup.visible ? control.delegateModel : null; currentIndex: control.highlightedIndex
            ScrollBar.vertical: ScrollBar { width: 8 } }
        background: Rectangle { radius: Tokens.btnRadius; color: Tokens.card; border.width: 1; border.color: Tokens.bronze }
    }
}
