import QtQuick
import Qt5Compat.GraphicalEffects
import Quickshell
import Quickshell.Io
import qs
import qs.services
import qs.modules.common
import qs.modules.common.widgets
import qs.modules.ii.background.widgets

AbstractBackgroundWidget {
    id: root
    configEntryName: "liveLyrics"
    hoverEnabled: true

    property string statusText: "paused"
    property string statusMessage: ""
    property var lyricLines: []
    property int currentLineIndex: -1

    readonly property bool activeListening: root.configEntry.enable && root.configEntry.active
    readonly property bool uniformMode: root.configEntry.uniformMode ?? false

    implicitWidth: 600
    implicitHeight: 420

    onClicked: (mouse) => {
        if (mouse.button === Qt.LeftButton && !root.drag.active) {
            root.configEntry.uniformMode = !root.configEntry.uniformMode;
        }
    }

    IpcHandler {
        target: "liveLyrics"
        function toggle(): void {
            root.configEntry.active = !root.configEntry.active;
        }
        function toggleFormat(): void {
            root.configEntry.uniformMode = !root.configEntry.uniformMode;
        }
        function resync(): void {
            if (!root.configEntry.active) {
                root.configEntry.active = true;
            } else {
                daemonProc.write("resync\n");
            }
        }
        function offsetMinus(): void {
            if (root.activeListening) daemonProc.write("offset:-500\n");
        }
        function offsetPlus(): void {
            if (root.activeListening) daemonProc.write("offset:500\n");
        }
    }

    Process {
        id: daemonProc
        running: root.activeListening
        command: [
            Quickshell.env("HOME") + "/.local/share/hypr-live-lyrics/.venv/bin/python3",
            Quickshell.env("HOME") + "/.local/share/hypr-live-lyrics/lyrics_daemon.py"
        ]
        stdinEnabled: true
        stdout: SplitParser {
            onRead: data => {
                try {
                    const obj = JSON.parse(data);
                    root.statusText = obj.status || "idle";
                    if (obj.status === "synced_init") {
                        root.lyricLines = obj.lines || [];
                        root.currentLineIndex = obj.currentIndex !== undefined ? obj.currentIndex : -1;
                        root.statusMessage = "";
                    } else if (obj.status === "synced") {
                        root.currentLineIndex = obj.currentIndex !== undefined ? obj.currentIndex : -1;
                        root.statusMessage = "";
                    } else {
                        root.lyricLines = [];
                        root.currentLineIndex = -1;
                        root.statusMessage = obj.current || "";
                    }
                } catch (e) {}
            }
        }
        onRunningChanged: {
            if (!running) {
                root.statusText = "paused";
                root.statusMessage = "";
                root.lyricLines = [];
                root.currentLineIndex = -1;
            }
        }
    }

    // Status message while listening / detecting
    Text {
        anchors.centerIn: parent
        width: parent.width * 0.88
        visible: root.activeListening && root.lyricLines.length === 0 && root.statusMessage !== ""
        text: root.statusMessage
        color: "#E2E8F0"
        font.family: "Space Grotesk"
        font.pixelSize: 28
        font.weight: Font.Bold
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap

        layer.enabled: true
        layer.effect: DropShadow {
            horizontalOffset: 0
            verticalOffset: 2
            radius: 10
            samples: 16
            color: Qt.rgba(0, 0, 0, 0.85)
        }
    }

    // Plain 5-6 line smooth-scrolling lyrics
    ListView {
        id: lyricsList
        anchors.fill: parent
        anchors.margins: 8
        visible: root.activeListening && root.lyricLines.length > 0
        clip: true
        interactive: false
        spacing: 10
        model: root.lyricLines
        currentIndex: root.currentLineIndex >= 0 ? root.currentLineIndex : 0
        highlightRangeMode: ListView.StrictlyEnforceRange
        preferredHighlightBegin: height * 0.36
        preferredHighlightEnd: height * 0.54
        highlightMoveDuration: 340

        layer.enabled: true
        layer.effect: DropShadow {
            horizontalOffset: 0
            verticalOffset: 2
            radius: 10
            samples: 16
            color: Qt.rgba(0, 0, 0, 0.88)
        }

        delegate: Item {
            id: lineDelegate
            required property string modelData
            required property int index

            readonly property bool isCurrent: lineDelegate.index === root.currentLineIndex
            readonly property int dist: Math.abs(lineDelegate.index - Math.max(0, root.currentLineIndex))

            width: lyricsList.width
            height: lineTxt.implicitHeight + 4

            Text {
                id: lineTxt
                width: parent.width
                text: lineDelegate.modelData
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                font.family: "Space Grotesk"
                font.pixelSize: root.uniformMode ? 20 : (lineDelegate.isCurrent ? 27 : (lineDelegate.dist === 1 ? 21 : (lineDelegate.dist === 2 ? 19 : 17)))
                font.weight: root.uniformMode ? Font.SemiBold : (lineDelegate.isCurrent ? Font.Bold : (lineDelegate.dist === 1 ? Font.DemiBold : Font.Medium))
                color: root.uniformMode ? "#F8FAFC" : (lineDelegate.isCurrent ? "#FFFFFF" : (lineDelegate.dist === 1 ? "#F1F5F9" : "#E2E8F0"))
                opacity: root.uniformMode ? 0.92 : (lineDelegate.isCurrent ? 1.0 : (lineDelegate.dist === 1 ? 0.85 : (lineDelegate.dist === 2 ? 0.62 : 0.38)))

                Behavior on opacity {
                    NumberAnimation { duration: 240 }
                }
                Behavior on font.pixelSize {
                    NumberAnimation { duration: 220 }
                }
            }
        }
    }
}
