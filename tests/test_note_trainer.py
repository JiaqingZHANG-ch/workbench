import json

from workbench import note_trainer
from workbench.config import Config


def _fake_client(payload: dict):
    class _Block:
        type = "text"
        text = json.dumps(payload, ensure_ascii=False)

    class _Msg:
        stop_reason = "end_turn"
        content = [_Block()]

    class _Client:
        class beta:
            class messages:
                @staticmethod
                def create(**kw):
                    return _Msg()

    return _Client()


def test_note_trainer_generate_and_grade(tmp_path):
    courses = tmp_path / "02-课程"
    cdir = courses / "并行与分布式编程" / "从零复习"
    cdir.mkdir(parents=True)
    (cdir / "并行与分布式编程｜从零复习 12｜speedup.md").write_text("# Speedup\nAmdahl: s <= 1/f", encoding="utf-8")
    (cdir / "并行与分布式编程｜从零复习 13｜OpenMP.md").write_text("# OpenMP\nshared/private", encoding="utf-8")
    cfg = Config(tmp_path / "s.json", tmp_path / "out", tmp_path / "m.html", courses, tmp_path / "w.db", "V", vault_dir=tmp_path)

    gen_payload = {
        "title": "Amdahl 上限与加速比计算",
        "question_fr": "Calculez le speedup maximal si f = 0,2.",
        "setup": "第 1 步：写出 Amdahl 公式 s(N,P) = 1 / (f + (1-f)/P)。",
        "task": "当 P=4 和 P→∞ 时分别算出加速比与效率。",
        "hint": "把 f=0.2 代入分母。",
        "rubric": ["正确代入 P=4 得 s=2.5", "正确写出 P→∞ 上限 1/0.2=5"],
        "model_answer": "P=4 时 s=1/(0.2+0.2)=2.5，e=0.625；P→∞ 上限为 5。",
    }
    prob = note_trainer.generate("并行与分布式编程｜从零复习 12｜speedup", "interleave", cfg=cfg, client=_fake_client(gen_payload))
    assert prob["ok"] is True and prob["title"] == gen_payload["title"]

    grade_payload = {
        "passed": True,
        "hits": ["正确算出 P=4 时 s=2.5", "正确写出上限 5"],
        "misses": [],
        "critique": "推导准确。",
        "followup": "若改为分布式内存按比例扩大问题规模，应改用哪条定律？",
        "french_polish": "Avec f = 0,2 et P = 4, s = 2,5 et e = 0,625. La borne supérieure d'Amdahl est 1 / 0,2 = 5.",
    }
    res = note_trainer.grade("并行与分布式编程｜从零复习 12｜speedup", "interleave", prob, "P=4 时 s=2.5，上限 5。", cfg=cfg, client=_fake_client(grade_payload))
    assert res["ok"] is True and res["passed"] is True and "Amdahl" in res["french_polish"]
