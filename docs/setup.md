# 安装与排查

[返回首页](../README.md) · [能力边界](scope.md) · [Codex Hooks 文档](https://developers.openai.com/codex/hooks/) · [Codex Skills 文档](https://developers.openai.com/codex/skills/)

## 接入协作方法

在空的测试项目根目录运行以下命令。已有同名目录时先比较内容，保留现有文件。

```sh
git clone https://github.com/longisphotoing-max/codex-understand.git "$HOME/.codex/understand-public" &&
mkdir -p .agents/skills &&
test ! -e .agents/skills/understand &&
cp -R "$HOME/.codex/understand-public/skills/understand" .agents/skills/
```

将[项目约定](../AGENTS.md)合并进测试项目根目录的 `AGENTS.md`。把里面的 `skills/understand/SKILL.md` 改成 `.agents/skills/understand/SKILL.md`。

重新打开项目，在新会话中显式点名 `$understand`。检查是否读到了 Skill 正文。只使用这一层时，首轮只读由模型遵守。

## 启用 Hook

只在隔离的交互环境中试用，避免影响自动化和其他审批流程。

1. 在克隆的仓库目录运行首页的离线测试。确认 `python3` 版本至少为 3.10。
2. 查看 [hooks.example.json](../hooks.example.json) 和[入口脚本](../hooks/gate.py)。换了安装位置时，同步调整四条命令。
3. 在受信任的测试项目中使用 `.codex/hooks.json`。需要用户级配置时改用 `$CODEX_HOME/hooks.json`，默认是 `~/.codex/hooks.json`。只选一处，以免重复运行。文件不存在时可以复制示例，已有配置时先备份，只追加对应事件的处理器。
4. 在 Codex CLI 中打开 `/hooks`，逐条检查来源和命令，确认可信后再启用。新配置可能已列出但仍标为 `untrusted`。修改配置后重新检查。

## 用新会话验收

1. 提出修改测试文档的请求。核对第一轮只有读取和方案。若写入已发生，停用并排查事件注册。
2. 追问原因。确认没有登记，文档仍保持原样。
3. 明确只批准修改测试文档。确认主模型按提示填写实际范围和停点，完成登记后才修改。再检查文件差异。
4. 触发宿主中断，检查旧登记无法继续使用。另开会话确认状态隔离。

### 常见问题

| 现象 | 优先检查 |
| --- | --- |
| 助手直接写入 | 查看 `/hooks` 的信任状态、PreToolUse 是否触发，以及脚本有没有报错。 |
| 助手一直提示只读 | 检查 Skill 的相对路径、上一轮方案末行、Stop 事件与本轮登记提示。 |
| 正常查询也被拒绝 | 示例只识别有限的简单命令。首轮可用 `cat README.md`，而 `git status`、`sed -n`、带波浪号的路径可能被拒绝。 |
| 中断后远端仍在执行 | 检查原服务的任务状态。需要实际取消时使用该服务提供的控制入口。 |

## 事件契约

脚本通过标准输入接收 JSON。需要稳定的 `session_id`、`turn_id`、`cwd` 和 `hook_event_name`，登记命令还需要同一会话的 `CODEX_THREAD_ID`。只支持单主会话，不接管子代理。

| 事件 | 输入 | 行为 |
| --- | --- | --- |
| UserPromptSubmit | prompt | 注入提醒。已展示方案后，给新一轮生成一次性登记命令。 |
| PreToolUse | tool_name、tool_input | 锁定时只允许少量读取形式及当轮登记。未知工具拒绝。 |
| Stop | last_assistant_message | 检查以「等你确认后执行。」结尾的方案，保存方案摘要，结束本轮登记机会。 |
| Interrupt | session_id | 清空本会话放行状态。下一轮重新核对。 |

Stop 是助手结束回复的事件。用户要求停工时，模型要另行联系实际执行端，核对本地进程、排队请求和远端在途工作。Interrupt 本身不能撤回已提交的动作。

## 数据与边界

状态保存在 `~/.codex/understand-state`，文件名由会话标识计算。含工作目录、轮次、方案摘要、授权范围和停点。当前提示原文会暂存到 Stop 或 Interrupt，异常退出可能留下原文。不要提交或共享这个目录。

模型能看到登记命令，所以登记不能独立证明本人同意。程序只对送达的事件生效。未经过 Hook 的服务、同账号文件操作、已启动的进程和批准后的命令都需要额外权限控制。读命令列表也不保证文件可公开。

移除时先结束测试会话，只撤下追加的处理器和测试项目中的引用，再按自己的留存要求处理状态目录。保留其他配置。重新打开会话检查原流程。
