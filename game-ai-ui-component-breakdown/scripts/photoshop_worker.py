"""macOS PSD transport. Only a worker launched by this helper can receive JSX."""
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import time

BRIDGE = Path(__file__).with_suffix(".js")
STATE = Path.home() / "Library/Application Support/game-ai-ui-to-psd"
FOREGROUND = "AI 专用 Photoshop 正在前台，已暂停。请保持 Photoshop 打开，切回第一个 PS 或 Codex 后继续。"


def bridge(op, **args):
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-l", "JavaScript", str(BRIDGE)],
            input=json.dumps(dict(op=op, **args)), text=True, encoding="utf-8",
            capture_output=True, timeout=130 if op == "send" else 30,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Photoshop 专用进程超时，请先核对进程和输出，不要重复提交") from exc
    if result.returncode:
        if "PHOTOSHOP_FOREGROUND" in result.stderr:
            raise ValueError(FOREGROUND)
        raise ValueError("Photoshop 双进程调用失败：" + result.stderr.strip())
    return result.stdout.rstrip("\r\n") if op == "send" else json.loads(result.stdout)


def version(identity):
    path = Path(identity["path"])
    with (path / "Contents/Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    if (info.get("CFBundleIdentifier") != "com.adobe.Photoshop"
            or "beta" in str(path).lower()
            or path / "Contents/MacOS" / info["CFBundleExecutable"] != Path(identity["executable"])):
        raise ValueError("需要 Photoshop 正式版的原始安装路径")
    return info["CFBundleShortVersionString"]


def select(state):
    apps = bridge("list")
    if not apps:
        raise ValueError("请先打开日常使用的 Photoshop，技能只自动启动第二个进程")
    pair = json.loads(state.read_text()) if state.exists() else {}
    if len(apps) == 1:
        primary = apps[0]["id"]
        if primary == pair.get("worker"):
            raise ValueError("只剩 AI 专用进程，主进程已退出，已停止")
        if not apps[0]["ready"]:
            raise ValueError("请等待主 Photoshop 启动完成")
        release = version(primary)
        worker = bridge("launch", primary=primary)
        if (worker["pid"] == primary["pid"] or not worker["started"]
                or worker["path"] != primary["path"] or worker["executable"] != primary["executable"]):
            raise ValueError("未取得独立的同版本 Photoshop 进程")
        pair = dict(primary=primary, worker=worker, release=release)
        tmp = state.with_suffix(".tmp")
        tmp.write_text(json.dumps(pair))
        tmp.replace(state)
    elif len(apps) != 2 or not pair:
        raise ValueError("发现未登记的 Photoshop 实例，无法确定专用进程，已停止")
    primary, worker = pair["primary"], pair["worker"]
    if (primary["pid"] == worker["pid"] or primary["path"] != worker["path"]
            or primary["executable"] != worker["executable"] or version(primary) != pair["release"]):
        raise ValueError("Photoshop 安装或进程身份已变化，已停止")
    deadline = time.monotonic() + 60
    while True:
        by_pid = {a["id"]["pid"]: a for a in apps}
        if len(apps) == 2 and all(by_pid.get(i["pid"], {}).get("id") == i for i in (primary, worker)):
            if all(a["ready"] for a in apps):
                if by_pid[worker["pid"]]["active"]:
                    raise ValueError(FOREGROUND)
                return pair
        elif len(apps) != 1 or apps[0]["id"] != primary:
            raise ValueError("Photoshop 进程与登记信息不符，拒绝接管其他实例")
        if time.monotonic() >= deadline:
            raise ValueError("第二个 Photoshop 启动超时，未发送排版指令")
        time.sleep(0.5)
        apps = bridge("list")


def run_worker(script):
    import fcntl
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("AI 专用 Photoshop 正在执行另一项任务，请稍后重试") from exc
        pair = select(STATE / "worker.json")
        primary, worker = pair["primary"], pair["worker"]
        print(f"Photoshop 主进程 {primary['pid']}，AI 专用进程 {worker['pid']}", file=sys.stderr)
        guard = ('if (app.documents.length !== 0) throw Error("AI Photoshop has open documents");\n'
                 'if (app.version !== ' + json.dumps(pair["release"]) +
                 ') throw Error("Photoshop version changed");\n')
        return bridge("send", primary=primary, worker=worker, script=guard + script)
