import QtQuick
import Qt5Compat.GraphicalEffects
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import qs
import qs.services
import qs.modules.common
import qs.modules.common.widgets

Scope {
    id: root

    property string statusText: "paused"
    property string statusMessage: ""
    property var lyricLines: []
    property int currentLineIndex: -1

    readonly property var cfg: Config.options.background.widgets.liveLyrics
    readonly property bool overlayActive: (cfg.active ?? false) && (cfg.overlayMode ?? true)
    readonly property bool uniformMode: cfg.uniformMode ?? false
    readonly property bool noWindowsOnWorkspace: !HyprlandData.activeWorkspace
        || HyprlandData.windowList.filter(w => w.workspace && w.workspace.id === HyprlandData.activeWorkspace.id).length === 0

    IpcHandler {
        target: "liveLyrics"
        function toggle(): void {
            root.cfg.active = !root.cfg.active;
        }
        function toggleOverlay(): void {
            root.cfg.overlayMode = !root.cfg.overlayMode;
        }
        function toggleFormat(): void {
            root.cfg.uniformMode = !root.cfg.uniformMode;
        }
        function resync(): void {
            if (!root.cfg.active) {
                root.cfg.active = true;
            } else if (root.overlayActive) {
                daemonProc.write("resync\n");
            }
        }
        function offsetMinus(): void {
            if (root.overlayActive) daemonProc.write("offset:-500\n");
        }
        function offsetPlus(): void {
            if (root.overlayActive) daemonProc.write("offset:500\n");
        }
    }

    Process {
        id: daemonProc
        running: root.overlayActive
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
                        Qt.callLater(() => lyricsList.positionViewAtIndex(Math.max(0, root.currentLineIndex), ListView.Center));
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

    PanelWindow {
        id: overlayWin
        visible: root.overlayActive && (root.lyricLines.length > 0 || root.statusMessage !== "")
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        exclusiveZone: 0
        WlrLayershell.namespace: "quickshell:liveLyricsOverlay"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        mask: Region { item: root.noWindowsOnWorkspace ? dragArea : null }

        anchors {
            top: true
            left: true
        }
        margins {
            top: Math.max(0, Math.min((overlayWin.screen ? overlayWin.screen.height - overlayWin.height : 720), root.cfg.overlayY ?? 640))
            left: Math.max(0, Math.min((overlayWin.screen ? overlayWin.screen.width - overlayWin.width : 1200), root.cfg.overlayX ?? 600))
        }
        implicitWidth: 720
        implicitHeight: 360

        MouseArea {
            id: dragArea
            anchors.fill: parent
            enabled: root.noWindowsOnWorkspace
            cursorShape: enabled ? Qt.SizeAllCursor : Qt.ArrowCursor
            property real pressGlobalX: 0
            property real pressGlobalY: 0
            property real startX: 0
            property real startY: 0
            property bool dragged: false

            onPressed: mouse => {
                const gp = mapToGlobal(mouse.x, mouse.y);
                pressGlobalX = gp.x;
                pressGlobalY = gp.y;
                startX = root.cfg.overlayX ?? 600;
                startY = root.cfg.overlayY ?? 640;
                dragged = false;
            }
            onPositionChanged: mouse => {
                if (!pressed) return;
                const gp = mapToGlobal(mouse.x, mouse.y);
                const dx = gp.x - pressGlobalX;
                const dy = gp.y - pressGlobalY;
                if (Math.abs(dx) > 4 || Math.abs(dy) > 4) dragged = true;
                if (dragged) {
                    const maxX = overlayWin.screen ? overlayWin.screen.width - overlayWin.width : 1200;
                    const maxY = overlayWin.screen ? overlayWin.screen.height - overlayWin.height : 720;
                    root.cfg.overlayX = Math.max(0, Math.min(maxX, startX + dx));
                    root.cfg.overlayY = Math.max(0, Math.min(maxY, startY + dy));
                }
            }
            onClicked: {
                if (!dragged) root.cfg.uniformMode = !root.cfg.uniformMode;
            }
        }

        Text {
            anchors.centerIn: parent
            width: parent.width * 0.9
            visible: root.lyricLines.length === 0 && root.statusMessage !== ""
            text: root.statusMessage
            color: "#F8FAFC"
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
                color: Qt.rgba(0, 0, 0, 0.9)
            }
        }

        ListView {
            id: lyricsList
            anchors.fill: parent
            anchors.margins: 8
            visible: root.lyricLines.length > 0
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
                color: Qt.rgba(0, 0, 0, 0.92)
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

                    Behavior on opacity { NumberAnimation { duration: 240 } }
                    Behavior on font.pixelSize { NumberAnimation { duration: 220 } }
                }
            }
        }
    }
}
