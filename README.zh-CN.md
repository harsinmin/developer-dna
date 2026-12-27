# Developer DNA

[English](README.md) | 简体中文

**你的经验，不应该随着你的下线而停止工作。**

Developer DNA 是一个本地优先、面向所有开发者的开源工程记忆项目。长期目标是可持续学习的开发者数字孪生体：在不同项目、模型和技术栈中积累可验证的个人工程经验，逐渐辅助编程、排查故障、技术支持和授权范围内的值守工作。

当前版本 v0.6.1a1 支持模型生成候选决策、人工核对、按仓库检索经验和只读 MCP。C 函数分析为可选安装。默认离线运行，尚未接入生产运维。[查看配置与完整流程](docs/AGENTS_V03.md)。

安装扩展可运行 `python -m pip install -e ".[mcp,c]"`。运行 `dna semantic --repo .` 预览证据，指定模型及服务地址后才发送。模型草稿须核对再保存。先确认提交归属，再保存决策，才能通过 `dna overview --repo .` 和 `dna recall --repo . --query 校验` 读取。MCP 客户端可读取匹配的历史经验，请使用可信客户端。

## 第一次试用

安装后先运行 `dna start --demo` 查看 48 条模拟记录，再进入自己的 Git 仓库运行 `dna start --repo .`。默认读取 Git 配置邮箱，生成本地中英文网页。重复运行可增量刷新。无浏览器环境请加 --no-open。无需 API Key。

默认半衰期为 90 天，时间加权只改变趋势展示和检索排序，不会自动修改审核结论。草稿一致数只比较已附加到决策中的候选文本与最终选择。报告含仓库名、提交标识和时间，请勿公开。[完整试用说明](docs/TRIAL.md)

## 运行

需要 Python 3.10+ 和 Git 2.31+。

```bash
python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e .

# 可重复 --author 添加已经获得授权的 Git 作者邮箱别名
dna init --author you@example.com
dna learn --repo /path/to/repository
dna profile
dna inspect developer:test-cochange
dna review developer:test-cochange approve
dna export --format agents-md
dna benchmark
```

如果希望先体验完全虚构的测试项目，不需要提供任何私人仓库：

```bash
python examples/demo.py
```

## 历史回放与只读支持

在已学习的仓库运行 `dna replay --repo .`，按作者时间切分样本，比较固定基线、单仓库和跨项目三组行为预测。加 --confirmed-only 可限制来源。运行 `dna support --repo . --issue "网关超时 504"` 可查看排查建议与已确认的历史案例。MCP 工具 dna_support 提供相同功能。升级提示仅供人工判断，不会实际发送通知或执行修复。[方法与限制](docs/REPLAY_SUPPORT.md)

## 工程决策记忆

在已学习的仓库中运行 `dna decision draft --repo .` 查看证据。通过 save 记录情境、约束、备选方案、选择、理由、结果与经验。history 查看历史，retire 停用，recall 按情境和约束精确匹配，evaluate 按保存顺序回放首次决策。评估只使用更早保存且提交作者时间更早的样本。

每次保存会完整替换当前版本，旧版本和停用记录仍保存在本地。不要输入密钥。检索与评估可加 --confirmed-only，按保存时的归属快照筛选。结果衡量人工标签的一致性，单个成功样本也可产生预测。详见[操作示例及限制](docs/DECISIONS.md)。

## 跨仓库比较行为规律

先对每个可信本地仓库运行 learn，再执行

```bash
dna patterns --repo ./a --repo ./b --confirmed-only
```

去掉 --confirmed-only 可探索包含 AI 和未确认来源的全部样本。每次会回放所选仓库已学习的提交，包括以前导入的分支。大型仓库可能较慢。结果含提交 ID 和归属标签，不会自动更新画像。

五种候选意图按 Python 源码定义或指标发生变化的提交统计，函数提取还要求 refactor 前缀。单列首次提交、识别到的回滚、Python 解析不完整及 Git 读取失败。混合证据不计入比率。未命中仅表示规则未触发。总体按提交 ID 去重，跨仓库判断只使用所选仓库各自独有的提交。

每仓库至少 5 个有效样本且支持率达到 70% 才算重复出现。至少两个仓库达标且其他样本充分的仓库没有分歧时，严格模式给出个人偏好候选，普通模式只报告跨仓库现象。共同团队规范及不同 ID 的复制提交仍可能影响结果。Wilson 95% 区间基于独立样本假设，相关提交可能违反该假设。趋势按作者时间比较前后两段，同一时间不拆分，每段至少 5 个样本。

## 核对贡献来源

```bash
dna attribution --repo . --ref HEAD
# 完成 init 和 learn 后，仅对已核实的提交执行确认
dna attribution --repo . --ref HEAD --confirm human_corrected
dna profile --confirmed-only --json
dna attribution --repo . --ref HEAD --clear
```

无需数据库即可查看署名线索。作者邮箱匹配、提交者不同、机器人标记、共同作者及助手署名分别展示。支持 DNA-Origin、AI-Assisted-By 和 AI-Generated-By 尾注。声明冲突会被标记，任何尾注都不能自动确认来源。报告隐藏原文和邮箱。

每个已学习的提交 SHA 在同一数据库内共享一个本地标签，重新选择会覆盖旧值。可选 human_authored、human_corrected、ai_assisted、ai_generated、team_convention 和 unknown。团队规范标签用于排除由项目要求驱动的提交。人工纠正按整次提交计算，无法拆出其中由人修改的具体行。

默认统计仍包括邮箱匹配的 AI 提交。在 profile、inspect、review、export 和 benchmark 中统一使用 --confirmed-only，才能仅保留本地确认的原创和人工纠正。该视图独立审核。旧数据库打开后自动添加空归属表，新提交需先运行 learn。

## 核对一次提交的候选意图

```bash
dna intent --repo . --ref HEAD
dna ast --repo . --ref HEAD --paths --names
```

第一条命令通过本地 Python AST 规则提出假设。用同一提交的第二份报告核对证据，file_index 对应 files 数组从零开始的下标。只有第二条命令显示路径和符号名，两者都不写入画像。

规则检查测试文件中 test_ 函数的增加，以及源码中新增的异常处理分支、条件抛错和显式 functools.cache 或 functools.lru_cache 装饰器。refactor 标题配合同一源码文件内新增及修改函数，可提示可能的函数提取。仅有标题不会产生候选。

mixed 提示其他文件有相反变化或增加了裸 except。coverage 列出跳过的文件。文件内净变化可能掩盖替换。首次提交、识别出的回滚标题和证据不足会返回 abstained。结果无法证明本人动机、实际测试覆盖率或性能提升。

## 对比 Python 代码结构

```bash
dna ast --repo . --ref HEAD
dna ast --repo . --ref HEAD --paths --names
```

命令读取指定非合并提交及其父提交中的文件，使用当前 Python 解释器解析 .py 和 .pyi。默认隐藏文件路径和符号名，保留提交 ID。无需初始化数据库，不导入项目代码，也不写入个人画像。

按文件内的类型和限定名匹配类与函数。排版和注释变化会被忽略。修改方法也会记为所属类发生变化，函数改名会显示为删除与新增。模块级修改可能仅反映在文件指标中。delta 记录导入语句、异常处理分支、裸 except、raise 和异步函数数量的净变化。

coverage 单列不支持的文件、重复定义、解析错误、二进制文件和超过 1 MiB 的文件。缺省计数为零。请使用可信仓库，逐行变化可配合 dna diff 查看。

## 查看单次提交

```bash
dna diff --repo . --ref HEAD
dna diff --repo . --ref HEAD~1 --paths
```

无需初始化数据库，也不按作者过滤。选择可信本地仓库中的非合并提交，输出 JSON 包含文件操作、模式、按路径推断的语言和类别，以及每个修改区块在新旧文件中的起始行和增删行数。二进制文件的行数为 null，不计入行数合计。重命名按 Git 的 50% 相似度检测，纯重命名计一次，旧画像仍沿用原统计口径。

补丁仅在内存中处理，大提交可能占用较多内存。默认隐藏路径，使用 --paths 可显示。报告包含提交 ID，分享前请检查。命令不会更新个人画像或推断修改意图。

## 设计原则

- Local-first：默认不联网、不上传代码、不需要 AI API 密钥。
- Evidence-driven：区分正面证据、反例、样本数和明确审核。
- Developer-owned：个人记忆保存在本地 SQLite；可以隔离、备份及删除。
- Model-agnostic：未来通过可替换的模型适配器接入，不绑定特定厂商。
- Project-agnostic：个人聚合和仓库范围独立；不把项目习惯无条件转移到其他项目。
- Human-governed：观察到的行为不能自动转化为个人意图、指令或授权。

本版采用简单的统计指标，包括源码修改与测试/文档共变、修改范围与 commit 标题格式；它们是观察，不是人格评估。Git 作者匹配不意味着一定由人原创，模型也尚未从 Diff 进行语义学习。自动值守属于后续阶段，需要单独的授权网关和验证机制。

查看 [路线图](ROADMAP.md)、[架构](docs/ARCHITECTURE.md)、[学习规范](docs/LEARNING_CONTRACT.md) 以及 [安全规范](SECURITY.md)。开源许可证初始采用 Apache 2.0；分析对象及个人 DNA 不因此成为开源资产。

Copyright 2026 Developer DNA contributors · [署名声明](NOTICE) · [品牌使用](TRADEMARK.md) · [项目治理](docs/GOVERNANCE.md) · [贡献指南](CONTRIBUTING.md)
