"""授权工作台改你的 Google 日历（只要做一次）。步骤见 docs/setup-phone.md。
用法（在工作台目录）：uv run python tools/gcal_auth.py
会打开浏览器让你点同意，然后把令牌存进配置里 gcal_dir 下的 token.json。不打印令牌内容。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from google_auth_oauthlib.flow import InstalledAppFlow  # noqa: E402

from workbench.config import load_config  # noqa: E402
from workbench.gcal import SCOPES  # noqa: E402

d = load_config().gcal_dir
if not d or not (Path(d) / "credentials.json").exists():
    sys.exit("先在 data/config.json 写 gcal_dir，并把下载的 credentials.json 放进那个文件夹")
creds = InstalledAppFlow.from_client_secrets_file(str(Path(d) / "credentials.json"), SCOPES).run_local_server(port=0)
(Path(d) / "token.json").write_text(creds.to_json(), encoding="utf-8")
print("授权好了，重启工作台就能同步手机日历。")
