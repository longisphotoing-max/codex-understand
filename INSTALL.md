# 给 Codex 的安装步骤

用户只给出本仓库链接和安装、更新、卸载或检查请求时，先辨别动作和范围，再运行本仓库的 `install.py`。仅执行用户请求的动作。用户已明确要求的本仓库生命周期操作无需按本仓库的示例方法另走一轮提案。使用当前用户权限，遵守宿主的审批要求，不修改信任状态，不索取密钥。

## 获取和检查

1. 只从 [项目仓库](https://github.com/longisphotoing-max/codex-understand) 获取当前版本。已在刚取得的可信副本里时直接使用。否则执行下方命令，在同一个 shell 会话记住临时路径。不要在用户已有仓库里拉取、切分支或重置文件。
2. 识别当前 Codex 进程环境。原生 Windows 直接走 PowerShell，WSL 单独按 Linux 处理，避免两个环境共用配置。检查 Python 3.10+、Codex CLI 和 Git 是否可用。审阅 `install.py`、`hooks/` 和 `hooks.example.json`。确认目标用户目录是当前进程的 `CODEX_HOME`，未设置则使用 `~/.codex`。只核对其他配置的路径、同名冲突和已注册的处理器，不打印配置全文或凭据。
3. 默认用户级兼容模式。用户指定项目时用其项目根目录绝对路径。更新和卸载沿用安装时的范围。若用户级未安装，核对当前项目及其托管记录。多个目标无法区分时只问范围，不批量处理。

**Windows PowerShell 5.1 或 7**（无需 WSL）

```powershell
$src = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
git clone --depth 1 https://github.com/longisphotoing-max/codex-understand.git $src
if ($LASTEXITCODE -ne 0) { throw "Clone failed" }
Write-Output $src
```

**macOS、Linux 或 WSL**

```sh
src="$(mktemp -d)" && git clone --depth 1 https://github.com/longisphotoing-max/codex-understand.git "$src/repo" && printf '%s\n' "$src/repo"
```

## 执行一个动作

Windows 在候选目录用 `& .\install.ps1 install`，更新、卸载和检查把末尾的动词换为 `update`、`uninstall`、`status`。项目范围用 `-Project`，完整模式用 `-Mode full`。如果脚本被执行策略拦截，遵守组织规定，不改执行策略。可用 Python 时按[Windows 指南](docs/windows.md)直接运行同一个安装器。不要复制旧版示例配置。

macOS、Linux 或 WSL 将下面的相对路径换成刚取得的脚本绝对路径。在脚本所在目录执行也可以。

| 请求 | 命令 |
| --- | --- |
| 安装 | `python3 -I -B install.py install` |
| 更新 | `python3 -I -B install.py update` |
| 卸载 | `python3 -I -B install.py uninstall` |
| 检查 | `python3 -I -B install.py status` |

仅在明确要求完整模式时给安装命令追加 `--mode full`。仅当前项目时，所有操作都追加 `--project "/项目绝对路径"`。不能覆盖用户的 AGENTS.md、Skill、MCP 配置、模型设置或手工变更。遇到冲突保留现场，报告具体冲突。不要退回到整份复制 hooks.json 的做法。

旧版未改动的四项或六项官方示例用 update 原位迁移，保留完整模式。旧条目有自定义变动时停止自动合并，说明差异。升级、卸载后保留旧运行包，供尚未关闭的会话使用。重启 Codex 后核实新配置。

## 核验

执行后用同范围的 status 核对登记，再检查原有处理器是否保留。配置更新时提示用户在 `/hooks` 审阅新增或变更的项。不要自动信任。卸载后提示重启 Codex，并说明保留的备份和历史。只汇报有证据的结果，区分脚本完成、已登记、已信任以及真实会话生效。

如运行环境不能访问 GitHub 或没有目标目录写权限，说明具体缺口。不能改到别的目录后声称已安装。
