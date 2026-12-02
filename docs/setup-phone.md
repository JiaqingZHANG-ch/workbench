# 手机上用工作台：日历授权 + 手机打开

这两件要你自己做（要登你的账号、装 App）。都只做一次。

## 一、让工作台改你的 Google 日历（约 10 分钟）

做完以后，你在工作台里说「我晚了」，手机日历上的提醒一分钟内跟着改到新时间。

1. 打开 https://console.cloud.google.com/ ，左上角新建一个项目，名字随便，比如「工作台」。
2. 左边菜单「API 和服务」→「库」，搜 **Google Calendar API**，点「启用」。
3. 「API 和服务」→「OAuth 同意屏幕」：
   - 用户类型选「外部」；应用名写「工作台」，邮箱填你自己的。
   - 「测试用户」里加上你自己的 Google 邮箱。
   - 最后点「**发布应用**」，改成「正式版」。不发布的话，授权 7 天就过期，要反复重来。只有你自己用，不需要 Google 审核。
4. 「API 和服务」→「凭据」→「创建凭据」→「OAuth 客户端 ID」，应用类型选「**桌面应用**」。建好后点「下载 JSON」。
5. 把下载的文件改名成 `credentials.json`，放进这个文件夹（没有就新建）：
   `U:\Obsidian\AI工作空间\工具与运行环境\google-calendar\`
6. 打开 `data/config.json`，加一行（注意前一行末尾要有逗号）：
   `"gcal_dir": "U:/Obsidian/AI工作空间/工具与运行环境/google-calendar"`
7. 在工作台目录的 PowerShell 里跑：
   ```powershell
   . "U:\Obsidian\AI工作空间\加载AI工作空间.ps1"; uv run python tools/gcal_auth.py
   ```
   浏览器会打开，选你的账号。看到「Google 尚未验证此应用」，点「高级」→「转至工作台（不安全）」→ 允许。这是因为应用是你自己建的、没送审，不是别人的应用。
8. 看到「授权好了」后，重启工作台。

`credentials.json` 和 `token.json` 相当于钥匙：不要发给别人，不要放进 git 或知识库的其他地方。哪天对话框里说「手机日历授权过期」，就把第 7 步再跑一次。

## 二、手机打开工作台（约 10 分钟）

工作台跑在你的电脑上。Tailscale 会把手机和电脑连进同一个私人网络，只有你的设备能访问，外人看不到。**前提是电脑开着、工作台在运行。**

1. 电脑上装 Tailscale（https://tailscale.com/download ），用你的 Google 账号登录。
2. iPhone 上在 App Store 装 Tailscale，用同一个账号登录，打开 VPN 开关。
3. 电脑上在 PowerShell 里跑：
   ```powershell
   tailscale serve --bg 8790
   ```
   再跑 `tailscale serve status`，会显示一个 `https://<电脑名>.<一串>.ts.net` 的地址。
4. iPhone 的 Safari 打开这个地址，点「分享」→「添加到主屏幕」。以后点这个图标就能打开工作台。
5. 右下角的对话框可以直接打字。如果话筒按钮在 iPhone 上用不了，就点输入框，用键盘上自带的麦克风（听写）说话。

不想用了：电脑上跑 `tailscale serve reset`，手机就连不上了。
