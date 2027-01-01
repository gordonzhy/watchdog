# Watchdog · 智能体督办

Watchdog 是一个 Codex 技能。它按你的验收标准检查任务进度，发现会话中途停下且仍有授权范围内的工作时，提醒智能体继续。

[English](README.md) · [纯提示词技能](skills/agent-watchdog/SKILL.md) · [隐私与安全](SECURITY.md) · [MIT](LICENSE)

## 安装 Watchdog

在目标项目里打开 Codex，复制下面这段话发送即可。

```text
请从 https://github.com/gordonzhy/watchdog 安装 Watchdog 纯提示词版。只把仓库 skills/agent-watchdog/ 下的 SKILL.md 和 LICENSE 复制到当前项目的 .agents/skills/agent-watchdog/。不要运行仓库脚本或覆盖已有技能。核对文件后告诉我如何调用。
```

## 使用 Watchdog

在目标项目的新会话里说：

> 用 $agent-watchdog 盯住会话〈ID〉。验收目标是回归测试全部通过。如果它中途停下且还有授权范围内的工作，提醒它继续。先向我确认预算。

智能体需要具备读取其他会话、发送消息和等待的能力。缺少能力时，它会说明限制。只装提示词版无需 Python。

## 需要离开电脑后继续督办？

把下面的〈ID〉替换为工作会话 ID，再发给 Codex。

```text
请从 https://github.com/gordonzhy/watchdog 为当前项目安装 Watchdog 完整版，保留已有配置。检查后台运行条件，用会话〈ID〉作为工作会话。任务结束一轮时检查，另每 10 分钟复查。先向我确认目标、只读判断会话和最大预算，确认后再启动。启动后验证实际运行状态。全部操作由你完成，不要让我输命令。
```

| 能力 | 纯提示词版 | 后台版 |
| --- | --- | --- |
| 按目标自主推进 | 支持 | 支持 |
| 监督另一个会话 | 取决于宿主工具和会话是否仍在运行 | 本地 Codex |
| 监督会话退出后仍能催办 | 不支持 | 支持，机器需保持唤醒 |
| 预算与去重 | 依赖宿主可见数据 | 持久记录、预警、按轮次去重 |
| 运行条件 | 能读取提示词的智能体 | Python 3.10+、本地 Codex CLI 与兼容的会话记录 |

后台版由智能体代为操作。macOS 支持登录后台，其他 POSIX 环境可前台运行。后台判断会话会留存近期消息与摘要。首次建议限制为 **1 小时、200 万 Token、3 次催办**。默认上限为 24 小时、10 亿 Token、20 次。到限后停止新催办，已在执行的工作仍可能继续。预算不保证实际账单上限。

## 日常管理也只需要说话

- **查看**　“看看 Watchdog 正在盯哪些任务，各还剩多少预算。”
- **暂停**　“暂停这个任务的督办，保留进度。”
- **恢复**　“核对剩余预算，等我确认后恢复督办。”
- **停止**　“停止督办，核实已经停下，不要中断工作会话。”
- **卸载**　“先停止本项目的督办，再移除 Watchdog 技能，保留我的记录和其他技能。”

[后台演示](docs/demo.gif) · [操作细节](skills/agent-watchdog/references/operations.md) · [架构](docs/architecture.md) · [贡献指南](CONTRIBUTING.md)
