# codex-quota-monitor 安装与操作手册

`codex-quota-monitor` 是一个适用于 macOS 的 Codex 额度监控插件，可在原生菜单栏弹窗和 Codex 对话中显示真实 5 小时额度、周额度、刷新时间以及 Token 使用统计。

当前版本：`v0.9.1`。支持 macOS 13 及更高版本；菜单栏应用会在本机从源码编译，可用于 Apple Silicon（M 系列）和 Intel Mac。

仓库地址：[github.com/hsiaowei/codex-quota-monitor](https://github.com/hsiaowei/codex-quota-monitor)

<img width="381" height="405" alt="image" src="https://github.com/user-attachments/assets/4644852e-b345-4da5-96ca-6bd96dfd076e" />
<img width="370" height="579" alt="image" src="https://github.com/user-attachments/assets/1a38832e-de36-47a3-9380-13d0c7fc66ce" />


## 1. 功能

- Codex 5 小时额度与周额度的剩余百分比、已用百分比、刷新时间和倒计时
- 菜单栏同时显示 5 小时与周额度，例如 `5h 82% · 周 94%`；缺少某个窗口时自动只显示现有额度
- 固定选择官方 `codex` 额度桶，忽略 `gpt-reserve/base_model_inference` 等备用桶
- 今日消耗（周额度）：实时累计官方周额度 `usedPercent` 的上涨量
- 今日 Tokens：根据这台 Mac 的本机 Codex 会话实时累计
- 昨日官方 Tokens；如果昨日是周六或周日，则显示上周五
- 本周与本月 Tokens：官方历史数据 + 今日本机实时数据
- ChatGPT 套餐、credits 余额和额度重置券
- 在额度重置券上方显示订阅有效期卡片；自动读取本机 Codex 登录 JWT 的订阅到期声明，无需手动设置日期
- 官方用量接口不可用时，自动显示上次成功获取的本机缓存
- 信任插件的 `SessionStart` 钩子后，Codex 本地会话启动或恢复时自动启动菜单栏程序；已经运行时不会重复打开
- 启动、手动或每 5 分钟刷新发现 5 小时额度或周额度仍为 100% 时，自动发起一次最小 Codex 请求，固定未使用额度窗口的重置时间，并在成功后弹出 macOS 系统提醒
- Token 不足 1 亿时以“万”显示；达到 1 亿后按“亿 + 万”分段显示，例如 `1亿2345.6万`。余下的万数为 0 时直接显示 `2亿`，小数保留一位并四舍五入

## 2. 完整安装

以下步骤适用于一台尚未安装本插件的 Mac。建议按顺序执行，不要跳过“安装前检查”。

### 2.1 系统和软件要求

| 项目 | 要求 | 检查命令 |
|---|---|---|
| 操作系统 | macOS 13 或更高版本 | `sw_vers -productVersion` |
| Codex CLI | 必须可在终端运行；额度接口依赖本机 `codex app-server` | `codex --version` |
| Codex 登录 | 必须使用 ChatGPT 账号登录；API Key 登录不提供此插件所需的 ChatGPT 额度 | `codex login status` |
| Git | 用于下载和更新项目 | `git --version` |
| Python | Python 3.10 或更高版本 | `python3 --version` |
| Xcode Command Line Tools | 首次构建原生菜单栏应用需要 | `xcrun clang --version` |

如果最后一条命令提示找不到开发工具，执行：

```bash
xcode-select --install
```

完成系统弹窗中的安装后，再次运行 `xcrun clang --version`。Xcode Command Line Tools 通常也会提供 Git；如果 `git --version` 仍失败，请参考 [Git 官方安装说明](https://git-scm.com/download/mac)。

如果 `codex --version` 失败，请先按 [OpenAI Codex CLI 官方说明](https://learn.chatgpt.com/docs/codex/cli) 安装或更新 CLI。如果 `python3 --version` 低于 3.10，请从 [Python 官方网站](https://www.python.org/downloads/macos/) 安装新版 Python。

`codex login status` 应显示 `Logged in using ChatGPT`。如果尚未登录，请先运行 `codex login` 并按提示完成 ChatGPT 登录。

Codex 插件和 marketplace 的机制可参考 [OpenAI Plugins 文档](https://developers.openai.com/plugins/)。

### 2.2 下载项目

建议把项目固定放在 `$HOME/Workspace/codex-quota-monitor`，后续的快捷命令会使用这个稳定路径：

```bash
mkdir -p "$HOME/Workspace"
git clone https://github.com/hsiaowei/codex-quota-monitor.git "$HOME/Workspace/codex-quota-monitor"
cd "$HOME/Workspace/codex-quota-monitor"
```

如果目录已经存在，不要再次克隆。执行以下命令核对仓库来源：

```bash
git -C "$HOME/Workspace/codex-quota-monitor" remote get-url origin
```

结果应包含 `hsiaowei/codex-quota-monitor`。如果它指向其他项目，请不要覆盖该目录，先在 Finder 中确认并处理路径冲突。

### 2.3 注册本地插件市场

仓库自带标准 marketplace 文件 `.agents/plugins/marketplace.json`。执行：

```bash
codex plugin marketplace add "$HOME/Workspace/codex-quota-monitor"
```

然后检查：

```bash
codex plugin marketplace list
```

列表中应出现：

```text
codex-quota-monitor-local
```

这一步只需要执行一次。它让 Codex 知道从哪个本地仓库读取插件，不需要手动修改 `~/.codex/config.toml`。

如果提示同名 marketplace 已存在，先用 `codex plugin marketplace list` 核对其 `ROOT`。ROOT 正确指向当前仓库时无需重复添加；ROOT 错误时，按“常见问题”中的 marketplace 路径修复步骤处理。

### 2.4 安装插件

```bash
codex plugin add codex-quota-monitor@codex-quota-monitor-local
```

检查安装结果：

```bash
codex plugin list
```

应能看到 `codex-quota-monitor@codex-quota-monitor-local`，状态为 `installed, enabled`。

### 2.5 安装 `codex-use` 快捷命令

默认使用系统公共命令目录。终端询问管理员密码时，输入过程不会显示字符，这是 macOS 的正常行为：

```bash
sudo mkdir -p /usr/local/bin
sudo ln -s "$HOME/Workspace/codex-quota-monitor/scripts/codex-use.sh" /usr/local/bin/codex-use
```

验证：

```bash
command -v codex-use
codex-use --help
codex-use version
```

正常情况下，第一条命令返回 `/usr/local/bin/codex-use`，第二条命令显示 `start`、`stop`、`restart`、`status` 和 `version`，第三条命令显示当前插件与菜单栏应用版本。

如果 `ln` 提示 `File exists`，先运行：

```bash
ls -l /usr/local/bin/codex-use
```

如果它已经指向当前仓库中的 `scripts/codex-use.sh`，无需处理；如果指向旧目录，先执行 `sudo unlink /usr/local/bin/codex-use`，再重新运行上面的 `ln -s` 命令。

如果没有管理员权限，可以改用个人命令目录：

```bash
mkdir -p "$HOME/.local/bin"
ln -s "$HOME/Workspace/codex-quota-monitor/scripts/codex-use.sh" "$HOME/.local/bin/codex-use"
```

然后在 `~/.zshrc` 中加入以下一行，并重新打开终端：

```bash
export PATH="$HOME/.local/bin:$PATH"
```

正常 Git 克隆会保留脚本的执行权限。只有运行时出现 `Permission denied`，才需要执行：

```bash
chmod +x "$HOME/Workspace/codex-quota-monitor/scripts/codex-use.sh"
```

### 2.6 启用随 Codex 自动启动

插件内置 `SessionStart` 钩子。安装或更新插件后，完全退出并重新打开 Codex，或新建本地任务；如果 Codex 提示钩子需要审核，请输入 `/hooks`，找到 `codex-quota-monitor` 的启动钩子并选择信任。

信任后，Codex 本地会话在 `startup` 或 `resume` 时会异步启动额度菜单栏。启动器会先检查 `CodexQuotaMenu` 是否已经运行，因此切换或恢复多个任务不会重复打开。未信任钩子时，插件的额度查询仍可正常使用，只是不会自动启动菜单栏。

根据 OpenAI 的安全规则，安装或启用插件不会自动信任其中的命令钩子；钩子内容变化后也需要重新审核。可随时通过 `/hooks` 禁用该自动启动钩子。

### 2.7 首次手动启动

```bash
codex-use start
```

首次启动会自动编译原生菜单栏应用，可能需要几秒钟。成功后会显示：

```text
已打开 Codex 额度菜单栏。点击顶部的额度百分比可以展开或收起额度面板。
```

读取完成后，macOS 顶部菜单栏会显示类似 `5h 82% · 周 94%`。如果官方只返回一个额度窗口，则只显示对应的一项。点击它即可展开额度面板。

如果自动启动钩子已经成功运行，则无需再次执行这条命令；它主要用于首次构建、手动启动和故障排查。

### 2.8 完成安装验证

依次执行：

```bash
codex-use status
python3 "$HOME/Workspace/codex-quota-monitor/scripts/codex_quota.py"
codex plugin list
```

确认以下结果：

1. `codex-use status` 显示菜单栏正在运行。
2. Python 命令能打印 Codex 实际额度，而不是登录或权限错误。
3. `codex plugin list` 显示插件已安装并启用。

最后关闭当前 Codex 任务并新建一个任务，再输入：

> 打开 Codex 额度菜单栏

插件安装后必须新建任务，已有任务不会在中途重新加载新插件。

如果新任务仍看不到插件，请完全退出并重新打开 Codex 桌面应用，然后再次新建任务。插件不支持 Codex IDE 扩展中的插件浏览与安装。

## 3. 日常使用

### 3.1 展开和收起

点击 macOS 顶部菜单栏的额度百分比（例如 `5h 82% · 周 94%`）即可展开额度窗口。再次点击，或点击窗口外部，可收起窗口。

### 3.2 手动刷新

打开额度窗口，点击右上角的“刷新”按钮。菜单栏程序启动时会创建一个常驻的 `codex app-server` 子进程，手动刷新、每 5 分钟自动补查和额度变化通知都复用这个进程。5 小时额度和周额度倒计时每 30 秒更新一次。

如果账号或额度查询失败，菜单栏会保留本次运行中上次成功读取的数据，弹窗标注“上次数据”。将鼠标悬停在标记上可查看错误。首次查询尚未成功时会显示“读取失败”。进程意外退出或整批查询在 20 秒内完全无响应时，程序会在 10 秒后自动重连并刷新。单个接口超时不会重启进程。

启动首次刷新、点击按钮手动刷新和每 5 分钟自动补查，都会执行额度窗口维持检查。官方返回 5 小时额度时，只有该额度为 100% 才会发起一次真实、最小化的 Codex 请求；即使周额度为 100%，只要 5 小时额度不是 100% 就不会执行。仅当官方没有返回 5 小时窗口时，才回退检查周额度。最小请求成功后，5 小时窗口至少冷却 5 小时，周额度回退至少冷却 7 天；请求失败时最早 15 分钟后重试。

### 3.3 退出

打开额度窗口，点击右上角的“退出”按钮，或者运行：

```bash
codex-use stop
```

注意：当前停止命令按进程名关闭 `CodexQuotaMenu`。如果同时运行了多个项目副本，它们会一起停止。

## 4. `codex-use` 命令

### 启动

```bash
codex-use start
```

### 停止

```bash
codex-use stop
```

### 重启

```bash
codex-use restart
```

### 查看状态

```bash
codex-use status
```

### 查看版本

```bash
codex-use version
```

示例输出：

```text
codex-quota-monitor v0.9.1
CodexQuotaMenu v0.9.1 (build 23)
```

### 强制重建并重启

修改过原生界面、普通重启没有更新，或者应用无法正常打开时执行：

```bash
python3 "$HOME/Workspace/codex-quota-monitor/scripts/launch_menu_bar.py" --stop
python3 "$HOME/Workspace/codex-quota-monitor/scripts/launch_menu_bar.py" --rebuild
```

## 5. 在终端查看额度

显示中文额度卡片：

```bash
python3 "$HOME/Workspace/codex-quota-monitor/scripts/codex_quota.py"
```

显示机器可读 JSON：

```bash
python3 "$HOME/Workspace/codex-quota-monitor/scripts/codex_quota.py" --json
```

默认会遮住部分邮箱地址。明确需要完整邮箱时执行：

```bash
python3 "$HOME/Workspace/codex-quota-monitor/scripts/codex_quota.py" --show-email
```

## 6. 更新与重新安装

### 6.1 更新源码

```bash
cd "$HOME/Workspace/codex-quota-monitor"
git pull --ff-only
```

### 6.2 重新安装插件缓存

先移除已安装的缓存副本，再从已更新的本地 marketplace 安装：

```bash
codex plugin remove codex-quota-monitor@codex-quota-monitor-local
codex plugin add codex-quota-monitor@codex-quota-monitor-local
```

如果 `remove` 提示插件尚未安装，可以忽略该提示，继续运行 `add`。

### 6.3 重建菜单栏并新建任务

```bash
python3 "$HOME/Workspace/codex-quota-monitor/scripts/launch_menu_bar.py" --stop
python3 "$HOME/Workspace/codex-quota-monitor/scripts/launch_menu_bar.py" --rebuild
```

然后完全退出并重新打开 Codex 桌面应用，再新建任务，确保 Codex 加载刚安装的插件版本。

## 7. 数据口径

### 5 小时额度

5 小时额度直接读取官方接口返回的 300 分钟窗口，不根据 Tokens 推算。菜单栏弹窗将 5 小时额度和周额度分开展示，两个区块各自显示剩余百分比、进度条、已用百分比、倒计时和重置时间。菜单栏状态项同时显示可用的额度，例如 `5h 82% · 周 94%`。

成功刷新后，如果官方接口没有返回 300 分钟窗口，Pro 和 Pro Lite 套餐的菜单栏弹窗会隐藏整个 5 小时额度区块并收起空白，其他套餐仍显示“暂无数据”。一旦刷新或实时通知返回该窗口，所有套餐都会显示实际额度。

### 订阅有效期

额度弹窗会在“额度重置券”上方显示浅绿色订阅有效期卡片，左侧显示剩余天数，右侧以本地时区显示精确到分钟的到期时间 `yyyy-MM-dd HH:mm`。无需手动设置到期日。

读取顺序如下：

1. 如果未来 `account/read` 或 `account/rateLimits/read` 直接返回订阅到期字段，优先使用官方接口值。
2. 否则读取 `~/.codex/auth.json` 中的 `tokens.id_token`，仅在内存中解码 JWT payload，并读取 `https://api.openai.com/auth.chatgpt_subscription_active_until`。
3. 找不到该 claim、JWT 格式无效或尚未使用 ChatGPT 登录时显示“暂无数据”。

插件明确忽略 JWT 的普通 `exp` 字段，因为它表示登录令牌到期时间，不是 Plus/Pro 订阅到期日；也不会把额度重置券的 `expiresAt` 当成订阅有效期。JWT、认证文件内容和其他 claims 不会输出、缓存或写入日志，组件只保留解析出的订阅到期时间用于当前界面显示。

剩余天数按精确剩余时长除以 24 小时并向上取整，不会同时重复计算起始日和到期日；例如 10 月 27 日到 11 月 27 日显示 31 天，不足 24 小时显示 1 天。到期时刻已过时不会因为仍处于同一自然日而继续显示“1天”。如果 JWT 中的到期时刻已过，但本次成功的实时官方响应仍在 `account.planType`（额度桶字段作为回退）明确返回 `plus` 或 `pro` 套餐，组件会以 JWT 原始到期时刻为锚点、按自然月向后滚动到未来，并在卡片提示中说明该日期来自续期推算。以原始日期为锚点可避免 29/30/31 日经过二月后永久漂移。免费、未知套餐或官方额度接口不可用时不会推算续期。

### 今日 Tokens

从这台 Mac 的本机 Codex 活动会话与归档会话 Token 数值事件实时累计，不包含其他电脑、网页端或尚未同步的云端任务。插件会对跨目录的同一事件去重，并把当天每个会话已观察到的最大数值累计和累计计数检查点保存在 `~/.codex/codex-quota-monitor/daily-local-token-cache.json`。因此 Codex 升级或重启导致会话文件被迁移、截断、归档或暂时不可见时，今日数值不会回退，恢复后的新增用量也会继续累加；缓存只包含本地日期、会话文件名、Token 数值和更新时间，不包含对话内容或登录信息。

### 今日消耗（周额度）

插件在本机持续观察官方周额度 `usedPercent`：百分比上涨时计入今日累计，滚动窗口释放旧用量导致的下降不扣减。菜单栏优先监听 `account/rateLimits/updated` 实时通知，并通过手动刷新和每 5 分钟自动刷新补查。

显示在周额度标题内，不再单独占用一行：

```text
周额度（今日消耗：约5%）                         95%
```

该数值来自官方周额度百分比的本机变化记录，但官方百分比仅提供整数精度，而且插件未运行期间可能漏掉变化，因此始终标记为“约”。首次启用或跨日后，以首次观察到的额度作为基线；完整统计从启用后的下一天开始更可靠。缓存位于 `~/.codex/codex-quota-monitor/daily-weekly-quota-cache.json`，只保存日期、数字百分比和本地时间戳，不保存登录信息。

### 100% 额度窗口维持

官方额度窗口从未使用时，重置时间可能随查询继续向后移动。插件在启动首次刷新、手动刷新和每 5 分钟自动刷新成功后都会检查官方剩余百分比。官方返回 5 小时额度时，只以该窗口为触发条件：5 小时额度为 100% 才执行最小请求；即使周额度为 100%，只要 5 小时额度不是 100% 就不会执行。仅当官方完全没有返回 5 小时窗口时，才回退到周额度 100% 作为触发条件。

触发后，插件通过 `codex exec --model gpt-5.5` 发起一次要求只回复 `OK` 的真实请求。该请求固定使用 GPT-5.5、只读沙箱，不调用工具，也不使用额度重置券。

最小请求成功后，5 小时窗口至少冷却 5 小时，周额度回退至少冷却 7 天，并在官方未来的重置时间更晚时延长到该时间。即使接口暂时返回过期或缺失的 `resetsAt`，或最小请求太小导致官方整数百分比仍显示 100%，连续刷新也不会在同一窗口重复请求。只有请求失败时才使用 15 分钟重试冷却。

请求完成后产生的临时任务会自动归档，但其数值 Token 事件仍计入“今日 Tokens”。插件只把触发时间、原因和每个窗口下次允许触发的时间保存到 `~/.codex/codex-quota-monitor/quota-keepalive.json`，不记录请求内容、回复内容或认证信息。需要临时关闭这一功能时，可在启动菜单栏程序前设置环境变量 `CODEX_QUOTA_KEEPALIVE=0`。

最小 Token 请求确认成功后，菜单栏应用会弹出 macOS 系统提醒：“检测到额度为 100%，已执行一次最小 Token 消耗以固定重置时间。”首次触发时 macOS 可能询问通知权限，请选择“允许”。处于冷却期、无需触发或请求失败时不会发送成功提醒。

### 昨日或上周五

读取官方每日用量数据。若昨日是周六或周日，则自动回退到上周五。官方尚未返回指定日期时显示“暂无数据”，不会显示成 0。

如果官方接口暂时不可用，但本机已有上次成功获取的数据：

- “昨日/上周五”数值、本周“官方历史”和本月“官方历史”会变成黄色
- `ⓘ` 和“数据缓存时间 MM-dd HH:mm:ss”只显示在“昨日/上周五”这一行
- 点击 `ⓘ` 可查看缓存来源说明
- 今日实时数据仍保持正常颜色
- 官方接口恢复后，黄色、`ⓘ` 和缓存时间会自动消失

首次运行且没有缓存时，所有缺失的官方数据均显示“暂无数据”，不会显示为 0。官方 Tokens 缓存位于 `~/.codex/codex-quota-monitor/official-usage-cache.json`，只保存每日 Token 数字和成功获取时间，不保存登录令牌。

### 本周和本月

```text
本周：150.1万（官方历史） + 50.1万（今日实时）
本月：350.1万（官方历史） + 50.1万（今日实时）
```

官方当天数据不会再次加入，以免和今日实时数据重复计算。

## 8. 常见问题

### `codex: command not found`

Codex CLI 尚未安装，或者不在终端的 `PATH` 中。先安装或更新 Codex，再运行 `codex --version` 验证。

### 菜单栏显示“找不到 Codex CLI”

`v0.9.0` 起，组件会依次检查 `CODEX_QUOTA_CODEX_PATH`、当前 `PATH`、独立安装目录 `~/.local/bin`、Homebrew 路径，以及新版和旧版 `Codex.app` 内嵌 CLI 路径。升级 Codex 桌面应用后，即使旧的 `/usr/local/bin/codex` 软链接失效，也会自动找到新版 `Contents/Resources/codex-cli/bin/codex`，无需手动重建系统软链接。

如果 Codex 安装在自定义位置，可在启动菜单栏程序前设置：

```bash
export CODEX_QUOTA_CODEX_PATH="/完整路径/codex"
codex-use restart
```

### `codex-use: command not found`

重新执行“安装 `codex-use` 快捷命令”一节，并用 `command -v codex-use` 检查链接。

### marketplace 中找不到插件

```bash
codex plugin marketplace list
codex plugin list
```

确认 marketplace 名称是 `codex-quota-monitor-local`，仓库路径是 `$HOME/Workspace/codex-quota-monitor`。如果未注册，重新运行：

```bash
codex plugin marketplace add "$HOME/Workspace/codex-quota-monitor"
```

如果列表中已有 `codex-quota-monitor-local`，但 ROOT 指向旧目录，执行：

```bash
codex plugin remove codex-quota-monitor@codex-quota-monitor-local
codex plugin marketplace remove codex-quota-monitor-local
codex plugin marketplace add "$HOME/Workspace/codex-quota-monitor"
codex plugin add codex-quota-monitor@codex-quota-monitor-local
```

### 菜单栏没有出现

先运行 `codex-use restart`。如果仍未出现，再执行“强制重建并重启”。

### 显示“读取失败”

先运行 `codex login status`，确认显示 `Logged in using ChatGPT`，然后点击“刷新”。也可以运行终端额度命令查看详细错误。

### 昨日显示“暂无数据”

这表示官方接口没有返回该日期的数据，不代表实际使用量为 0。

### 官方历史数据显示为黄色

官方接口当前不可用，插件正在显示本机上次成功获取的官方数据。点击“昨日/上周五”行后的 `ⓘ` 可查看缓存时间。

### 今日数值与官方数据不同

今日是本机实时口径，官方数据是账户历史口径，两者范围和更新时间不同。周/月统计会明确拆分显示。

### 更新后界面还是旧版

重新安装插件、强制重建菜单栏，然后新建 Codex 任务：

```bash
codex plugin remove codex-quota-monitor@codex-quota-monitor-local
codex plugin add codex-quota-monitor@codex-quota-monitor-local
python3 "$HOME/Workspace/codex-quota-monitor/scripts/launch_menu_bar.py" --stop
python3 "$HOME/Workspace/codex-quota-monitor/scripts/launch_menu_bar.py" --rebuild
```

完全退出并重新打开 Codex 桌面应用，然后新建任务。

### 仍然无法安装或启动

运行下面的诊断命令，并在提交 [GitHub Issue](https://github.com/hsiaowei/codex-quota-monitor/issues) 时附上输出。不要上传登录令牌或其他私密文件。

```bash
sw_vers -productVersion
codex --version
codex login status
python3 --version
xcrun clang --version
codex plugin marketplace list
codex plugin list
command -v codex-use
codex-use status
```

## 9. 卸载

先停止菜单栏：

```bash
codex-use stop
```

移除插件和本地 marketplace：

```bash
codex plugin remove codex-quota-monitor@codex-quota-monitor-local
codex plugin marketplace remove codex-quota-monitor-local
```

移除快捷命令：

```bash
readlink /usr/local/bin/codex-use
```

只有输出确实是 `$HOME/Workspace/codex-quota-monitor/scripts/codex-use.sh` 时，才执行：

```bash
sudo unlink /usr/local/bin/codex-use
```

如果安装在 `$HOME/.local/bin`，请改为检查并移除 `$HOME/.local/bin/codex-use`。

这些命令不会删除 `$HOME/Workspace/codex-quota-monitor` 源码目录，也不会删除 `~/.codex/codex-quota-monitor/official-usage-cache.json`。如需删除，可在 Finder 中确认路径后手动移到废纸篓。

## 10. 命令速查

| 操作 | 命令 |
|---|---|
| 注册 marketplace | `codex plugin marketplace add "$HOME/Workspace/codex-quota-monitor"` |
| 安装插件 | `codex plugin add codex-quota-monitor@codex-quota-monitor-local` |
| 启动菜单栏 | `codex-use start` |
| 停止菜单栏 | `codex-use stop` |
| 重启菜单栏 | `codex-use restart` |
| 查看状态 | `codex-use status` |
| 查看版本 | `codex-use version` |
| 查看额度 | `python3 "$HOME/Workspace/codex-quota-monitor/scripts/codex_quota.py"` |
| 更新源码 | `git -C "$HOME/Workspace/codex-quota-monitor" pull --ff-only` |
| 重新安装 | 先 `codex plugin remove codex-quota-monitor@codex-quota-monitor-local`，再运行安装命令 |

注意：`codex-use stop` 会关闭所有名称为 `CodexQuotaMenu` 的进程，通常只会有一个实例。
