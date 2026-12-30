# 安装与排查

[返回首页](../README.md) · [能力边界](scope.md) · [Codex Hooks 文档](https://developers.openai.com/codex/hooks/) · [Codex Skills 文档](https://developers.openai.com/codex/skills/)

## 启用 Hook

推荐先读[一句话安装](../README.md#一句话安装)。需要自己执行时，请使用[安装器](../INSTALL.md)。安装器只使用 Python 标准库，适用于 Windows 原生、macOS 和 Linux。Windows 用户先读 [PowerShell 指南](windows.md)，下表为 macOS、Linux 和 WSL 命令。变更前先结束相关任务，避免已打开的会话继续使用旧配置。

| 安装方式 | 命令 | 作用 |
| --- | --- | --- |
| 兼容，默认 | `python3 -I -B install.py install` | 用户级注册四个事件，提供提示，不阻止工具或退回回复 |
| 完整 | `python3 -I -B install.py install --mode full` | 用户级注册六个事件，增加工具限制、批准登记和方案检查 |
| 项目 | `python3 -I -B install.py install --project "$PWD"` | 仅在指定的受信任项目启用，默认兼容，可加 `--mode full` |

项目参数要指向你实际工作的目录。如果正在安装器目录，换成目标项目绝对路径。项目级 hooks.json 可能由 Git 跟踪，命令含本机绝对路径，不要直接提交给团队。避免在同一项目叠加两种范围。

### 更新、卸载与备份

从最新仓库副本执行 `install.py update`、`install.py uninstall` 或 `install.py status`，项目级沿用原来的 `--project`。更新沿用原模式，切换模式要先卸载。旧版官方四项和六项完整示例可用 update 迁移，保留严格检查。自定义旧版命令需先核对，安装器只自动接管可完整匹配的示例。

安装器在用户目录的 `codex-understand-managed/` 下分范围保存运行包、安装清单和写入前的 hooks.json 备份。备份可能包含私人设置，请勿分享。安装器不改 config.toml。卸载解除注册，保留备份、旧包、状态和宿主自行保存的信任记录，避免已打开的会话找不到脚本。退出并重启 Codex 后核实结果。

配置目录优先使用 `CODEX_HOME`。未指定时 Windows 默认 `%USERPROFILE%\.codex`，macOS 和 Linux 默认 `~/.codex`。不要将项目级配置跨系统直接复制。

首次启用或更新后，在 CLI 的 `/hooks` 中检查来源并信任需要的项。若出现问题，先核对来源、版本与信任状态。不要把备份整份覆盖到有后续修改的新配置上。

## 单独使用 Skill

若只需要文字方法，克隆仓库后把 `skills/understand` 放到测试项目的 `.agents/skills/understand`。在新会话中点名 `$understand`。如合并[项目约定](../AGENTS.md)，将 Skill 链接改为 `.agents/skills/understand/SKILL.md`。单装 Skill 没有程序拦截、自动恢复或汇报注入。

## 用新会话验收

1. 提出修改测试文档的请求。核对第一轮只有读取和方案。若写入已发生，停用并排查事件注册。
2. 追问原因。确认没有登记，文档仍保持原样。
3. 明确只批准修改测试文档，检查实际文件差异。完整模式另查登记是否发生在写入之前。
4. 触发宿主中断，检查旧登记无法继续使用。另开会话确认状态隔离。

### 常见问题

| 现象 | 优先检查 |
| --- | --- |
| 助手直接写入 | 兼容模式不会拦截工具。完整模式检查 `/hooks` 信任状态、PreToolUse 触发记录与脚本错误。 |
| 助手一直提示只读 | 确认仓库中的 Skill 和汇报文档可读，再检查方案末行、Stop 事件和登记引文是否与本轮全文一致。 |
| 正常查询也被拒绝 | 示例只识别有限的简单命令。首轮可用 `cat README.md`，或 `git status`，复杂管道和带波浪号的路径可能被拒绝。 |
| 中断后远端仍在执行 | 检查原服务的任务状态。需要实际取消时使用该服务提供的控制入口。 |

## 事件契约

兼容模式仅使用 UserPromptSubmit、SessionStart、Stop 和 Interrupt。Stop 只记录方案，不退回回复。下表的工具拦截和登记仅限完整模式。

脚本通过标准输入接收 JSON。需要稳定的 `session_id`、`turn_id`、`cwd` 和 `hook_event_name`。SessionStart 使用 source 区分恢复和压缩。只支持单主会话，不接管子代理。

| 事件 | 输入 | 行为 |
| --- | --- | --- |
| UserPromptSubmit | prompt | 注入方法、汇报规则与目标回看。独立停控走单独路径。已展示方案后，给新一轮生成一次性登记命令。 |
| SessionStart | source | 恢复或压缩后补充上下文，恢复时废止上次授权。 |
| PostToolUse | turn_id | 累计工具回执数，不记录返回正文。 |
| PreToolUse | tool_name、tool_input | 锁定时只允许少量读取形式及当轮登记。未知工具拒绝。 |
| Stop | last_assistant_message | 检查以「等你确认后执行。」结尾的方案，保存方案摘要，结束本轮登记机会。 |
| Interrupt | session_id | 清空本会话放行状态。下一轮重新核对。 |

Stop 是助手结束回复的事件。用户要求停工时，模型要另行联系实际执行端，核对本地进程、排队请求和远端在途工作。Interrupt 本身不能撤回已提交的动作。

## 数据与边界

兼容模式的状态保存在 `$CODEX_HOME/understand-compat-state`，完整模式保存在 `$CODEX_HOME/understand-state-v2`（未设置 `CODEX_HOME` 时使用 `~/.codex`），文件名由会话标识计算。含工作目录、轮次、首条交办和最近四条补充的节选、方案节选、上次授权范围、停点和工具回执计数。每条节选最多保留原文首尾共 800 个字符。敏感标记过滤并不全面。当前提示原文和命令会暂存到 Stop 或 Interrupt，异常退出可能留下原文。不要提交或共享这个目录。

模型能看到登记命令，所以登记不能独立证明本人同意。程序只对送达的事件生效。未经过 Hook 的服务、同账号文件操作、已启动的进程和批准后的命令都需要额外权限控制。读命令列表也不保证文件可公开。

移除时先结束测试会话，用同范围的 uninstall 命令解除注册。按自己的留存要求处理状态目录。重新打开会话检查原流程。
