"""从前线训练地图的 HTML（编译好的 React 单页，只读）里抠出每一课的原始数据，上课页用。
（网状图那部分 11-28 删了：网状图合进了学习页，读的是学习路线。）
"""
import json
import re


class GraphError(Exception):
    pass


_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def _js_string(s, i):
    """从 s[i] 的引号（' 或 `）开始读一个 JS 字符串字面量，返回解码后的内容。"""
    q, out, i = s[i], [], i + 1
    while s[i] != q:
        if s[i] == "\\":
            n = s[i + 1]
            if n == "u":
                out.append(chr(int(s[i + 2:i + 6], 16))); i += 6; continue
            if n == "x":
                out.append(chr(int(s[i + 2:i + 4], 16))); i += 4; continue
            if n == "\n":  # 续行
                i += 2; continue
            out.append(_ESC.get(n, n)); i += 2; continue
        out.append(s[i]); i += 1
    return "".join(out)


def _default_line(w):
    # 和地图里的 Ud(w) 一样：课本身没写 dim 时按周归线
    return "cs" if w <= 4 else "meta" if w <= 8 else "design" if w <= 10 else "e2e" if w == 11 else "cs" if w <= 13 else "agent" if w <= 18 else "e2e" if w <= 21 else "fde"


def raw_lessons(html: str) -> list[dict]:
    """地图里每一课的原始对象（标题、周、视频片段、要点、题……），上课页也用。"""
    out = []
    try:
        for m in re.finditer(r"JSON\.parse\(([\'`])(?=\[\{\"id\":\"w\d)", html):
            out += json.loads(_js_string(html, m.start(1)))
    except (ValueError, IndexError, KeyError) as e:
        raise GraphError(f"课程数据读不出来：{e}") from e
    return out
