"""Stable Windows releases: one fixed GitHub source, no account or local feed overrides."""

import ctypes as ct
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import winreg
from contextlib import contextmanager
from ctypes import wintypes as wt
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from app_version import APP_ID, PRODUCT, PROGRAM, REPOSITORY, VERSION
from PySide6.QtCore import QIODevice, QObject, QSaveFile, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

RELEASE_API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
ALLOWED_HOSTS = frozenset(
    {
        "github.com",
        "release-assets.githubusercontent.com",
        "objects.githubusercontent.com",
    }
)
REGISTRY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"
MAX_INDEX = 512 * 1024
MAX_INSTALLER = 1024 * 1024 * 1024
DAY = 86400


class UpdateError(Exception):
    """Only safe, local, user-facing errors. Never display remote text or signed URLs."""


def version_tuple(text):
    if not isinstance(text, str) or not re.fullmatch(
        r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", text
    ):
        raise UpdateError("版本号不正确，已停止更新")
    values = tuple(map(int, text.split(".")))
    if max(values) > 65535:
        raise UpdateError("版本号超出范围")
    return values


def installed():
    if not getattr(sys, "frozen", False):
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY) as key:
            folder = Path(winreg.QueryValueEx(key, "InstallLocation")[0])
            return (folder / PROGRAM).resolve(strict=True) == Path(
                sys.executable
            ).resolve(strict=True)
    except (OSError, ValueError, TypeError):
        return False


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    size: int
    digest: str
    asset_id: int = 0


def parse_release(raw, current=VERSION):
    if len(raw) > MAX_INDEX:
        raise UpdateError("版本信息过大，已停止更新")
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise UpdateError("无法识别版本信息") from exc
    if (
        not isinstance(doc, dict)
        or doc.get("draft") is not False
        or doc.get("prerelease") is not False
    ):
        raise UpdateError("暂无可用的正式发行版")
    tag = doc.get("tag_name")
    if not isinstance(tag, str):
        raise UpdateError("找不到正式版本号")
    version = tag.removeprefix("v")
    if version_tuple(version) <= version_tuple(current):
        return None
    if doc.get("immutable") is not True:
        raise UpdateError("新版尚未锁定，已暂缓自动更新")
    filename = f"BiDuan_Window_Setup_{version}_x64.exe"
    assets = doc.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("新版缺少安装包")
    matches = [a for a in assets if isinstance(a, dict) and a.get("name") == filename]
    if len(matches) != 1 or matches[0].get("state") != "uploaded":
        raise UpdateError("未找到匹配的 64 位安装包")
    asset = matches[0]
    url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{filename}"
    if asset.get("browser_download_url") != url:
        raise UpdateError("下载来源不匹配，已停止更新")
    size = asset.get("size")
    digest = asset.get("digest")
    if type(size) is not int or not 1 <= size <= MAX_INSTALLER:
        raise UpdateError("安装包大小超出范围")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise UpdateError("发布源缺少 SHA-256 校验值")
    asset_id = asset.get("id")
    if type(asset_id) is not int or not 0 < asset_id < 2**63:
        asset_id = 0
    return Release(version, url, size, digest[7:], asset_id)


def validate_redirect(url):
    try:
        parts = urlsplit(url)
        if (
            parts.scheme == "https"
            and parts.netloc in ALLOWED_HOSTS
            and parts.path.startswith("/")
            and not parts.fragment
            and len(url) < 8192
        ):
            return
    except ValueError:
        pass
    raise UpdateError("下载跳转地址不受信任")


def file_info(path):
    dll = ct.WinDLL("version", use_last_error=True)
    get_size = dll.GetFileVersionInfoSizeW
    get_size.argtypes = [wt.LPCWSTR, ct.c_void_p]
    get_size.restype = wt.DWORD
    size = get_size(str(path), None)
    if not 0 < size <= 1024 * 1024:
        raise UpdateError("无法识别安装包版本")
    data = ct.create_string_buffer(size)
    read = dll.GetFileVersionInfoW
    read.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.c_void_p]
    read.restype = wt.BOOL
    if not read(str(path), 0, size, data):
        raise UpdateError("安装包缺少版本信息")
    query = dll.VerQueryValueW
    query.argtypes = [
        ct.c_void_p,
        wt.LPCWSTR,
        ct.POINTER(ct.c_void_p),
        ct.POINTER(wt.UINT),
    ]
    query.restype = wt.BOOL

    def field(name):
        ptr = ct.c_void_p()
        length = wt.UINT()
        if not query(data, name, ct.byref(ptr), ct.byref(length)) or not ptr.value:
            raise UpdateError("缺少产品识别信息")
        return ptr.value, length.value

    address, length = field(r"\VarFileInfo\Translation")
    if length < 4:
        raise UpdateError("缺少产品语言信息")
    lang, codepage = (wt.WORD * 2).from_address(address)

    def value(key):
        ptr, n = field(rf"\StringFileInfo\{lang:04x}{codepage:04x}\{key}")
        return ct.wstring_at(ptr, n).rstrip("\x00 ").strip()

    return {
        k: value(k)
        for k in ("ProductName", "CompanyName", "ProductVersion", "FileDescription")
    }


def verify_identity(path, version):
    info = file_info(path)
    if (
        info["ProductName"] != PRODUCT
        or info["CompanyName"] != "彼端"
        or info["ProductVersion"] != version
        or info["FileDescription"] != PRODUCT + " 安装程序"
    ):
        raise UpdateError("安装包产品或版本不一致")


@contextmanager
def locked_installer(path, release):
    # Hold a read-only sharing handle from verification until Windows creates the process.
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    acquire = kernel.CreateFileW
    acquire.argtypes = [
        wt.LPCWSTR,
        wt.DWORD,
        wt.DWORD,
        ct.c_void_p,
        wt.DWORD,
        wt.DWORD,
        wt.HANDLE,
    ]
    acquire.restype = wt.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [wt.HANDLE]
    close.restype = wt.BOOL
    if path.is_symlink() or path.parent.is_symlink() or path.parent.is_junction():
        raise UpdateError("更新缓存位置异常")
    handle = acquire(str(path), 0x80000000, 1, None, 3, 0x80, None)
    if handle == ct.c_void_p(-1).value:
        raise UpdateError("安装包已移动或正被占用")
    try:
        if path.stat().st_size != release.size:
            raise UpdateError("安装包不完整，请重试")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != release.digest:
                raise UpdateError("安装包校验失败，已停止更新")
        verify_identity(path, release.version)
        yield
    finally:
        close(handle)


def install_command(path, reopen, tray=False):
    # No shell, no remote arguments and no change of installation directory or privileges.
    return [
        str(path),
        "/VERYSILENT",
        "/SUPPRESSMSGBOXES",
        "/SP-",
        "/NORESTART",
        "/NORESTARTAPPLICATIONS",
        "/NOCLOSEAPPLICATIONS",
        "/BDUPDATE=1",
        f"/BDREOPEN={2 if reopen and tray else int(bool(reopen))}",
    ]


class Updater(QObject):
    changed = Signal()

    def __init__(self, home):
        super().__init__(home)
        self.home = home
        self.cache = home.base / "updates" / "BiDuan_Window_Update_x64.exe"
        self.supported = not home.local_test and installed()
        self.automatic = home.v.get("auto_update", True)
        self.reply = None
        self.output = None
        self.release = None
        self.ready = False
        self.downloading = False
        self.progress = -1
        self.redirects = 0
        self.tried_api = False
        self.network = QNetworkAccessManager(self)
        self.network.setAutoDeleteReplies(True)
        self.network.setRedirectPolicy(QNetworkRequest.ManualRedirectPolicy)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.check)
        self.message = (
            "每天检查 GitHub，下载后退出时覆盖安装"
            if self.automatic
            else "自动更新已关闭"
        )
        if not self.supported:
            self.message = "仅正式安装版可更新"
        elif home.v.get("update_attempt", ""):
            last = home.v.get("update_attempt")
            home.store("update_attempt", "")
            home.store("staged_update", None)
            self.purge()
            try:
                complete = version_tuple(last) <= version_tuple(VERSION)
            except UpdateError:
                complete = False
            if complete:
                self.message = f"已更新到 {VERSION}"
            else:
                self.message = "上次升级未完成，可重新检查"
                home.store("next_update_check", int(time.time()) + 6 * 3600)
        else:
            self.restore()
        self.schedule()

    def restore(self):
        # A pending record is authenticated by the existing local vault, never a path or command.
        staged = self.home.v.get("staged_update")
        if not staged:
            return
        try:
            version, size, digest = staged["version"], staged["size"], staged["digest"]
            if version_tuple(version) <= version_tuple(VERSION):
                self.purge()
                self.home.store("staged_update", None)
                return
            if (
                not self.cache.is_file()
                or self.cache.is_symlink()
                or self.cache.parent.is_symlink()
                or self.cache.parent.is_junction()
                or type(size) is not int
                or not 0 < size <= MAX_INSTALLER
                or self.cache.stat().st_size != size
                or not re.fullmatch("[0-9a-f]{64}", digest)
            ):
                raise UpdateError("缓存不可用")
            self.release = Release(version, "", size, digest)
            self.ready = True
            self.message = f"{version} 等待安装"
        except (OSError, ValueError, TypeError, KeyError, UpdateError):
            self.purge()
            self.home.store("staged_update", None)
            self.home.store("next_update_check", 0)
            self.message = "更新缓存不可用，请重新检查"

    @property
    def busy(self):
        return self.reply is not None

    def change(self, message):
        self.message = message
        self.changed.emit()

    def schedule(self):
        self.timer.stop()
        if (
            self.supported
            and self.automatic
            and not self.home.courier.paused
            and not self.ready
            and not self.busy
        ):
            due = self.home.v.get("next_update_check", 0) - time.time()
            self.timer.start(int(max(45, min(DAY, due)) * 1000))

    def set_auto(self, enabled):
        self.automatic = enabled
        self.home.store("auto_update", enabled)
        if not enabled:
            self.stop()
            self.change("自动更新已关闭" if not self.ready else "已下载，等待手动安装")
        elif self.ready:
            self.change(f"{self.release.version} 已就绪，退出时安装")
        else:
            self.check()

    def sync_pause(self):
        if self.home.courier.paused:
            if self.busy:
                self.stop()
                self.change("联网已暂停，未完成的下载已取消")
            self.timer.stop()
        else:
            self.schedule()
            if not self.ready and not self.busy:
                self.message = (
                    "已恢复联网，可检查更新" if self.automatic else "自动更新已关闭"
                )
        self.changed.emit()

    def stop(self):
        self.timer.stop()
        self.progress = -1
        pending, self.reply = self.reply, None
        if pending is not None:
            pending.abort()
        if self.output is not None:
            self.output.cancelWriting()
            self.output = None
        self.downloading = False

    def purge(self):
        # Never walk the profile or remove anything outside the dedicated download slot.
        if (
            self.cache.parent.is_junction()
            or self.cache.parent.is_symlink()
            or self.cache.is_symlink()
        ):
            return
        try:
            self.cache.unlink(missing_ok=True)
        except OSError:
            pass

    def finish(self, message, delay=DAY):
        self.stop()
        self.home.store("next_update_check", int(time.time()) + delay)
        self.change(message)
        self.schedule()

    def fail(self, message):
        self.finish(message, 6 * 3600)

    def check(self):
        if not self.supported or self.busy or self.ready or self.home.quitting:
            return
        if self.home.courier.paused:
            self.change("联网已暂停")
            return
        self.timer.stop()
        self.release = None
        self.redirects = 0
        self.index = bytearray()
        self.request(RELEASE_API)
        self.change("正在检查正式版本…")

    def request(self, url):
        req = QNetworkRequest(QUrl(url))
        req.setTransferTimeout((60 if self.downloading else 20) * 1000)
        req.setAttribute(
            QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.AlwaysNetwork
        )
        req.setAttribute(
            QNetworkRequest.CookieLoadControlAttribute, QNetworkRequest.Manual
        )
        req.setAttribute(
            QNetworkRequest.CookieSaveControlAttribute, QNetworkRequest.Manual
        )
        req.setAttribute(
            QNetworkRequest.AuthenticationReuseAttribute, QNetworkRequest.Manual
        )
        req.setRawHeader(b"User-Agent", f"BiDuanWindow/{VERSION}".encode("ascii"))
        req.setRawHeader(
            b"Accept",
            b"application/octet-stream"
            if self.downloading
            else b"application/vnd.github+json",
        )
        req.setRawHeader(b"Accept-Encoding", b"identity")
        reply = self.network.get(req)
        reply.setReadBufferSize(512 * 1024)
        self.reply = reply
        reply.readyRead.connect(lambda: self.read(reply))
        reply.finished.connect(lambda: self.completed(reply))

    def read(self, reply):
        if self.reply is not reply:
            return
        code = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        if code != 200:
            reply.readAll()
            return
        data = bytes(reply.readAll())
        if not data:
            return
        if not self.downloading:
            if len(self.index) + len(data) > MAX_INDEX:
                self.fail("更新信息过大，请稍后重试")
            else:
                self.index.extend(data)
            return
        if self.received + len(data) > self.release.size:
            self.fail("安装包大小不符，已取消下载")
            return
        if self.output.write(data) != len(data):
            self.fail("更新缓存写入失败，请检查可用空间")
            return
        self.digest.update(data)
        self.received += len(data)
        percent = self.received * 100 // self.release.size
        if percent != self.progress:
            self.progress = percent
            done = self.received / (1024 * 1024)
            total = self.release.size / (1024 * 1024)
            self.change(
                f"正在下载 {self.release.version}  ·  {percent}%  ·  {done:.1f} / {total:.1f} MiB"
            )

    def completed(self, reply):
        self.read(reply)
        if self.reply is not reply:
            return
        self.reply = None
        code = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        try:
            # Some networks can reach the public API but not the GitHub web host.
            if (
                self.downloading
                and not self.tried_api
                and not self.redirects
                and not self.received
                and self.release.asset_id
                and (
                    code in (502, 503, 504)
                    or (
                        code is None
                        and reply.error()
                        in (
                            QNetworkReply.HostNotFoundError,
                            QNetworkReply.ConnectionRefusedError,
                            QNetworkReply.RemoteHostClosedError,
                            QNetworkReply.TimeoutError,
                            QNetworkReply.TemporaryNetworkFailureError,
                        )
                    )
                )
            ):
                self.tried_api = True
                self.request(
                    f"https://api.github.com/repos/{REPOSITORY}/releases/assets/{self.release.asset_id}"
                )
                self.change("主站连接失败，正在尝试 GitHub 官方附件接口")
                return
            if self.downloading and code in (301, 302, 303, 307, 308):
                redirect = reply.attribute(QNetworkRequest.RedirectionTargetAttribute)
                if self.redirects >= 4 or not redirect or not redirect.isValid():
                    raise UpdateError("下载跳转异常")
                url = reply.url().resolved(redirect).toString(QUrl.FullyEncoded)
                validate_redirect(url)
                self.redirects += 1
                self.request(url)
                return
            if code == 404 and not self.downloading:
                self.finish("尚无可用的公开正式版")
                return
            if code in (403, 429):
                raise UpdateError("发布源暂时限制访问，请稍后重试")
            if code != 200 or reply.error() != QNetworkReply.NoError:
                raise UpdateError(
                    "下载中断，稍后可重试"
                    if self.downloading
                    else "暂时无法连接 GitHub"
                )
            if self.downloading:
                self.complete_download()
                return
            self.release = parse_release(self.index)
            if self.release is None:
                self.finish(f"已是最新版本  ·  {VERSION}")
            elif self.automatic:
                self.download()
            else:
                self.finish(f"发现新版本 {self.release.version}")
        except UpdateError as e:
            self.fail(str(e))
        except OSError:
            self.fail("更新文件不可用，请检查磁盘空间")

    def download(self):
        if (
            not self.supported
            or self.busy
            or self.ready
            or not self.release
            or self.home.courier.paused
        ):
            return
        try:
            dest = self.cache.parent
            dest.mkdir(exist_ok=True, parents=True)
            if dest.is_symlink() or dest.is_junction() or self.cache.is_symlink():
                raise UpdateError("更新缓存位置异常")
            if shutil.disk_usage(dest).free < self.release.size + 80 * 1024**2:
                raise UpdateError("下载空间不足，请先清理磁盘")
            if (
                shutil.disk_usage(Path(sys.executable).parent).free
                < self.release.size * 2 + 128 * 1024**2
            ):
                raise UpdateError("安装目录所在磁盘空间不足")
            self.output = QSaveFile(str(self.cache))
            self.output.setDirectWriteFallback(False)
            if not self.output.open(QIODevice.WriteOnly):
                raise UpdateError("无法写入更新缓存")
        except (UpdateError, OSError) as exc:
            self.fail(str(exc) if isinstance(exc, UpdateError) else "无法创建更新缓存")
            return
        self.timer.stop()
        self.received = 0
        self.digest = hashlib.sha256()
        self.progress = 0
        self.redirects = 0
        self.tried_api = False
        self.downloading = True
        self.request(self.release.url)
        self.change(f"正在下载 {self.release.version}")

    def complete_download(self):
        if (
            self.received != self.release.size
            or self.digest.hexdigest() != self.release.digest
        ):
            raise UpdateError("下载校验失败，未替换原程序")
        if not self.output.commit():
            raise UpdateError("无法保存更新包")
        self.output = None
        try:
            verify_identity(self.cache, self.release.version)
        except (UpdateError, OSError):
            self.purge()
            raise
        self.home.store(
            "staged_update",
            {
                "version": self.release.version,
                "size": self.release.size,
                "digest": self.release.digest,
            },
        )
        self.ready = True
        self.finish(
            f"{self.release.version} 已就绪"
            + ("，退出时安装" if self.automatic else "，等待手动安装")
        )

    def action(self):
        if not self.supported:
            return
        if self.busy:
            self.finish(
                "下载已取消，可重新下载"
                if self.downloading
                else "已取消检查，可重新检查"
            )
        elif self.ready:
            if self.apply(reopen=True):
                self.home.shutdown()
        elif self.release and not self.automatic:
            self.download()
        else:
            self.check()

    def apply(self, reopen=False, tray=False):
        if not self.supported or not self.ready or not self.release or not installed():
            return False
        release = self.release
        self.ready = False
        try:
            if version_tuple(release.version) <= version_tuple(VERSION):
                raise UpdateError("已阻止重复或降级安装")
            with locked_installer(self.cache, release):
                self.home.store("staged_update", None)
                self.home.store("update_attempt", release.version)
                self.home.store("next_update_check", 0)
                subprocess.Popen(
                    install_command(self.cache, reopen, tray),
                    cwd=str(self.cache.parent),
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    close_fds=True,
                )
            return True
        except (OSError, UpdateError):
            self.release = None
            self.purge()
            self.home.store("staged_update", None)
            self.home.store("update_attempt", "")
            self.fail("无法启动更新，请重新检查")
            return False
