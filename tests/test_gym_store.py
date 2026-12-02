from datetime import date

from workbench.gym import store
from workbench.gym.store import SetLog


def test_store_roundtrip(tmp_path):
    db = store.connect(tmp_path / "w.db")
    store.connect(tmp_path / "w.db")  # 建表幂等
    assert store.first_day(db) is None
    a = [SetLog("bench", 1, 40, 10, False), SetLog("bench", 2, 40, 9, True)]
    b = [SetLog("bench", 1, 42.5, 8, False), SetLog("row", 1, 30, 12, False)]
    store.log_session(db, date(2026, 11, 2), "upper", False, a)
    store.log_session(db, date(2026, 11, 9), "upper", True, b)
    h = store.history(db, "bench")
    assert h == [a]  # b 是减量周的课，不算进阶历史
    store.log_session(db, date(2026, 11, 16), "upper", False, b)
    assert store.history(db, "bench") == [[b[0]], a]  # 最近在前，每项是一次课的各组
    assert store.history(db, "bench", limit=1) == [[b[0]]]
    assert store.history(db, "nope") == []
    assert store.first_day(db) == date(2026, 11, 2)
    assert store.sessions_between(db, date(2026, 11, 3), date(2026, 11, 9)) == [(date(2026, 11, 9), "upper", True)]
    assert len(store.sessions_between(db, date(2026, 11, 2), date(2026, 11, 9))) == 2


def test_unavailable_persists(tmp_path):
    p = tmp_path / "w.db"
    db = store.connect(p)
    assert store.unavailable(db) == set()
    store.mark_unavailable(db, "bench")
    store.mark_unavailable(db, "bench")
    db.close()
    assert store.unavailable(store.connect(p)) == {"bench"}


def test_saving_same_session_twice_does_not_duplicate(tmp_path):
    db = store.connect(tmp_path / "w.db")
    a = [SetLog("bench", 1, 40, 10, False), SetLog("bench", 2, 40, 9, False)]
    sid, changed = store.save_session(db, date(2026, 11, 2), "d1", False, a)
    assert changed
    assert store.save_session(db, date(2026, 11, 2), "d1", False, a) == (sid, False)  # 超时重存：什么都不变
    fixed = [SetLog("bench", 1, 40, 10, False), SetLog("bench", 2, 40, 8, False)]
    assert store.save_session(db, date(2026, 11, 2), "d1", False, fixed) == (sid, True)  # 改了一组：整节换成新的
    assert store.history(db, "bench") == [fixed]
    assert len(store.sessions_between(db, date(2026, 11, 2), date(2026, 11, 2))) == 1
