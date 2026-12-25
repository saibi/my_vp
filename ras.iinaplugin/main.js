// Copyright (c) 2026 Youngmin Kim
// SPDX-License-Identifier: MIT

// 메뉴와 단축키로 engine.py를 켜고 끈다. 나머지 일은 엔진이 mpv IPC로 직접 한다.
const { console, core, menu, mpv, utils } = iina;

const PYTHON = "/opt/homebrew/bin/python3";
// 플러그인 폴더의 경로를 알려주는 API가 없어서 이 스크립트의 URL에서 얻는다
const ENGINE = decodeURIComponent(new Error().sourceURL.replace(/^file:\/\//, "")).replace(/main\.js$/, "engine.py");

let running = false;
let stopTimer = null;
let socket = null; // 엔진이 알려준 IPC 소켓
let previousSocket = "";

const item = menu.item("자동 자막 사용", () => (running ? stop() : start()), {
  keyBinding: "Alt+Meta+k",
});
menu.addItem(item);

function start() {
  if (!utils.fileInPath(PYTHON)) {
    core.osd("자동 자막: Homebrew python이 없습니다 (brew install python)");
    return;
  }
  setRunning(true);
  let buffer = "";
  const onStdout = (data) => {
    const lines = (buffer + data).split("\n");
    buffer = lines.pop();
    lines.forEach(handle);
  };
  // 엔진이 도는 동안 이 창의 다른 exec는 끝나지 않는다. 그래서 끄기는 script-message로 보낸다.
  utils.exec(PYTHON, [ENGINE], undefined, onStdout).then(
    (result) => finish(result.status, result.stderr),
    (error) => finish(-1, String(error))
  );
}

function handle(line) {
  if (line.startsWith("SOCK ") && !socket) {
    socket = line.slice(5);
    previousSocket = mpv.getString("input-ipc-server") || "";
    mpv.set("input-ipc-server", socket);
  }
  else if (line.startsWith("MSG ")) core.osd("자동 자막: " + line.slice(4));
}

function stop() {
  if (stopTimer) return;
  const send = () => mpv.command("script-message", ["ras-stop"]);
  send();
  // 엔진이 아직 연결하기 전이면 신호를 놓치므로 끝날 때까지 다시 보낸다
  stopTimer = setInterval(send, 1000);
}

function finish(status, stderr) {
  // 사용자가 껐을 때만 되돌린다. IINA 종료나 창 닫기로 끝났을 때 mpv 속성을 읽으면 IINA가 충돌할 수 있다
  if (stopTimer && socket && mpv.getString("input-ipc-server") === socket) mpv.set("input-ipc-server", previousSocket);
  if (stopTimer) clearInterval(stopTimer);
  stopTimer = null;
  socket = null;
  setRunning(false);
  if (status !== 0) {
    console.error("engine exited " + status + ": " + String(stderr).slice(-1000));
    core.osd("자동 자막이 오류로 끝났습니다 (~/Library/Logs/my_vp-ras.log)");
  }
}

function setRunning(on) {
  running = on;
  item.selected = on;
  menu.forceUpdate();
}
