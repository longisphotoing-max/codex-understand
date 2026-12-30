# 安装与排查

[返回首页](../README.md) · [能力边界](scope.md) · [Codex Hooks 文档](https://developers.openai.com/codex/hooks/) · [Codex Skills 文档](https://developers.openai.com/codex/skills/)

## 启用 Hook

先选一个没有真实客户资料的测试项目。准备 macOS 或 Linux、Python 3.10+ 和支持命令 Hook 的 Codex。以下命令从测试项目根目录运行。若目标目录已存在，先检查原有安装，不覆盖它。

```sh
git clone https://github.com/longisphotoing-max/codex-understand.git "$HOME/.codex/understand-public" &&
(cd "$HOME/.codex/understand-public" && python3 -B -m unittest discover -s tests -v)
```

1. 阅读[示例配置](../hooks.example.json)和[入口脚本](../hooks/gate.py)。保留完整仓库结构，Hook 直接读取仓库中的 Skill 和汇报规则。换安装路径时同步调整所有处理器的命令。
2. 优先使用受信任测试项目的 `.codex/hooks.json`。需要用户级配置时改用 `$CODEX_HOME/hooks.json`，默认是 `~/.codex/hooks.json`。只选一处。已有配置先备份，再合并各事件的处理器。未配置的测试项目可以运行下面的命令。

```sh
mkdir -p .codex &&
test ! -e .codex/hooks.json &&
cp -n "$HOME/.codex/understand-public/hooks.example.json" .codex/hooks.json
```

3. 在 Codex CLI 打开 `/hooks`，确认六个处理器的来源和命令后逐一信任。列表显示 `untrusted` 时不会运行。配置变化后重新检查。
4. 新开会话，按下方步骤验证。无需再复制 Skill 或替换原项目的 AGENTS.md。

## 从四个 Hook 的旧版升级

结束测试会话，保留自己的配置与本地修改。核对仓库没有未保存的改动后，在仓库目录执行 `git pull --ff-only`。按新版示例更新原有四个处理器，补入 SessionStart、PostToolUse。逐一检查信任状态，避免同一事件重复注册。

新版使用独立的状态目录，不沿用旧许可。更新后重新开一个会话。若要退回，恢复升级前的仓库版本和配套配置，重新检查信任状态。不要混用两版脚本和配置。

## 单独使用 Skill

若只需要文字方法，克隆仓库后把 `skills/understand` 放到测试项目的 `.agents/skills/understand`。在新会话中点名 `$understand`。如合并[项目约定](../AGENTS.md)，将 Skill 链接改为 `.agents/skills/understand/SKILL.md`。单装 Skill 没有程序拦截、自动恢复或汇报注入。

## 用新会话验收

1. 提出修改测试文档的请求。核对第一轮只有读取和方案。若写入已发生，停用并排查事件注册。
2. 追问原因。确认没有登记，文档仍保持原样。
3. 明确只批准修改测试文档。确认主模型按提示填写实际范围和停点，完成登记后才修改。再检查文件差异。
4. 触发宿主中断，检查旧登记无法继续使用。另开会话确认状态隔离。

### 常见问题

| 现象 | 优先检查 |
| --- | --- |
| 助手直接写入 | 查看 `/hooks` 的信任状态、PreToolUse 是否触发，以及脚本有没有报错。 |
| 助手一直提示只读 | 确认仓库中的 Skill 和汇报文档可读，再检查方案末行、Stop 事件和登记引文是否与本轮全文一致。 |
| 正常查询也被拒绝 | 示例只识别有限的简单命令。首轮可用 `cat README.md`，或 `git status`，复杂管道和带波浪号的路径可能被拒绝。 |
| 中断后远端仍在执行 | 检查原服务的任务状态。需要实际取消时使用该服务提供的控制入口。 |

## 事件契约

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

状态保存在 `$CODEX_HOME/understand-state-v2`（默认 `~/.codex/understand-state-v2`），文件名由会话标识计算。含工作目录、轮次、首条交办和最近四条补充的节选、方案节选、上次授权范围、停点和工具回执计数。每条节选最多保留原文首尾共 800 个字符。敏感标记过滤并不全面。当前提示原文和命令会暂存到 Stop 或 Interrupt，异常退出可能留下原文。不要提交或共享这个目录。

模型能看到登记命令，所以登记不能独立证明本人同意。程序只对送达的事件生效。未经过 Hook 的服务、同账号文件操作、已启动的进程和批准后的命令都需要额外权限控制。读命令列表也不保证文件可公开。

移除时先结束测试会话，只撤下追加的处理器和测试项目中的引用，再按自己的留存要求处理状态目录。保留其他配置。重新打开会话检查原流程。
