# Codex Understand

**让 Codex 先讲清方案，等你确认，再按约定的范围动手。**

[一句话安装](#一句话安装) · [协作流程](#一次交办怎样走完) · [能力边界](docs/scope.md) · [安装与排查](docs/setup.md) · [MIT 许可](LICENSE)

## 一句话安装

Windows 原生、macOS、Linux 和 WSL 都用同一句话。Windows 无需安装 WSL 或手改 hooks.json。

把下面这句话发给 Codex。请在你平时使用的项目里发起，无需先克隆仓库。

```text
帮我安装 https://github.com/longisphotoing-max/codex-understand，保留我原来的配置。
```

默认安装**兼容模式**。它提供方案、上下文回看和汇报提示，不接管工具审批。首次启用或配置变化后，请在 Codex CLI 的 `/hooks` 中审阅并信任新增项，再打开新会话。

### 更新、卸载和检查

每次只复制需要的一行。

```text
帮我更新 https://github.com/longisphotoing-max/codex-understand
```

```text
帮我卸载 https://github.com/longisphotoing-max/codex-understand
```

```text
帮我检查 https://github.com/longisphotoing-max/codex-understand
```

[Windows 安装与排查](docs/windows.md) · [给 Codex 的安装步骤](INSTALL.md) · [选择完整或项目模式](docs/setup.md) · [兼容性验证](docs/verification.md)

## 试试这样交办

> **你**　把这篇文章压到 800 字，发到网站上。
>
> **Codex**　我会保留采访原话和数据来源，合并两段重复的背景介绍。确认后改稿，核对字数和引用，再发布。
>
> **你**　先只给我看改稿。
>
> **Codex**　这是改稿。正文 782 字，采访原话和出处都保留了。还没有发布。

这段虚构对话里，你的第二句话改变了交付范围。即使第一句提到了发布，助手也应该停在交稿这一步。

## 快速开始

| 你想做什么 | 从这里开始 |
| --- | --- |
| 看懂整套方法 | 阅读 [Understand V5](skills/understand/SKILL.md)，从确认规则开始 |
| 在一个项目里试用 | [仅在当前项目启用](docs/setup.md#启用-hook) |
| 让程序拦住首轮写入 | 检查[工具权限与登记范围](docs/scope.md#一次批准能做什么) |
| 判断是否适合自己的工作流 | 查看[公开版保留了什么、还需要什么](docs/scope.md) |

**完整安装只需一份仓库。** 启用 Hook 后，普通交办会自动加载 Understand 全文和汇报规则。只想试读方法，也可以[单独使用 Skill](docs/setup.md#单独使用-skill)。适用于 Windows、macOS 和 Linux 上的单主会话，建议先用测试项目。

## 一次交办怎样走完

```mermaid
flowchart TD
    A[收到消息] --> B{用户在做什么}
    B -->|提问| C[查证后直接答]
    B -->|交办| D[提炼目标和停点]
    D --> E[查原件，必要时咨询]
    E --> F[展示方案，结束本轮]
    F --> G{下一轮用户的意思}
    G -->|插问| H[回答问题，保留方案]
    H --> G
    G -->|纠正| D
    G -->|明确批准全部或部分| I[只执行获准部分]
    I --> J[从实际入口核对成果]
    J --> K[交付结果和未核实项]
    B -->|停止或暂停| L[冻结相关动作，由宿主处理并复查]
    I -.->|中途叫停| L
```

## 谁负责什么

| 层次 | 负责的事 | 从哪里读 |
| --- | --- | --- |
| 协作约定 | 何时读方法、何时停手 | [AGENTS.md](AGENTS.md) |
| Understand | 根据上下文判断意图、证据和批准范围 | [Skill 正文](skills/understand/SKILL.md) |
| Hook | 回看目标，完整模式另检查方案、轮次和调用 | [事件入口](hooks/gate.py) · [方案检查](hooks/first_plan.py) |
| 宿主 | 提供身份、沙箱、进程控制和外部操作回执 | [接入条件](docs/setup.md) |

## 同一个方案，五种回复

沿用上面的编辑任务，看看一句话怎样改变下一步。

| 你回复 | 助手接下来该做什么 |
| --- | --- |
| 为什么删第三段？ | 解释理由，保持只读。 |
| 方向可以，数据别删。 | 更新方案，保留数据，等明确批准。 |
| 只改稿，不发。 | 给出改稿，停在发布前。 |
| 别重试了。 | 停止重试，保留已发出的那次请求。 |
| 停止发布。 | 核对发布有没有发出。能取消就定向取消并复查，结果未知就查原请求。 |

这也是程序和模型的分工。程序知道方案有没有展示、回复是否来自另一轮。模型要看懂「方向可以」后面的限定。把「可以」写成自动放行的关键词，会让第二种回复变得危险。

完整模式下，程序按登记的补丁路径和一次性命令逐项检查。新消息到来时收回旧许可，保留目标和方案供核对。是否应该批准、命令实际上会影响什么，仍需模型和执行环境判断。

[查看汇报方式](docs/reporting.md) · [了解会话恢复和停止范围](docs/scope.md)

## 跨平台验证

[GitHub Actions](https://github.com/longisphotoing-max/codex-understand/actions/workflows/checks.yml) 在 Windows、macOS 和 Linux 上检查安装、更新、卸载与 Hook 行为。测试无需登录或提供 API 密钥。

Windows 可以把下方命令中的 `python3` 换成 `py -3` 或 `python`。

使用 Python 3.10 或更新版本，在仓库根目录运行。测试使用标准库和临时目录，安装测试需要 Codex CLI。

```sh
python3 -B -m unittest discover -s tests -v
```

测试模拟 Hook 事件。要确认自己的 Codex 已加载方法并执行拦截，请继续做[会话验证](docs/setup.md#用新会话验收)。

[查看隔离环境下的六轮实测](docs/verification.md)

## 许可

采用 [MIT License](LICENSE)。允许使用、修改、商用和再分发。复制或分发软件及其实质性部分时，请保留版权及许可声明。
