# Watchdog · 智能体督办

**让 Codex 在阶段结束后继续推进，省去一次次手动输入“继续”。**

[English](README.md) · [操作指南](skills/agent-watchdog/references/operations.md) · [安全说明](SECURITY.md) · [MIT 许可证](LICENSE)

Watchdog 监听本地 Codex 工作会话。每轮结束后，独立的只读判断会话对照目标、最近指令和验收证据，决定是否提醒继续、等待人工处理或结束督办。

当前为首个公开测试候选版本 `0.1.0-beta.1`。需要 Python 3.10 及以上版本，仅使用标准库。支持 POSIX 前台和 macOS 登录后台。实际督办还依赖兼容的本地 Codex CLI、daemon 和 JSONL 历史。暂不支持 Windows 和纯云端会话。本项目独立维护。

![离线演示中，工作会话恢复一次，并在验收报告就绪后结束](docs/demo.gif)

## 先看离线演示

解压后在仓库根目录执行。演示用临时数据模拟判断和投递，无需账号，不消耗模型额度。

```sh
python3 -B tools/demo.py
```

你会看到工作会话执行中、模拟催办一次、缺少报告时等待、收到合格证据后结束四个阶段。配置了报告时，即使执行者和判断会话都声称工作完成，程序仍会核对报告。

## 安装到一个项目

```sh
python3 -B tools/skill.py install /你的项目目录
```

工具创建指向本地技能的软链接，不覆盖同名技能，也不会启动督办。保留本仓库目录，避免将本机软链接提交给团队。在目标项目开启新会话后，可直接说：

> 用 $agent-watchdog 督办指定会话，目标是回归测试全部通过，禁止发布。启动前向我确认目标、只读判断会话和预算。最多催办 3 次，运行 1 小时，工作与判断合计最多 200 万 Token。

## 直接使用命令行

在仓库根目录执行。先用 `codex app-server daemon version` 核对服务状态。经授权后在空目录用 `codex -s read-only -a never` 建立独立判断会话，让它只回复 WAIT。核对权限并取得两个不同的本地会话 UUID。完整步骤见[操作指南](skills/agent-watchdog/references/operations.md)。

```sh
W=skills/agent-watchdog/scripts/watch.py
TARGET='工作会话 UUID'
JUDGE='只读判断会话 UUID'
python3 -B "$W" init "$TARGET" --judge "$JUDGE" --goal '回归全部通过，禁止发布' \
  --max-nudges 3 --max-seconds 3600 --max-tokens 2000000
python3 -B "$W" preview "$TARGET"
python3 -B "$W" run "$TARGET"
```

macOS 用户可用 install 代替 run 启动后台督办。前后台不要并行运行同一目标。每 2 秒检查新增历史，默认每 10 分钟复查。投递状态不明时需人工核对。可选 Git 提交与 [JSON 报告](examples/checks.json) 验收。

**默认预算较大**，每个目标 10 亿 Token、24 小时、20 次催办。建议首次采用上例的小预算。到限后停止后续催办，已启动的工作仍可继续。预览可能单独消耗模型额度，预算无法保证实际账单上限。判断会话会留存近期消息及摘要，避免使用包含秘密的会话。

## 暂停、查看和卸载

```sh
python3 -B "$W" pause "$TARGET"
python3 -B "$W" report "$TARGET"
python3 -B "$W" stop "$TARGET"
python3 -B "$W" status "$TARGET"
```

确认每个目标的 active 均为 false 后，执行 `python3 -B tools/skill.py uninstall /你的项目目录`。卸载只移除本工具创建的链接。停止不会撤回队列消息，私有记录保留在 `~/.agent-watchdog/`。

[架构说明](docs/architecture.md) · [贡献指南](CONTRIBUTING.md) · [版本记录](CHANGELOG.md)
