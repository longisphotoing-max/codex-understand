# Windows 原生安装

[返回首页](../README.md) · [安装器说明](../INSTALL.md) · [兼容模式与完整模式](scope.md)

把以下任意一句发给 Windows 中的 Codex。无需装 WSL、编辑 JSON 或改变系统执行策略。

```text
帮我安装 https://github.com/longisphotoing-max/codex-understand，保留我原来的配置。
帮我更新 https://github.com/longisphotoing-max/codex-understand
帮我卸载 https://github.com/longisphotoing-max/codex-understand
```

安装完成后，在同一个环境的 Codex CLI 中打开 `/hooks`，核对来源和命令，再信任需要的处理器。默认兼容模式有四项，完整模式有六项。重开会话验证。升级可能需要重新信任。

## 前提与手动操作

需要 Git、Codex CLI、Python 3.10 或更新版本，以及 Windows PowerShell 5.1 或 PowerShell 7。若电脑只有桌面应用，先在 PowerShell 核对 `codex --version`。命令不可用时需先配置 CLI。

从最新的仓库副本打开 PowerShell，每次只运行需要的一行。

```powershell
& .\install.ps1 install
& .\install.ps1 status
& .\install.ps1 update
& .\install.ps1 uninstall
```

- 默认按当前用户安装。只给当前项目安装时，使用 `& .\install.ps1 install -Project 'D:\我的项目'`，后续操作带相同的项目路径。
- 完整模式使用 `& .\install.ps1 install -Mode full`。完整模式的执行登记使用 PowerShell 单引号 here-string。不要把 Bash 的登记命令粘贴到 PowerShell。
- 入口按顺序检查 `python`、`py -3`、`python3`。如果设备限制 PowerShell 脚本，在组织允许时可直接执行 `py -3 -I -B -X utf8 .\install.py install`。使用 Python 入口时参数写作 `--project` 和 `--mode`。
- 在 WSL 中运行的 Codex 使用 Linux 安装流程。请在平时运行 Codex 的环境里安装，避免两边共用同一份 hooks.json。

## 看不到效果时

| 现象 | 怎么核对 |
| --- | --- |
| 安装成功但没有提示 | 核对当前环境的 `CODEX_HOME` 和 `/hooks` 信任状态。未设目录时使用 `%USERPROFILE%\.codex` |
| Windows 只打开应用商店 | 检查 Python 启动器和应用执行别名，确认找到的解释器能运行代码 |
| 出现路径错误 | 支持中文和空格。含百分号、感叹号的运行路径会被拒绝，以免被命令解释器展开 |
| 更新后仍显示旧命令 | 结束旧会话，重启 Codex，检查新的处理器是否已信任 |
| 报文件占用或冲突 | 暂停其他配置编辑，在原目录检查登记与备份，不要删除整份配置 |

安装器生成当前电脑专用的绝对路径和 `commandWindows`，原有其他处理器保留。不要把生成的用户配置、安装清单或备份提交到仓库。详见 [Codex Hooks 文档](https://developers.openai.com/codex/hooks/)。
