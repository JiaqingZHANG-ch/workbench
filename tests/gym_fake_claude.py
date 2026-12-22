"""假的 Claude：走真的 SDK，只把最底下的网络换掉，所以抓到的请求体就是真要发出去的那份。"""
import json

import anthropic
import httpx2

from workbench.gym import coach

KEY = "sk-ant-fake-0123456789"  # 编的
USAGE = {"input_tokens": 1000, "output_tokens": 500, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 2000}
COST = (1000 * 4 + 500 * 20 + 2000 * 5) / 1e6


def answer(reply="好。", **kw) -> dict:
    return {**coach.EMPTY, "reply": reply, **kw}


def session(p: dict, change=lambda it: it, **kw) -> dict:
    """从现在的计划 p 出发改一版：change 收一项，返回改过的，None = 拿掉。"""
    pairs = []
    for q in p["pairs"]:
        got = [y for x in (q["a"], q["b"]) if x and (y := change({"id": x["id"], "sets": x["sets"], "rep_low": x["rep_low"],
                                                                 "rep_high": x["rep_high"], "load": "plan"}))]
        if got:
            pairs.append({"a": got[0], "b": got[1] if len(got) > 1 else None})
    return {"mode": "train", "why": "照你说的改", "cardio_min": None, "minutes_max": None, "pairs": pairs, "notes": [], **kw}


class FakeClaude:
    """answers 里依次是：dict（照 schema 的回答）、(停下原因, 文字)、(HTTP 状态码, 错误类型[, error_code])、异常、或收请求体返回以上几种的函数。"""

    def __init__(self, *answers):
        self.answers, self.bodies, self.paths = list(answers), [], []

    def client(self, key):
        return anthropic.Anthropic(api_key=key, max_retries=0, http_client=anthropic.DefaultHttpxClient(
            transport=httpx2.MockTransport(self.handle)))

    def handle(self, req):
        self.paths.append(req.url.path)
        self.bodies.append(req.content.decode("utf-8"))
        a = self.answers.pop(0)
        if callable(a) and not isinstance(a, type):
            a = a(self.bodies[-1])
        if isinstance(a, Exception):
            raise a
        if isinstance(a, tuple) and isinstance(a[0], int):
            err = {"type": a[1], "message": "x"} | ({"details": {"error_code": a[2]}} if len(a) > 2 else {})
            return httpx2.Response(a[0], json={"type": "error", "error": err})
        if req.url.path.endswith("/models"):
            return httpx2.Response(200, json={"data": [], "has_more": False, "first_id": None, "last_id": None})
        stop, text = ("end_turn", json.dumps(a, ensure_ascii=False)) if isinstance(a, dict) else a
        return httpx2.Response(200, json={"id": "msg_x", "type": "message", "role": "assistant", "model": coach.MODEL, "stop_reason": stop,
                                          "stop_sequence": None, "content": [{"type": "text", "text": text}], "usage": USAGE})
