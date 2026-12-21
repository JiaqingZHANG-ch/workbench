"""雷达读的 config.json 键要登记进 Config，不然 /api/health 把它们报成「不认识的键」、状态掉成 degraded。"""
import ast
import json
import logging
from pathlib import Path

from workbench import config, health

ROOT = Path(__file__).resolve().parents[1]
RADAR_RAW = {
    "radar_x_source": "rsshub",
    "radar_rsshub_dir": "C:/path/to/rsshub",
    "radar_x_handles": ["karpathy", "sama"],
    "radar_x_filter_handles": ["thedankoe"],
    "radar_x_max_per_handle": 5,
    "radar_x_max_reads_per_run": 100,
}


def _example_with_radar() -> dict:
    raw = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    raw.update(RADAR_RAW)
    return raw


def test_radar_keys_not_reported_unknown_by_health_check():
    items = health.check_config(raw=_example_with_radar())
    assert [i for i in items if i["kind"] == "unknown"] == []


def test_radar_keys_not_warned_by_from_raw(caplog):
    config._warned.clear()
    with caplog.at_level(logging.WARNING, logger="workbench.config"):
        cfg = config.from_raw(_example_with_radar())
    assert "不认识的键" not in caplog.text
    assert cfg.radar_x_source == "rsshub" and cfg.radar_x_handles == ["karpathy", "sama"]


def test_every_radar_key_read_by_fetch_script_is_registered():
    """tools/radar_fetch.py 的 load_x_config 读到的 radar_* 键都得在 Config 里（新增的键没登记就失败）。"""
    tree = ast.parse((ROOT / "tools" / "radar_fetch.py").read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "load_x_config")
    keys = {n.value for n in ast.walk(fn)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith("radar_")}
    assert keys == set(RADAR_RAW)
    assert keys <= health.CONFIG_KEYS
