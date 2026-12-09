"""config.env 读取工作台私有 data/.env 的测试。"""
from workbench import config


def test_env_reads_workbench_dotenv_without_global_env(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text("# comment\nWORKBENCH_TEST_SECRET = 'abc123'\n", encoding="utf-8")
    monkeypatch.delenv("WORKBENCH_TEST_SECRET", raising=False)
    monkeypatch.setattr(config, "ENV_FILE", p)
    assert config.env("WORKBENCH_TEST_SECRET") == "abc123"
    assert config.env("WORKBENCH_MISSING_SECRET") is None

    monkeypatch.setenv("WORKBENCH_TEST_SECRET", "override")
    assert config.env("WORKBENCH_TEST_SECRET") == "override"
