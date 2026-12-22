"""雷达封面图和头像：抓榜时（tools/radar_fetch.py）从外网下载到 data/radar_media/，接口只读本地文件。

信任边界：只收 https，跳转最多 3 次、每张 10 秒、3MB；按文件头魔数认 png/jpg/webp/gif，不收 SVG，
文件名是内容哈希。任何一张失败只记一条说明、按顺序取下一张，不拖垮抓榜。

取图按「来源类型」各写一个函数（SOURCES），以后加来源只要加一个函数：
    函数(条目, get) -> (头像候选地址列表（按顺序取第一张成功的）, 封面候选迭代器 [(kind, url), ...])
头像总是排在封面候选的最后一步（cover_kind=avatar），都没取到为 none。
README 里先挑像样的横图（is_good_cover），只读图的开头量尺寸，选中才整张下；超过 3MB 的动图切第一帧存成静态图。
一次抓榜所有取图共用 MEDIA_BUDGET_SECONDS 秒预算，用完的条目不再下图；每条做完就写库。
"""
import base64
import hashlib
import html
import http.client
import ipaddress
import json
import logging
import os
import re
import socket
import ssl
import struct
import tempfile
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from itertools import islice
from pathlib import Path

MEDIA_DIR = "radar_media"  # 和 radar.db 同目录
NAME_RE = re.compile(r"[0-9a-f]+\.(png|jpg|webp|gif)")
CONTENT_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}
MAX_BYTES = 3 * 1024 * 1024
TEXT_MAX_BYTES = 1024 * 1024  # README 原文
PAGE_HEAD_BYTES = 512 * 1024  # 仓库主页只读开头，og:image 在 <head> 里
TIMEOUT = 10.0
MAX_REDIRECTS = 3
MIN_README_WIDTH = 300
README_TRIES = 6  # README 里最多量前几张图的尺寸
README_DOWNLOADS = 3  # 量完最多整张下几张（前一张下失败才下后一张）
# 一条最多发几个请求（不算头像和跳转）：README、量尺寸、下图（超大动图要两次）、主页、预览图（两次）
MAX_REQUESTS = 1 + README_TRIES + 2 * README_DOWNLOADS + 3
PROBE_BYTES = 64 * 1024  # 量尺寸只读这么多
GIF_HEAD_BYTES = 1024 * 1024  # 超大动图只读这么多，第一帧要在里面
MAX_PIXELS = 50_000_000  # 声明的宽×高超过它不收，手机解不动
COVER_RULE = 1  # 挑封面规则的版本，记在 items.cover_rule；规则再变就加 1，旧封面可以再补取一次
KEEP_DAYS = 30
WORKERS = 4
MEDIA_BUDGET_SECONDS = 180  # 一次抓榜所有取图加起来的上限
USER_AGENT = "workbench-radar/1.0 (+https://github.com)"
_BADGE_HOSTS = ("shields.io", "badge", "badgen", "travis", "codecov")
_CHART_WORDS = ("stargazers", "contrib", "star-history")  # 星数曲线、贡献者头像墙
# README 是外来的，下面几条正则都要和长度成正比：碰到下一个同样的开头（![、<img、<h1、rel=）就停，不从每个开头都扫到文末；
# ++ 和 *+ 是不回头重试；注释和代码块没收尾就到文末
_MD_IMG_RE = re.compile(r"!\[(?:(?!!\[)[^\]])*+\]\(\s*+<?((?:(?!!\[)[^)\s>])++)>?(?:(?!!\[)[^)])*+\)"
                        r"|<img\b(?:(?!<img\b)[^>])*?\bsrc\s*+=\s*+[\"']([^\"']+)[\"']", re.I)
# README 里的赞助商广告不当封面
_SPONSOR_RE = re.compile(r"sponsor|backer|赞助", re.I)
_HIDDEN_RE = re.compile(r"^ {0,3}(```|~~~).*?(?:^ {0,3}\1|\Z)|<!--.*?(?:-->|\Z)", re.M | re.S)
_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+([^\n]+)|<h([1-6])\b[^<>]*>((?:(?!<h[1-6]\b).){0,1000}?)</h\3>"
                         r"|^([^\s<>|*+#-][^\n]*)\n(=+|-{2,})[ \t\r]*$", re.I | re.M | re.S)
_NOT_TEXT_RE = re.compile(r"!\[[^\]]*\](?:\([^)]*\)|\[[^\]]*\])?|\]\([^)]*\)|<[^<>]*>")  # 标题里的图、链接地址、标签
_A_OPEN_RE = re.compile(r"<a\b[^<>]*>", re.I)
_A_CLOSE_RE = re.compile(r"</a\s*>", re.I)
_AD_LINK_RE = re.compile(r"\brel\s*+=\s*+[\"']?(?:(?!\brel\s*+=)[^\"'>])*?\bsponsored\b|\butm_medium=sponsorship\b", re.I)
_MD_LINK_END_RE = re.compile(r"[^\[\]\n]{0,1000}+\]\(([^)\s]{0,1000})")  # [![图](src)](链接)：图后面的那半截
_META_RE = re.compile(r"<meta\b[^>]*>", re.I)
_ATTR_RE = re.compile(r"([\w:-]+)\s*=\s*\"([^\"]*)\"")
log = logging.getLogger(__name__)


def _ascii(url: str, encoding: str = "utf-8") -> str:
    """HTTP 请求行带不了的字符（非 ASCII、空格、控制符）按百分号转码；别的一字不动，已有的 %XX 不重复转。"""
    return re.sub(r"[^!-~]+", lambda m: urllib.parse.quote(m[0], encoding=encoding), url)


class MediaError(Exception):
    """这一张不收（类型不对、太大、超时、非 https……）。"""


class Unreachable(MediaError):
    """没连上、超时、限流：换个时间再取可能就好。"""


class TooBig(MediaError):
    """超过大小上限；head 是开头几个字节，用来认是不是动图。"""

    def __init__(self, max_bytes: int, head: bytes):
        super().__init__(f"超过 {max_bytes // 1024 // 1024}MB")
        self.head = head


def url_for(name: str | None) -> str | None:
    return f"/api/radar/media/{name}" if name else None


# ---- 下载 ----
# 不用 urllib 的 opener：要在每一跳连接前解析并检查 IP、连的正是检查过的那个 IP，
# 还要整张图（含跳转）共用一个截止时间。所以手写 http.client 循环。
# shortcut: 直连、不走系统代理（本机没配代理）；以后要走代理再加 CONNECT 隧道。

def _addresses(host: str, port: int) -> list[str]:
    """host 解析出的全部 IP（IP 字面量原样返回）。"""
    # shortcut: getaddrinfo 本身没法设超时，DNS 卡住时会超出 10 秒截止时间；真遇到再挪到线程里跑。
    return [ai[4][0] for ai in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def _is_public(ip: str) -> bool:
    a = ipaddress.ip_address(ip.split("%")[0])
    for x in (a, getattr(a, "ipv4_mapped", None), getattr(a, "sixtofour", None)):
        if x is not None and (not x.is_global or x.is_loopback or x.is_private or x.is_link_local
                              or x.is_reserved or x.is_unspecified or x.is_multicast):
            return False
    return True


def _public_ips(host: str, port: int) -> list[str]:
    """解析 host，任何一个地址是内网、回环、链路本地、保留、组播（含 IPv4 映射的 IPv6）就整条拒；全都检查过才返回。"""
    try:
        ips = _addresses(host, port)
    except (OSError, UnicodeError) as e:
        raise Unreachable(f"解析不了 {host}") from e
    if not ips:
        raise Unreachable(f"解析不了 {host}")
    for ip in ips:
        if not _is_public(ip):
            raise MediaError(f"{host} 指向内网或保留地址")
    return ips


def _shutdown(sock) -> None:
    socket.socket.shutdown(sock, socket.SHUT_RDWR)  # 绕过 SSLSocket.shutdown，直接断底层连接


class _Guard:
    """看门狗：到截止时间切断这条连接，从 TCP 连上起管（TLS 握手、读头、读正文）。
    单次读超时管不住一个字节一个字节地挤，所以要它。切断和关闭互斥：已关闭就不再切，正在切就等它切完再关，
    免得 socket 关掉后句柄被别的下载复用、迟到的切断切错连接。"""

    def __init__(self, deadline: float):
        self._lock = threading.Lock()
        self._sock = None
        self._closed = self._fired = False
        self._timer = threading.Timer(max(0.0, deadline - time.monotonic()), self._cut)
        self._timer.daemon = True
        self._timer.start()

    def hold(self, sock) -> None:
        """换成看着这个 socket（TLS 包装后原 socket 会被摘掉，要换成 TLS 那个）。"""
        with self._lock:
            if self._fired or self._closed:
                sock.close()
                raise Unreachable("超时")
            self._sock = sock

    def _cut(self) -> None:
        with self._lock:
            self._fired = True
            if self._sock is not None and not self._closed:
                try:
                    _shutdown(self._sock)
                except OSError:
                    pass

    def close(self) -> None:
        self._timer.cancel()
        with self._lock:
            self._closed = True
            if self._sock is not None:
                self._sock.close()


def _connect(ip: str, port: int, host: str, deadline: float, guard: _Guard) -> socket.socket:
    """连检查过的 IP；证书校验和 SNI 仍按原主机名。连上就交给看门狗，握手也受同一个截止时间管。"""
    sock = socket.create_connection((ip, port), timeout=_left(deadline))
    guard.hold(sock)
    sock.settimeout(_left(deadline))  # TCP 连接用掉的时间要扣掉
    tls = ssl.create_default_context().wrap_socket(sock, server_hostname=host, do_handshake_on_connect=False)
    guard.hold(tls)
    tls.do_handshake()
    return tls


def _dial(ips: list[str], port: int, host: str, deadline: float) -> tuple[socket.socket, _Guard]:
    """依次试检查过的地址，共用同一个截止时间；每次尝试一个看门狗，失败的当场关掉。"""
    err: BaseException | None = None
    for ip in ips:
        guard = _Guard(deadline)
        try:
            return _connect(ip, port, host, deadline, guard), guard
        except OSError as e:
            guard.close()
            err = e
        except BaseException:
            guard.close()
            raise
    raise err


class _Conn(http.client.HTTPConnection):
    """只借 http.client 拼请求、解析响应；TLS socket 由 http_get 连、由 http_get 关（它读响应途中还要调超时）。"""
    default_port = 443  # Host 头写原主机名，443 不带端口

    def close(self):
        self.sock = None


def _left(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise Unreachable("超时")
    return left


def read_capped(resp, max_bytes: int, deadline: float, *, truncate: bool = False, sock=None) -> bytes:
    """读响应体：超过 max_bytes 就拒（truncate=True 时截断返回），过了 deadline（time.monotonic）就放弃。
    每次读之前把 socket 超时设成剩余时间；用 read1，一次只收已经到的数据，慢慢挤也拖不过截止时间。"""
    n = resp.headers.get("Content-Length")
    if not truncate and n and n.isdigit() and int(n) > max_bytes:
        if sock is not None:
            sock.settimeout(_left(deadline))
        raise TooBig(max_bytes, resp.read1(6))
    buf = bytearray()
    while True:
        left = _left(deadline)
        if sock is not None:
            sock.settimeout(left)
        chunk = resp.read1(64 * 1024)
        if not chunk:
            if time.monotonic() >= deadline:
                raise Unreachable("超时")  # 被截止时间断开，读到的是半张
            if not truncate and getattr(resp, "length", None):
                raise Unreachable("没读完就断了")
            return bytes(buf)
        buf += chunk
        if len(buf) > max_bytes:
            if truncate:
                return bytes(buf[:max_bytes])
            raise TooBig(max_bytes, bytes(buf[:6]))


def http_get(url: str, *, max_bytes: int = MAX_BYTES, truncate: bool = False) -> bytes:
    """一张图从第一个请求到读完（含跳转）共用 TIMEOUT 秒；跳转总共最多 MAX_REDIRECTS 次，每跳只收 https、重新查 IP。"""
    deadline = time.monotonic() + TIMEOUT
    for _ in range(MAX_REDIRECTS + 1):
        u = urllib.parse.urlsplit(url)
        if u.scheme != "https" or not u.hostname:
            raise MediaError("只收 https" if u.scheme != "https" else "地址不对")
        try:
            port = u.port or 443
        except ValueError as e:
            raise MediaError("端口不对") from e
        ips = _public_ips(u.hostname, port)
        guard = resp = None
        try:
            sock, guard = _dial(ips, port, u.hostname, deadline)
            conn = _Conn(u.hostname, port)  # Host 头用原主机名
            conn.sock = sock
            conn.request("GET", _ascii(urllib.parse.urlunsplit(("", "", u.path or "/", u.query, ""))),
                         headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
            sock.settimeout(_left(deadline))
            resp = conn.getresponse()
            if resp.status in (301, 302, 303, 307, 308):
                where = resp.getheader("Location")
                if not where:
                    raise MediaError(f"HTTP {resp.status} 没给跳转地址")
                url = urllib.parse.urljoin(url, _ascii(where.strip(), "latin-1"))  # http.client 按 latin-1 解的头，转回原字节
                continue
            if resp.status != 200:
                retry = resp.status in (403, 408, 429) or resp.status >= 500
                raise (Unreachable if retry else MediaError)(f"HTTP {resp.status}")
            return read_capped(resp, max_bytes, deadline, truncate=truncate, sock=sock)
        except (OSError, http.client.HTTPException) as e:
            if isinstance(e, TimeoutError) or time.monotonic() >= deadline:
                raise Unreachable("超时") from e
            raise
        finally:
            if resp is not None:
                resp.close()  # 响应持有 socket 的 makefile，先关它 socket 才真正关掉
            if guard is not None:
                guard.close()
    raise MediaError(f"跳转超过 {MAX_REDIRECTS} 次")


# ---- 校验与存盘 ----

def _jpeg_size(d: bytes) -> tuple[int, int] | None:
    i = 2
    while i + 9 < len(d):
        if d[i] != 0xFF:
            return None
        marker = d[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if 0xD0 <= marker <= 0xD9 or marker == 0x01:
            i += 2
            continue
        seg = int.from_bytes(d[i + 2:i + 4], "big")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(d[i + 7:i + 9], "big"), int.from_bytes(d[i + 5:i + 7], "big")
        i += 2 + seg
    return None


def sniff(data: bytes) -> tuple[str, int, int]:
    """按文件头魔数认类型并读宽高；不是 png/jpg/webp/gif 或读不出尺寸就拒。"""
    size = None
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and len(data) >= 24:
        ext, size = "png", (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"))
    elif data[:3] == b"\xff\xd8\xff":
        ext, size = "jpg", _jpeg_size(data)
    elif data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
        ext, size = "gif", (int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little"))
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        ext, chunk = "webp", data[12:16]
        if chunk == b"VP8X":
            size = (int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1)
        elif chunk == b"VP8L":
            b = int.from_bytes(data[21:25], "little")
            size = ((b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1)
        elif chunk == b"VP8 ":
            size = (int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF)
    else:
        raise MediaError("不是 png/jpg/webp/gif")
    if not size or min(size) <= 0:
        raise MediaError(f"{ext} 读不出尺寸")
    if size[0] * size[1] > MAX_PIXELS:
        raise MediaError(f"{ext} 尺寸 {size[0]}×{size[1]} 太大")
    return ext, size[0], size[1]


def _lzw_fills(data: bytes, bits: int, pixels: int) -> bool:
    """GIF 的 LZW 数据能不能填满 pixels 个像素。只记每个码代表几个像素（最多 4096 个数），不解出像素。"""
    if not 2 <= bits <= 8:
        return False
    clear = 1 << bits
    sizes = [1] * clear + [0, 0]
    width, prev, total, acc, n = bits + 1, 0, 0, 0, 0
    for byte in data:
        acc |= byte << n
        n += 8
        while n >= width:
            code = acc & ((1 << width) - 1)
            acc >>= width
            n -= width
            if code == clear:
                del sizes[clear + 2:]
                width, prev = bits + 1, 0
                continue
            if code == clear + 1:
                return False  # 没填满就说完了
            known = len(sizes)
            if code < known:
                size = sizes[code]
            elif code == known and prev:
                size = prev + 1
            else:
                return False  # 用了还没出现过的码
            if prev and known < 4096:
                sizes.append(prev + 1)
                if known + 1 == 1 << width and width < 12:
                    width += 1
            prev = size
            total += size
            if total >= pixels:
                return True
    return False


def _gif_skip(d: bytes, i: int) -> int:
    """跳过从 i 开始的一串数据块（长度字节 + 内容，0 收尾），返回后面的位置；越界抛 IndexError。"""
    while d[i]:
        i += d[i] + 1
    return i + 1


def _gif_first_frame(d: bytes) -> tuple[int, bool]:
    """检查第一帧是完整、能解开的，返回（它在文件里的结束位置，它是不是铺满整张图）。坏的抛 MediaError。"""
    try:
        i = 13 + (3 * (2 << (d[10] & 7)) if d[10] & 0x80 else 0)
        while d[i] == 0x21:  # 扩展块：循环次数、延时、注释……
            i = _gif_skip(d, i + 2)
        if d[i] != 0x2C:
            raise MediaError("gif 里没有画面")
        x, y, w, h, flags = struct.unpack_from("<4HB", d, i + 1)
        i += 10 + (3 * (2 << (flags & 7)) if flags & 0x80 else 0)
        end = _gif_skip(d, i + 1)
    except (IndexError, struct.error):
        raise MediaError("gif 第一帧不完整") from None
    chunks, j = [], i + 1
    while d[j]:
        chunks.append(d[j + 1:j + 1 + d[j]])
        j += d[j] + 1
    if not (d[10] | flags) & 0x80 or not 0 < w * h <= MAX_PIXELS or not _lzw_fills(b"".join(chunks), d[i], w * h):
        raise MediaError("gif 第一帧是坏的")
    return end, (x, y, w, h) == (0, 0, *struct.unpack_from("<2H", d, 6))


def gif_still(head: bytes) -> bytes:
    """动图的开头 -> 只有第一帧的静态 GIF（原样切下来，不重新编码）。"""
    sniff(head)
    end, full = _gif_first_frame(head)
    if not full:
        raise MediaError("gif 第一帧没铺满")  # 单独拿出来是缺一块的图
    return head[:end] + b";"


def is_good_cover(w: int, h: int) -> bool:
    """像样的横图：不是方图标、竖图，也不是细长标题条。"""
    return w >= 600 and 1.3 <= w / h <= 3


def store(data: bytes, media_dir: Path, *, min_width: int = 0) -> dict:
    """校验后按内容哈希存盘，返回 {name, w, h}。宽不到 min_width 的在写盘前就拒。"""
    if len(data) > MAX_BYTES:
        raise TooBig(MAX_BYTES, data[:6])
    ext, w, h = sniff(data)
    if w < min_width:
        raise MediaError(f"宽 {w}px，不到 {min_width}px")
    name = f"{hashlib.sha256(data).hexdigest()}.{ext}"
    path = Path(media_dir) / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f"{name}.", suffix=".tmp")  # 名字唯一
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            try:
                os.replace(tmp, path)
            except OSError:
                if not path.is_file():  # 同一张（同哈希）别的线程已经写好了，就用它
                    raise
        finally:
            Path(tmp).unlink(missing_ok=True)
    return {"name": name, "w": w, "h": h}


# ---- GitHub ----

def _sponsor_spans(md: str, repo: str) -> list[tuple[int, int]]:
    """README 里属于赞助商的几段（起止位置）：赞助那一节（到下一个同级或更高级标题），和标明是赞助的 <a>。"""
    spans: list[tuple[int, int]] = []
    start, level = None, 0
    for m in _HEADING_RE.finditer(_HIDDEN_RE.sub(lambda h: " " * len(h[0]), md)):  # 代码块和注释里的不是标题
        this = len(m[1]) if m[1] else int(m[3]) if m[3] else 1 if m[6][0] == "=" else 2
        if start is not None and this <= level:
            spans.append((start, m.start()))
            start = None
        text = re.sub(rf"\b{re.escape(repo)}\b", "", _NOT_TEXT_RE.sub(" ", (m[2] or m[4] or m[5] or "")[:1000]), flags=re.I)
        if start is None and _SPONSOR_RE.search(text):
            start, level = m.start(), this
    if start is not None:
        spans.append((start, len(md)))
    close = None
    for a in _A_OPEN_RE.finditer(md):
        if _AD_LINK_RE.search(a[0]):
            if close is None or close.start() < a.end():  # 上次找到的还在后面就接着用，不重复扫
                close = _A_CLOSE_RE.search(md, a.end())
            if close is None:
                break
            spans.append((a.start(), close.start()))
    return spans


def readme_image_urls(md: str, readme_url: str) -> list[str]:
    """README 里的图（文档顺序），去掉徽章、SVG、非 https、赞助商广告、星数和贡献者图；相对路径按 README 所在分支拼 raw 地址。"""
    parts = readme_url.split("/")
    root = "/".join(parts[:6]) + "/"  # https://raw.githubusercontent.com/<o>/<r>/<branch>/
    own = f"/{parts[3]}/{parts[4]}/".lower()
    ads = sorted(_sponsor_spans(md, parts[4]), reverse=True)
    ad_end = 0
    out: dict[str, None] = {}
    for m in islice(_MD_IMG_RE.finditer(md), 1000):  # shortcut: 只看前 1000 张；只用得上前 README_TRIES 张，真有上千个徽章再放宽
        link = _MD_LINK_END_RE.match(md, m.end())
        while ads and ads[-1][0] <= m.start():
            ad_end = max(ad_end, ads.pop()[1])
        if m.start() < ad_end or (link and _AD_LINK_RE.search(link[1])):
            continue
        try:
            src = html.unescape((m.group(1) or m.group(2)).strip())
            if src.startswith("/") and not src.startswith("//"):
                url = root + src.lstrip("/")
            else:
                url = urllib.parse.urljoin(readme_url, src)
            url = re.sub(r"^https://github\.com/([^/]+/[^/]+)/blob/", r"https://github.com/\1/raw/", url)
            u = urllib.parse.urlsplit(url)
        except ValueError:  # 地址写坏了（https://[your-domain]/…），只跳过这一张
            continue
        host, path = (u.hostname or "").lower(), u.path.lower()
        if u.scheme != "https" or any(b in host for b in _BADGE_HOSTS) or "badge" in path or path.endswith(".svg"):
            continue
        rest = path.replace(own, "/", 1)  # 仓库自己的名字里有这些词不算
        if "sponsor" in rest or any(word in host + rest for word in _CHART_WORDS):
            continue
        out[url] = None
    return list(out)


def og_image(page: str) -> str | None:
    """仓库作者上传的社交预览图；GitHub 自动生成的白底文字卡（opengraph.githubassets.com）不算。"""
    for tag in _META_RE.findall(page):
        attrs = dict(_ATTR_RE.findall(tag))
        if attrs.get("property") == "og:image" and attrs.get("content"):
            url = html.unescape(attrs["content"])
            host = (urllib.parse.urlsplit(url).hostname or "").lower()
            return None if host == "opengraph.githubassets.com" else url
    return None


def _readme_picks(urls: list[str], get):
    """先给像样的横图（量到一张就给一张，它下成了就不再量后面的），再按文档顺序给宽过 MIN_README_WIDTH 的。"""
    others = []
    for url in urls:
        try:
            head = get(url, max_bytes=PROBE_BYTES, truncate=True)
        except Exception:  # noqa: BLE001 -- 量不到这张就看下一张
            continue
        try:
            _, w, h = sniff(head)
        except MediaError:
            if head[:3] == b"\xff\xd8\xff" and len(head) >= PROBE_BYTES:
                others.append(url)  # jpg 开头塞了很长的附加信息，尺寸在更后面：留着整张下来再看
            continue
        if is_good_cover(w, h):
            yield url
        elif w >= MIN_README_WIDTH:
            others.append(url)
    yield from others


def _github_covers(repo: str, get):
    try:
        meta = json.loads(get(f"https://api.github.com/repos/{repo}/readme", max_bytes=TEXT_MAX_BYTES))
        md = base64.b64decode(meta["content"]).decode("utf-8", "replace")
        readme_url = str(meta["download_url"])
    except Exception:  # noqa: BLE001 -- 拿不到 README（限流、没有 README）就跳过这一步
        md = readme_url = None
    if md and readme_url.startswith("https://raw.githubusercontent.com/"):
        for url in islice(_readme_picks(readme_image_urls(md, readme_url)[:README_TRIES], get), README_DOWNLOADS):
            yield "readme", url
    try:
        social = og_image(get(f"https://github.com/{repo}", max_bytes=PAGE_HEAD_BYTES, truncate=True).decode("utf-8", "replace"))
    except Exception:  # noqa: BLE001 -- 拿不到主页就跳过社交预览图
        social = None
    if social:
        yield "social", social


def github_sources(item: dict, get):
    repo = item["id"].removeprefix("gh:")
    return [f"https://github.com/{repo.split('/')[0]}.png?size=200"], _github_covers(repo, get)


# ---- X ----

def x_sources(item: dict, get):
    small = item.get("avatar_url")
    # _normal 只有 48px，做封面太糊，先要 400x400；取不到退回原地址
    avatars = list(dict.fromkeys([re.sub(r"_normal(\.\w+)$", r"_400x400\1", small), small])) if small else []
    pic = item.get("media_url")
    if pic:
        pic = re.sub(r"([?&]name=)orig\b", r"\1large", pic)  # 原图常超 3MB，large 最长边 2048
    return avatars, iter([("tweet_media", pic)] if pic else [])


SOURCES = {"github": github_sources, "x": x_sources}


# ---- 抓榜时调用 ----

def old_covers(db) -> list[dict]:
    """存成头像、方图或细长条，又没按现在的规则挑过的 GitHub 封面。X 的帖子图地址不进库，没法补取。"""
    rows = db.execute("SELECT * FROM items WHERE source='github' AND cover_file IS NOT NULL AND COALESCE(cover_rule, 0) < ? "
                      "ORDER BY media_at DESC, id", (COVER_RULE,))
    return [dict(r) for r in rows if not is_good_cover(r["cover_w"] or 0, r["cover_h"] or 1)]


def attach(db, items: list[dict], media_dir: Path, *, day: str, get=None, deadline: float | None = None,
           refetch: bool = False) -> list[str]:
    """给这一期条目取头像和封面，写进 items 表。单张失败只记说明（返回列表），从不因为某张图抛异常。

    已经有封面文件的条目不重下，只把 media_at 刷成今天（清理按它算 30 天）。
    deadline（time.monotonic）是这次抓榜的取图预算：过了就不再发请求，剩下的条目记成 avatar/none。
    每条做完就提交一次，抓到一半被杀，已做完的不丢。
    refetch：给 old_covers 的条目重新挑封面，不动头像；没挑到更好的就留着旧封面。
    cover_rule 只在这条真的挑完时记上；中途断网、限流、预算用完的不记，下次补取还会再试。
    """
    # shortcut: 预算只在发请求前查，已经在下的那张最多再拖 TIMEOUT 秒；要更准再加全局取消。
    get = get or http_get
    media_dir = Path(media_dir)
    errors: list[str] = []
    todo: list[dict] = list(items) if refetch else []
    for it in () if refetch else items:
        row = db.execute("SELECT cover_file, avatar_file FROM items WHERE id=?", (it["id"],)).fetchone()
        have = row is not None and row["cover_file"] and (media_dir / row["cover_file"]).is_file() and (
            not row["avatar_file"] or (media_dir / row["avatar_file"]).is_file())
        if have:
            with db:
                db.execute("UPDATE items SET media_at=? WHERE id=?", (day, it["id"]))
        elif it.get("source") in SOURCES:
            todo.append(it)
    unsure: set[str] = set()  # 有请求没发出去或没连上的条目：没取到不等于没有
    stopped = False

    def over():
        return stopped or deadline is not None and time.monotonic() >= deadline

    def note(label, url, e):
        if isinstance(e, Unreachable) or not isinstance(e, MediaError):
            unsure.add(label)
        errors.append(f"{label} {urllib.parse.urlsplit(url).hostname}：{_reason(e)}")

    def guarded(label):  # 给取图函数拿 README、主页用：预算用完不再请求；失败记下再抛给它自己跳过
        def wrapped(url, **kw):
            if over():
                unsure.add(label)
                raise Unreachable("取图预算用完")
            try:
                return get(url, **kw)
            except Exception as e:  # noqa: BLE001
                note(label, url, e)
                raise
        return wrapped

    def fetch_one(label, url, readme=False):
        if not url:
            return None
        if over():
            unsure.add(label)
            return None
        min_width = MIN_README_WIDTH if readme else 0
        try:
            try:
                data = get(url)
                if readme and data[:4] == b"GIF8":
                    _gif_first_frame(data)  # 坏的动图页面上显示不出来
                return store(data, media_dir, min_width=min_width)
            except TooBig as e:
                if e.head[:4] != b"GIF8":
                    raise
            if over():
                raise Unreachable("取图预算用完")
            return store(gif_still(get(url, max_bytes=GIF_HEAD_BYTES, truncate=True)), media_dir, min_width=min_width)
        except Exception as e:  # noqa: BLE001 -- 单张失败只记下，按顺序取下一张
            note(label, url, e)
            return None

    lock = threading.Lock()
    avatars: dict[tuple, list] = {}  # 同一个作者头像这一轮只下一次：候选地址 -> [做完了, 结果]

    def avatar_for(urls):
        with lock:
            slot = avatars.get(urls)
            mine = slot is None
            if mine:
                slot = avatars[urls] = [threading.Event(), None]
        if mine:
            try:
                slot[1] = next((m for u in urls if (m := fetch_one("头像", u))), None)
            finally:
                slot[0].set()
        slot[0].wait()
        return slot[1]

    def work(it):
        avatar = kind = m = None
        try:
            avatar_urls, covers = SOURCES[it["source"]](it, guarded(it["id"]))
            avatar = avatar_for(tuple(avatar_urls)) if avatar_urls and not refetch else None
            for k, url in covers:
                m = fetch_one(it["id"], url, k == "readme")
                if m:
                    kind = k
                    break
        except Exception as e:  # noqa: BLE001 -- 取图函数自己出错也只算这一条没封面
            unsure.add(it["id"])
            errors.append(f"{it['id']} 取图出错：{type(e).__name__}")
        if not kind:
            kind, m = ("avatar", avatar) if avatar else ("none", None)
        return it, avatar, kind, m

    pool = ThreadPoolExecutor(max_workers=WORKERS)
    try:
        for fut in as_completed([pool.submit(work, it) for it in todo]):
            it, avatar, kind, m = fut.result()
            good = bool(m) and kind != "avatar" and is_good_cover(m["w"], m["h"])
            rule = COVER_RULE if good or it["id"] not in unsure else None
            with db:
                if refetch and (not m or not rule):  # 没挑到，或没看全就退而求其次：留着旧封面
                    db.execute("UPDATE items SET cover_rule=? WHERE id=?", (rule, it["id"]))
                    continue
                db.execute(
                    "UPDATE items SET avatar_file=?, cover_file=?, cover_kind=?, cover_w=?, cover_h=?, media_at=?, cover_rule=? "
                    "WHERE id=?",
                    (it["avatar_file"] if refetch else avatar and avatar["name"], m and m["name"], kind,
                     m and m["w"], m and m["h"], day, rule, it["id"]),
                )
    finally:
        stopped = True  # 被中断时，还在跑的条目做完手上这个请求就停
        pool.shutdown(cancel_futures=True)
    return errors


def _reason(e: Exception) -> str:
    if isinstance(e, MediaError):
        return str(e)
    if isinstance(e, TimeoutError) or "timed out" in str(e):
        return "超时"
    code = getattr(e, "code", None)
    return f"HTTP {code}" if code else type(e).__name__


def cleanup(db, media_dir: Path, *, today: date) -> list[str]:
    """删掉不在任何一个榜或领域最新快照上、而且超过 KEEP_DAYS 天没被抓榜用到的图。

    只删数据库记录指向、文件名合规的文件（精确名单），逐个删、删掉一个清一个记录；删不掉的跳过并记日志。
    返回真正删掉的文件名。
    """
    cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
    latest = ("SELECT e.item_id FROM board_entries e JOIN (SELECT board, MAX(day) AS d FROM board_entries GROUP BY board) m "
              "ON e.board = m.board AND e.day = m.d UNION "
              "SELECT e.item_id FROM domain_entries e JOIN (SELECT domain, MAX(day) AS d FROM domain_entries GROUP BY domain) m "
              "ON e.domain = m.domain AND e.day = m.d")
    on_board = {r[0] for r in db.execute(latest)}
    keep: dict[str, bool] = {}
    for r in db.execute("SELECT id, cover_file, avatar_file, media_at FROM items "
                        "WHERE cover_file IS NOT NULL OR avatar_file IS NOT NULL"):
        k = r["id"] in on_board or (r["media_at"] or "") >= cutoff
        for name in (r["cover_file"], r["avatar_file"]):
            if name:
                keep[name] = keep.get(name, False) or k
    deleted = []
    for name in sorted(n for n, k in keep.items() if not k and NAME_RE.fullmatch(n)):
        db.commit()
        db.execute("BEGIN IMMEDIATE")  # 删一张一个事务：先在事务里重新确认它仍然该删，再清记录、删文件
        try:
            refs, used = db.execute(
                f"SELECT COUNT(*), COALESCE(SUM(COALESCE(media_at, '') >= ? OR id IN ({latest})), 0) FROM items "
                "WHERE cover_file = ? OR avatar_file = ?", (cutoff, name, name)).fetchone()
            if refs == 0 or used:  # 已经没人指着它（别处处理过了），或刚被重新用上
                db.rollback()
                continue
            db.execute("UPDATE items SET cover_file=NULL, cover_kind='none', cover_w=NULL, cover_h=NULL WHERE cover_file=?", (name,))
            db.execute("UPDATE items SET avatar_file=NULL WHERE avatar_file=?", (name,))
            (Path(media_dir) / name).unlink(missing_ok=True)
        except OSError as e:  # 比如正被读着：这张先留着，下次再删，记录也不清
            db.rollback()
            log.warning("雷达图删不掉，先留着：%s（%s）", name, type(e).__name__)
            continue
        except BaseException:
            db.rollback()
            raise
        db.commit()  # 删一张清一张，中途被杀也不会留下指向已删文件的记录
        deleted.append(name)
    return deleted
