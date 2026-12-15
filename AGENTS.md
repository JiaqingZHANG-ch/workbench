# AGENTS.md

个人工作台（FastAPI + SQLite + 原生前端），**公开仓库**。

## 必读文件
- `PRODUCT.md`：产品定位、核心约束与数据来源
- `DESIGN.md`：视觉系统、配色与布局规范

## 目录地图
- `src/`：Python 后端（`src/workbench/`：API、日程、课程、健身、法语、学习、记忆、MCP）
- `web/`：原生 HTML/CSS/ES module 前端（电脑与手机均需一屏不滚；一屏例外——桌面专用页、允许滚动的页和局部滚动——以 `PRODUCT.md` / `DESIGN.md` 为准）
- `tools/`：检查与运维脚本（`check.py`、`check_one_screen.mjs`、`a11y_check.mjs`、`shot.mjs`、`publish.sh` 等）
- `tests/`：自动化测试（`pytest` 与 `node --test`）
- `docs/`：设计规格、计划、调研与示例图
- `data/`：本机私人数据与配置（已 gitignore，不进 git）

## 别碰什么
- **私人数据与公开仓库**：`data/` 不进 git、不读不打印；代码、测试、文档与提交中不写任何个人数据（真名、用户名路径、账户、身体数据等）。
- **密钥**：只从环境变量读，不写进代码、测试或日志。
- **推送与真服**：不直接 `git push`，推送走 `tools/publish.sh` 且先问主人；不动 8790 服务，界面验收用独立测试服（8791）。

## 检查命令
- 改完代码跑：`python tools/check.py`（跑 `pytest`、`node --test`、`doctor`，改 `web/` 时加跑一屏检查）。会排队；退出 75＝没轮到、没查。
