import sqlite3
from datetime import date

from workbench import backup


def test_backup_once_a_day_and_keeps_14(tmp_path):
    data, dest = tmp_path / "data", tmp_path / "备份"
    data.mkdir()
    with sqlite3.connect(data / "w.db") as c:
        c.execute("create table t(x)")
        c.execute("insert into t values (1)")
    c.close()
    (data / "a.jsonl").write_text("{}\n", encoding="utf-8")
    (data / ".env").write_text("KEY=秘密", encoding="utf-8")
    (data / "chat").mkdir()
    (data / "chat" / "x.jsonl").write_text("{}", encoding="utf-8")

    made = backup.run(data, dest, date(2026, 12, 11))
    assert sorted(p.name for p in made.iterdir()) == ["a.jsonl", "chat", "w.db"]  # .env 不备
    with sqlite3.connect(made / "w.db") as c:
        assert c.execute("select x from t").fetchall() == [(1,)]
    c.close()
    assert backup.run(data, dest, date(2026, 12, 11)) is None  # 同一天不重复

    for d in range(1, 20):
        backup.run(data, dest, date(2027, 1, d))
    names = sorted(p.name for p in dest.iterdir())
    assert len(names) == 14 and names[0] == "2027-01-06"
