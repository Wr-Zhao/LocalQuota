"""LocalQuota Windows Chrome/Edge Native Messaging host. No network or browser credentials."""

from __future__ import annotations

import contextlib
import ctypes
import datetime as dt
import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Iterator

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None  # type: ignore[assignment]

try:
    from localquota.paths import EXTENSION_ORIGIN, HOST_NAME, app_root, data_dir
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from localquota.paths import EXTENSION_ORIGIN, HOST_NAME, app_root, data_dir

ORIGIN = EXTENSION_ORIGIN
BASE = data_dir()
CONFIG = "binding.json"

# Registry paths under HKCU for Chromium-based browsers on Windows.
BROWSER_REG_PATHS: dict[str, str] = {
    "Chrome": rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}",
    "Edge": rf"Software\Microsoft\Edge\NativeMessagingHosts\{HOST_NAME}",
    "Brave": rf"Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\{HOST_NAME}",
    "Chromium": rf"Software\Chromium\NativeMessagingHosts\{HOST_NAME}",
    "Chrome Beta": rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}",
    "Chrome Canary": rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}",
    "Arc": rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}",
}
BROWSERS = list(BROWSER_REG_PATHS.keys())
ISSUES = {
    "login",
    "redirect",
    "no_window",
    "timeout",
    "dom_miss",
    "email_miss",
    "format",
    "account",
    "interrupted",
    "page",
}

# Win32 constants for watch.lock ownership detection
_GENERIC_WRITE = 0x40000000
_FILE_SHARE_READ = 0x00000001
_CREATE_ALWAYS = 2
_OPEN_EXISTING = 3
_FILE_ATTRIBUTE_NORMAL = 0x00000080
_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
_ERROR_SHARING_VIOLATION = 32


def _create_file_win(path: Path, creation: int) -> tuple[int, int]:
    """Open file with GENERIC_WRITE and FILE_SHARE_READ only. Returns (handle, last_error)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = ctypes.c_void_p
    handle = kernel32.CreateFileW(
        str(path),
        _GENERIC_WRITE,
        _FILE_SHARE_READ,
        None,
        creation,
        _FILE_ATTRIBUTE_NORMAL,
        None,
    )
    err = ctypes.get_last_error()
    return (handle if handle is not None else _INVALID_HANDLE_VALUE), err


def _close_handle_win(handle: int) -> None:
    if handle and handle != _INVALID_HANDLE_VALUE:
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))


def is_watch_connected(base_dir: Path | None = None) -> bool:
    """Return True if a watch() native-host instance currently owns watch.lock."""
    target = (base_dir or BASE) / "watch.lock"
    if not target.exists():
        return False
    handle, err = _create_file_win(target, _OPEN_EXISTING)
    if handle == _INVALID_HANDLE_VALUE:
        return err == _ERROR_SHARING_VIOLATION
    _close_handle_win(handle)
    return False


@contextlib.contextmanager
def _exclusive_lock(lock_path: Path, timeout: float = 5.0) -> Iterator[None]:
    """Cross-process exclusive lock using Win32 CreateFileW sharing semantics."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    handle = _INVALID_HANDLE_VALUE
    while True:
        handle, err = _create_file_win(lock_path, _CREATE_ALWAYS)
        if handle != _INVALID_HANDLE_VALUE:
            break
        if err != _ERROR_SHARING_VIOLATION or time.monotonic() >= deadline:
            raise OSError(f"Unable to acquire lock {lock_path} (winerr={err})")
        time.sleep(0.02)
    try:
        yield
    finally:
        _close_handle_win(handle)


def browser() -> str:
    if not (BASE / CONFIG).exists():
        return "Chrome"
    return json.loads((BASE / CONFIG).read_bytes()).get("browser", "Chrome")


def host_manifest_path(name: str) -> Path:
    safe = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return BASE / f"native-host-{safe}.json"


def persist(rows: list[dict[str, Any]], name: str) -> None:
    save(BASE / CONFIG, dict(accounts=rows, browser=name))


def issue(key: str) -> Path:
    return cache(key).with_suffix(".issue")


def save(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, allow_nan=False, ensure_ascii=False)
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


def _write_native_host_cmd() -> Path:
    """Ensure native-host.cmd exists and points to the current Python interpreter."""
    runner = app_root() / "native-host.cmd"
    bridge_script = Path(__file__).resolve()
    py_exe = sys.executable
    if py_exe.lower().endswith("pythonw.exe"):
        candidate = Path(py_exe).with_name("python.exe")
        if candidate.exists():
            py_exe = str(candidate)
    content = (
        "@echo off\r\n"
        f'"{py_exe}" -I -B "{bridge_script}" %*\r\n'
    )
    if not runner.exists() or runner.read_text(encoding="utf-8", errors="ignore") != content:
        runner.write_text(content, encoding="utf-8")
    return runner


def register_registry(name: str, manifest_path: Path) -> None:
    if winreg is None:
        return
    reg_path = BROWSER_REG_PATHS[name]
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(manifest_path))


def unregister_registry(name: str) -> None:
    if winreg is None:
        return
    reg_path = BROWSER_REG_PATHS[name]
    with contextlib.suppress(FileNotFoundError, OSError):
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, reg_path)


def install(name: str) -> Path:
    runner = _write_native_host_cmd()
    manifest_path = host_manifest_path(name)
    save(
        manifest_path,
        dict(
            name=HOST_NAME,
            description="LocalQuota Gemini usage",
            path=str(runner),
            type="stdio",
            allowed_origins=[ORIGIN],
        ),
    )
    register_registry(name, manifest_path)
    return manifest_path


def uninstall(name: str) -> None:
    host_manifest_path(name).unlink(missing_ok=True)
    unregister_registry(name)


def accounts() -> list[dict[str, Any]]:
    if not (BASE / CONFIG).exists():
        return []
    return json.loads((BASE / CONFIG).read_bytes())["accounts"]


def cache(key: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        raise ValueError("Invalid account key")
    return BASE / f"usage-{key}.json"


def bind(email: str, slot: int, label: str, name: str | None = None) -> None:
    previous = browser()
    name = name or previous
    if name not in BROWSER_REG_PATHS:
        raise ValueError("请选择支持的浏览器")
    email = email.strip().lower()
    label = label.strip()
    if not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]+", email):
        raise ValueError("请填写完整的 Google 邮箱")
    if not 0 <= slot <= 99:
        raise ValueError("账号序号应为 0 到 99")
    if not label or not label.isprintable() or len(label) > 16:
        raise ValueError("昵称需为 1 到 16 个可见字符")
    key = hashlib.sha256(email.encode()).hexdigest()
    rows = [x for x in accounts() if x["account"] != key]
    if any(x["slot"] == slot for x in rows):
        raise ValueError("账号序号已绑定，请检查浏览器中的登录顺序")
    if any(x["label"] == label for x in rows):
        raise ValueError("请换一个未使用的昵称")
    rows.append(dict(account=key, slot=slot, label=label, enabled=True))
    install(name)
    persist(rows, name)
    if previous != name:
        host_manifest_path(previous).unlink(missing_ok=True)
        if BROWSER_REG_PATHS[previous] != BROWSER_REG_PATHS[name]:
            unregister_registry(previous)
    issue(key).unlink(missing_ok=True)


def change(op: str, key: str) -> None:
    rows = accounts()
    item = next(x for x in rows if x["account"] == key)
    if op == "--toggle":
        item["enabled"] = not item["enabled"]
    elif op == "--remove":
        rows.remove(item)
        cache(key).unlink(missing_ok=True)
    issue(key).unlink(missing_ok=True)
    if rows:
        persist(rows, browser())
    else:
        uninstall(browser())
        (BASE / CONFIG).unlink(missing_ok=True)


def disconnect_all() -> None:
    for item in accounts():
        cache(item["account"]).unlink(missing_ok=True)
        issue(item["account"]).unlink(missing_ok=True)
    uninstall(browser())
    (BASE / CONFIG).unlink(missing_ok=True)


def limit(data: dict[str, Any], weekly: bool, now: dt.datetime) -> dict[str, float]:
    used = data["used"]
    if type(used) is not int or not 0 <= used <= 100:
        raise ValueError("Invalid used percent")
    m = re.fullmatch(r"(?:(\d{1,2})月(\d{1,2})日)?(\d{1,2}):(\d\d)", data["reset"])
    if not m:
        raise ValueError("Invalid reset time format")
    t = dt.time(int(m[3]), int(m[4]))
    if m[1]:
        md = (int(m[1]), int(m[2]))
        year_bump = int(md < (now.month, now.day) and now.month == 12 and md[0] == 1)
        day = dt.date(now.year + year_bump, *md)
    else:
        day = now.date()
    reset = dt.datetime.combine(day, t)
    if not m[1] and reset < now - dt.timedelta(seconds=120):
        reset += dt.timedelta(days=1)
    if not -120 <= (reset - now).total_seconds() < (8 * 86400 if weekly else 12 * 3600):
        raise ValueError("Reset time out of expected window")
    if reset < now:
        reset = now
    return dict(pct=100 - used, reset=reset.timestamp())


def refresh_request():
    path=BASE/'refresh.request'
    try:
        with path.open() as f:
            if time.time()-os.fstat(f.fileno()).st_mtime>90: return None
            request=json.load(f)
        if not isinstance(request,dict) or not re.fullmatch(r'[a-f0-9-]{36}',request.get('id','')):
            return None
        return request
    except (OSError, ValueError, TypeError):
        return None

def refresh_ack():
    try: return json.loads((BASE/'refresh.ack').read_text()).get('id')
    except (OSError, ValueError, AttributeError): return None

def actual_slot(path):
    m=re.fullmatch(r'/u/(\d{1,2})/usage/?',path)
    return int(m[1]) if m else None

def handle(msg):
    all_rows=accounts()
    rows=[x for x in all_rows if x['enabled']]
    if msg.get('op')=='claim':
        request=refresh_request()
        if (not request or request['id']!=msg.get('id') or request['id']==refresh_ack()
            or ('wakeSlot' in request)!=bool(msg.get('wake'))
            or not any(request.get('account') in (None,r['account']) for r in rows)):
            return dict(status='interrupted')
        save(BASE/'refresh.ack',dict(id=request['id']))
        return dict(status='ok',account=request.get('account'),wakeSlot=request.get('wakeSlot'))
    if msg.get('op')=='config':
        try: interval=int((BASE/'interval').read_text())
        except (OSError,ValueError): interval=10
        result=dict(slots=[x['slot'] for x in rows],interval=interval if interval in (0,3,5,10,15,30) else 10)
        if msg.get('bindings'):
            result['bindings']=[dict(slot=r['slot'],account=r['account']) for r in rows]
        return result
    if msg.get('op')=='relocate':
        proposals={e['account']:(e['from'],actual_slot(e['pathname'])) for e in msg['locations']}
        moving={r['account']:proposals[r['account']][1] for r in rows
                if r['account'] in proposals and proposals[r['account']][0]==r['slot']
                and proposals[r['account']][1] not in (None,r['slot'])}
        # Resolve independent moves and permutations without displacing disabled bindings.
        for key,slot in list(moving.items()):
            if list(moving.values()).count(slot)>1:
                for other in [k for k,v in moving.items() if v==slot]: moving.pop(other)
        while True:
            occupied={r['slot'] for r in all_rows if r['account'] not in moving}
            remaining={k:v for k,v in moving.items() if v not in occupied}
            if remaining==moving: break
            moving=remaining
        if moving:
            for r in all_rows:
                if r['account'] in moving: r['slot']=moving[r['account']]
            persist(all_rows,browser())
        return dict(status='ok')
    if msg.get('op')=='reorder':
        # Require a complete, unambiguous permutation of the enabled bindings.
        # A default account shown for multiple URLs is never sufficient evidence.
        slots=msg['slots']
        if (not rows or len(slots)!=len(rows) or
            {e['account'] for e in slots}!={r['account'] for r in rows} or
            not all(type(e['slot'])==int for e in slots) or
            {e['slot'] for e in slots}!={r['slot'] for r in rows}):
            return dict(status='account')
        mapping={e['account']:e['slot'] for e in slots}
        all_rows=accounts()
        for r in all_rows:
            if r['enabled']: r['slot']=mapping[r['account']]
        persist(all_rows,browser())
        return dict(status='ok')
    key=msg.get('account')
    item=next((x for x in rows if x['account']==key),None) if key and (
        msg.get('op')=='issue' or 'pathname' in msg
    ) else next((x for x in rows if x['slot']==msg.get('slot')),None)
    if msg.get('op')=='issue' and item and msg.get('code') in ISSUES:
        save(issue(item['account']),msg['code'])
        return dict(status='ok')
    if msg.get('op')!='save' or not item or msg.get('account')!=item['account']: return dict(status='account')
    if 'pathname' in msg and not re.fullmatch(r'/(?:u/\d+/)?usage/?',msg['pathname']):
        return dict(status='format')
    now=dt.datetime.now()
    pair=dict(short=limit(msg['short'],False,now),week=limit(msg['week'],True,now),at=now.timestamp(),source='web')
    save(cache(item['account']),pair)
    issue(item['account']).unlink(missing_ok=True)
    return dict(status='ok')

def send(obj: dict[str, Any]) -> None:
    payload = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(struct.pack("=I", len(payload)) + payload)
    sys.stdout.buffer.flush()


def watch(poll_interval: float = 0.2) -> None:
    """Keep native messaging connection alive and push config/refresh events."""
    request = BASE / "refresh.request"
    prefs = BASE / "interval"
    watch_lock = BASE / "watch.lock"
    BASE.mkdir(parents=True, exist_ok=True)

    def stamp(path: Path) -> int:
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return 0

    def config_stamp() -> tuple[int, int]:
        return (stamp(BASE / CONFIG), stamp(prefs))

    handle, err = _create_file_win(watch_lock, _CREATE_ALWAYS)
    if handle == _INVALID_HANDLE_VALUE:
        # Another watch process may still be shutting down; brief wait
        time.sleep(0.25)
        handle, err = _create_file_win(watch_lock, _CREATE_ALWAYS)
    stop_event = threading.Event()

    def _stdin_watcher() -> None:
        try:
            # Blocks until Chrome closes stdin pipe or sends unexpected data.
            sys.stdin.buffer.read(1)
        except Exception:
            pass
        finally:
            stop_event.set()

    watcher_thread = threading.Thread(target=_stdin_watcher, daemon=True)
    watcher_thread.start()

    try:
        stamp0 = config_stamp()
        previous = None
        heartbeat = time.monotonic() + 20
        send({"ready": True})
        while not stop_event.is_set() and (BASE / CONFIG).exists():
            if stop_event.wait(poll_interval):
                break
            if not (BASE / CONFIG).exists():
                break
            latest = config_stamp()
            if latest != stamp0:
                stamp0 = latest
                send({"configure": True})
            current = stamp(request)
            if current and current != previous:
                previous = current
                payload = refresh_request()
                if payload and "wakeSlot" not in payload and payload["id"] != refresh_ack():
                    send({"refresh": payload["id"]})
            if time.monotonic() >= heartbeat:
                send({"ping": True})
                heartbeat = time.monotonic() + 20
    except (BrokenPipeError, OSError):
        pass
    finally:
        _close_handle_win(handle)


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(1)
    arg = sys.argv[1]
    BASE.mkdir(parents=True, exist_ok=True)

    if arg == "--bind":
        with _exclusive_lock(BASE / ".lock"):
            info = json.load(sys.stdin)
            try:
                bind(info["email"], info["slot"], info["label"], info.get("browser"))
            except ValueError as e:
                sys.exit(str(e))
            except OSError:
                sys.exit("无法保存绑定，请检查本机目录写入权限")
        return

    if arg in ("--toggle", "--remove"):
        with _exclusive_lock(BASE / ".lock"):
            change(arg, json.load(sys.stdin)["account"])
        return

    if arg == "--disconnect":
        with _exclusive_lock(BASE / ".lock"):
            disconnect_all()
        return

    # On Windows, Chrome may pass parent window handle or origin as argv; accept origin anywhere in argv.
    if ORIGIN not in sys.argv[1:]:
        raise SystemExit(1)

    try:
        raw_len = sys.stdin.buffer.read(4)
        if len(raw_len) != 4:
            raise ValueError("Short header")
        size = struct.unpack("=I", raw_len)[0]
        if not 0 < size <= 16384:
            raise ValueError("Invalid message length")
        raw_body = sys.stdin.buffer.read(size)
        if len(raw_body) != size:
            raise ValueError("Short body")
        msg = json.loads(raw_body.decode("utf-8"))
        if msg.get("op") == "watch":
            watch()
            return
        with _exclusive_lock(BASE / ".lock"):
            response = handle(msg)
    except Exception:
        response = {"status": "format"}
    send(response)


if __name__ == "__main__":
    main()
