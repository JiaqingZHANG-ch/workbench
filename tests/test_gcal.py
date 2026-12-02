from types import SimpleNamespace

from google.auth.exceptions import RefreshError

from workbench import gcal
from workbench.config import Config

D = "2026-11-23"
TAG = "〔日程助手〕"


class FakeService:
    """内存里的日历：只认 events().list/patch/insert/delete(...).execute()。"""

    def __init__(self, items, fail=None):
        self.items, self.calls, self.fail = items, [], fail

    def events(self):
        return self

    def _run(self, name, kw, result):
        def execute():
            if self.fail:
                raise self.fail
            self.calls.append((name, kw))
            return result
        return SimpleNamespace(execute=execute)

    def list(self, **kw):
        return self._run("list", kw, {"items": self.items})

    def patch(self, **kw):
        return self._run("patch", kw, {})

    def insert(self, **kw):
        return self._run("insert", kw, {"id": "new"})

    def delete(self, **kw):
        return self._run("delete", kw, {})


def ev(eid, title, start, end, mine=True):
    return {"id": eid, "summary": title, "description": ("步骤……\n" + TAG) if mine else "我自己的",
            "start": {"dateTime": f"{D}T{start}:00+01:00"}, "end": {"dateTime": f"{D}T{end}:00+01:00"}}


def writes(s):
    return [c for c in s.calls if c[0] != "list"]


def test_moved_row_patches_only_the_helper_event():
    s = FakeService([ev("a", "项目：EGG 滤波", "19:00", "20:30"), ev("u", "EGG 滤波", "19:00", "20:00", mine=False),
                     ev("b", "看书 30 分钟", "21:15", "21:45")])
    out = gcal.sync(D, [(["19:00", "20:30", "EGG 滤波", "proj"], ["19:30", "21:00", "EGG 滤波", "proj"])], svc=s)
    assert out == {"updated": 1, "created": 0, "deleted": 0}
    (name, kw), = writes(s)
    assert name == "patch" and kw["eventId"] == "a"
    assert kw["body"]["start"] == {"dateTime": f"{D}T19:30:00", "timeZone": "Europe/Paris"}
    assert kw["body"]["summary"] == "项目：EGG 滤波" and "description" not in kw["body"]  # 清晨写的详情不动


def test_new_row_is_inserted_with_tag_color_and_reminders():
    s = FakeService([])
    out = gcal.sync(D, [(None, ["21:00", "21:30", "自由时间", "life"]), (None, ["18:00", "", "睡觉", "life"]),
                        (["17:00", "17:30", "出门 → 6B", "must"], ["17:10", "17:40", "出门 → 6B", "must"])],
                    descriptions={"自由时间": "放下电脑，洗澡。"}, svc=s)
    assert out == {"updated": 0, "created": 2, "deleted": 0}  # 睡觉不写；通勤找不到就新建
    (_, a), (_, b) = writes(s)
    assert a["body"]["description"] == "放下电脑，洗澡。\n" + TAG and a["body"]["colorId"] == "2"
    assert a["body"]["reminders"] == {"useDefault": False, "overrides": [{"method": "popup", "minutes": 0}]}
    assert b["body"]["colorId"] == "8" and {"method": "popup", "minutes": 10} in b["body"]["reminders"]["overrides"]


def test_deleted_row_deletes_only_matching_helper_event():
    s = FakeService([ev("a", "EGG 滤波", "19:00", "20:30"), ev("u", "健身", "14:00", "16:00", mine=False)])
    out = gcal.sync(D, [(["19:00", "20:30", "EGG 滤波", "proj"], None), (["14:00", "16:00", "健身", "must"], None)], svc=s)
    assert out["deleted"] == 1 and writes(s) == [("delete", {"calendarId": "primary", "eventId": "a"})]


def test_no_token_and_expired_token_give_plain_reasons(tmp_path):
    cfg = Config(tmp_path / "s.json", tmp_path, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", gcal_dir=tmp_path, map_progress_json=tmp_path / "mp.json")
    assert "还没授权" in gcal.sync(D, [(None, ["21:00", "21:30", "自由时间", "life"])], cfg=cfg)["error"]
    s = FakeService([], fail=RefreshError("invalid_grant"))
    assert "授权过期" in gcal.sync(D, [(None, ["21:00", "21:30", "自由时间", "life"])], svc=s)["error"]
    assert gcal.sync(D, [], svc=s) == {"updated": 0, "created": 0, "deleted": 0}  # 没变化就不去连


def test_rest_rows_and_bad_times_are_not_sent():
    s = FakeService([])
    out = gcal.sync(D, [(None, ["15:00", "15:15", "休息一下，离开桌子", "life"]), (None, ["23:00", "00:30", "夜读", "must"])], svc=s)
    assert out == {"updated": 0, "created": 0, "deleted": 0} and writes(s) == []


def test_syncs_run_one_at_a_time():
    import threading
    import time
    spans = []

    class Slow(FakeService):
        def list(self, **kw):
            t0 = time.perf_counter()
            time.sleep(0.05)
            spans.append((t0, time.perf_counter()))
            return super().list(**kw)
    s = Slow([])
    ts = [threading.Thread(target=gcal.sync, args=(D, [(None, ["21:00", "21:30", "自由时间", "life"])]), kwargs={"svc": s})
          for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    (a0, a1), (b0, b1) = sorted(spans)
    assert a1 <= b0  # 后一个等前一个做完：不会两个同时找事件、各建一条
