"""Shared background transport for trusted bundled Photoshop templates."""
import argparse
import json
import os
import plistlib
from pathlib import Path
import shutil
import time
import subprocess
import sys
from tempfile import TemporaryDirectory

MAC = """use framework "AppKit"
use scripting additions
set dataIn to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
set sourceText to (current application's NSString's alloc()'s initWithData:dataIn encoding:4) as text
set instances to current application's NSRunningApplication's runningApplicationsWithBundleIdentifier:"com.adobe.Photoshop"
if (instances's |count|()) is not 1 then error "需要唯一运行中的 Photoshop"
if (instances's firstObject()'s isActive()) as boolean then error "PHOTOSHOP_FOREGROUND Photoshop 正在前台"
with timeout of 120 seconds
    set appPath to (instances's firstObject()'s bundleURL()'s |path|()) as text
    using terms from application id "com.adobe.Photoshop"
        tell application appPath to do javascript sourceText
    end using terms from
end timeout"""
WINDOWS = """
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class Focus {
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint id);
}'
$source = [Console]::In.ReadToEnd()
function Confirm-Background {
    $apps = @(Get-Process -Name Photoshop -ErrorAction SilentlyContinue |
        Where-Object { -not $_.HasExited })
    if ($apps.Count -ne 1) { throw 'Expected one live Photoshop instance' }
    $identity = "$($apps[0].Id):$($apps[0].StartTime.ToFileTimeUtc())"
    if ($expected -and $identity -ne $expected) { throw 'Photoshop instance changed' }
    [uint32]$front = 0
    if (-not [Focus]::GetWindowThreadProcessId([Focus]::GetForegroundWindow(), [ref]$front) -or
        $front -eq 0 -or $apps[0].Id -eq $front) {
        [Console]::Out.WriteLine($identity)
        exit 73
    }
    return $identity
}
$expected = $env:GAMEAI_EXPECTED_PS
$expected = Confirm-Background
$ps = [Runtime.InteropServices.Marshal]::GetActiveObject('Photoshop.Application')
$null = Confirm-Background
$ps.DoJavaScript($source)
"""


def installed_versions():
    """Inventory standard install locations even if the editor is closed."""
    if sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            for info in [*root.glob("Adobe Photoshop*/*.app/Contents/Info.plist"),
                         *root.glob("Adobe Photoshop*.app/Contents/Info.plist")]:
                try:
                    with info.open("rb") as f:
                        data = plistlib.load(f)
                    if data.get("CFBundleIdentifier") == "com.adobe.Photoshop":
                        yield str(info.parents[1]), data.get("CFBundleShortVersionString", "?")
                except (OSError, ValueError, plistlib.InvalidFileException):
                    continue
    elif sys.platform == "win32":
        root = Path(os.environ["ProgramFiles"]) / "Adobe"
        for exe in root.glob("Adobe Photoshop*/Photoshop.exe"):
            version = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "(Get-Item -LiteralPath $env:PS_EXE).VersionInfo.ProductVersion"],
                env=dict(os.environ, PS_EXE=str(exe)), capture_output=True, text=True, timeout=15)
            yield str(exe), version.stdout.strip() or "?"


def capability_check(psd):
    required = ["app.open"]
    if psd:
        required += ["app.documents.add", "PhotoshopSaveOptions", "PNGSaveOptions",
                     "executeAction", "executeActionGet", "ActionDescriptor", "ActionReference"]
    checks = ["typeof " + name + " != 'function'" for name in required]
    checks.append("typeof DialogModes == 'undefined' || typeof DialogModes.NO == 'undefined'")
    return ("if (" + " || ".join(checks) +
            ") throw Error('Photoshop ' + app.version + ' lacks required JSX APIs');\n")


def _wait_background(pid):
    """Observe foreground ownership without sending input or changing focus."""
    import ctypes
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = ctypes.c_void_p

    def foreground():
        owner = ctypes.c_ulong()
        user.GetWindowThreadProcessId(ctypes.c_void_p(user.GetForegroundWindow()),
                                      ctypes.byref(owner))
        return owner.value

    _wait_stable(pid, foreground)


def _wait_stable(pid, foreground):
    since = None
    while True:
        owner = foreground()
        now = time.monotonic()
        if owner in (0, pid):
            since = None
        elif since is None:
            since = now
        elif now - since >= 1:
            return
        time.sleep(0.1)


def _dispatch(cmd, source):
    # Only exit 73 with a valid process identity is a pre-dispatch pause.
    # Never replay a JSX call that failed, timed out or might already have run.
    expected = ""
    while True:
        options = {}
        if sys.platform == "win32":
            options = dict(env=dict(os.environ, GAMEAI_EXPECTED_PS=expected),
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        result = subprocess.run(cmd, input=source, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=130, **options)
        if sys.platform != "win32" or result.returncode != 73:
            return result
        identity = result.stdout.strip()
        pid, _, birth = identity.partition(":")
        if not pid.isdecimal() or not birth.isdecimal() or (expected and identity != expected):
            raise ValueError("Photoshop 进程身份异常，已停止派发")
        expected = identity
        print("Photoshop 正在前台或焦点暂不可用，已暂停。切到其他软件后会自动继续，无需回复。",
              file=sys.stderr, flush=True)
        _wait_background(int(pid))
        print("Photoshop 已回到后台，正在恢复执行，发送前会再次检查。",
              file=sys.stderr, flush=True)


def run_jsx(script, *, psd=True):
    # JSX 只来自随技能安装的模板。路径经 JSON 编码，文件名和图层名不作为脚本执行。
    script = capability_check(psd) + script
    if sys.platform == "darwin":
        if psd:
            from photoshop_worker import run_worker
            return run_worker(script)
        cmd, stdin = ["/usr/bin/osascript", "-e", MAC], script
    elif sys.platform == "win32":
        cmd, stdin = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS], script
    else:
        raise ValueError("未验证：需要安装本地 Photoshop 的 macOS 或 Windows 桌面")
    try:
        result = _dispatch(cmd, stdin)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Photoshop 静默任务超时，请检查编辑器中的弹窗和响应状态") from exc
    except OSError as exc:
        raise ValueError(f"无法启动 Photoshop 自动化工具：{exc}") from exc
    if result.returncode:
        if 'PHOTOSHOP_FOREGROUND' in result.stderr:
            raise ValueError('Photoshop 正在前台，已暂停自动操作。请保持 Photoshop 打开，切回其他应用后重试。')
        raise ValueError(f"调用本地 Photoshop 失败，请检查安装和自动化权限：{result.stderr.strip()}")
    return result.stdout.rstrip("\r\n")


def inspect_png(path):
    """Read dimensions from a uniquely named disposable PNG copy."""
    if path.suffix.lower() != ".png":
        raise ValueError("仅支持 PNG 组件")
    with TemporaryDirectory() as folder:
        copy = Path(folder) / (Path(folder).name + ".png")
        shutil.copyfile(path, copy)
        source = """(function(input) {
            var count = app.documents.length, prev = count ? app.activeDocument : null;
            var old = app.displayDialogs, doc = null;
            try {
                app.displayDialogs = DialogModes.NO;
                var file = File(input), opened = app.open(file);
                if (!opened || app.documents.length <= count || opened.name != file.name)
                    throw Error("Failed to open component copy");
                doc = opened;
                return [app.version, doc.width.as("px"), doc.height.as("px")].join(" ");
            } finally {
                try { if (doc) doc.close(SaveOptions.DONOTSAVECHANGES); }
                finally {
                    try { if (prev) app.activeDocument = prev; }
                    finally { app.displayDialogs = old; }
                }
            }
        })"""
        return run_jsx(source + "(" + json.dumps(str(copy)) + ");", psd=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Photoshop 静默检查 PNG，输出版本、宽高")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("png", nargs="?", type=Path)
    mode.add_argument("--check", choices=["component", "psd"], help="检测安装版本及后台 JSX 接口")
    args = parser.parse_args()
    try:
        if args.check:
            for path, version in installed_versions():
                print(f"Installed Photoshop {version}  {path}", flush=True)
            version = run_jsx("app.version;", psd=args.check == "psd")
            if not version or not version.split(".")[0].isdigit():
                raise ValueError("Photoshop 未返回可识别的版本号")
            print(f"Running Photoshop {version}  {args.check} JSX OK  {sys.platform}")
        else:
            print(inspect_png(args.png))
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))
