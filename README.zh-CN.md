# Test Skills

[English](README.md)

4 个用于软件功能测试的 Agent Skills，覆盖需求评审、测试点分析、功能用例设计和主路径验收。

## 技能一览

| 技能 | 适用任务 | 主要产物 |
| --- | --- | --- |
| [requirement-reviewer](requirement-reviewer/SKILL.md) | 测试设计前评审定稿 PRD 与原型的宏观业务逻辑，过滤行业约定俗成项 | 精简产品决策清单（仅问题+截图、说人话），以及需求基线、带图注红框证据的内部问题清单（仅作追溯） |
| [test-point-analyzer](test-point-analyzer/SKILL.md) | 从 PRD、截图或脑图梳理表单、流程、条件组合和状态迁移测试点 | XMind 逻辑图、含 Mermaid 的 Markdown 与待确认项汇总（说人话、符号列表逐条换行） |
| [test-case-creator](test-case-creator/SKILL.md) | 设计、评审或去重详细的功能测试点和测试用例 | 带需求来源和覆盖记录的 3-Sheet Excel（说人话、符号列表逐条换行） |
| [main-path-test](main-path-test/SKILL.md) | 设计核心业务流程的上线验收或回归 | Mermaid 泳道流程图、每条主路径一份 P0/P1 Excel（说人话、符号列表逐条换行） |

先运行 requirement-reviewer。它产出的需求基线（含评审确认结论与行业惯例默认标注）作为附加材料交给 test-point-analyzer 和 test-case-creator，评审确认结论优先于 PRD 正文。

## 安装与使用

将所需技能的完整目录复制到 AI 工具的技能目录，保留 `SKILL.md` 与随附资源的相对位置。在对话中指定技能名称，并提供需求材料、业务流程或目标输出路径。

测试点分析的生成与交付校验脚本、需求评审的校验脚本只用 Python 3 标准库。功能用例设计与主路径 Excel 生成脚本还需要 `openpyxl`，需求评审的证据图脚本 `evidence_images.py` 还需要 `Pillow`。

## 多语言

4 个技能都提供中英文两套完整指令，以英文为主，按用户语言自动切换：

- `SKILL.md` 是英文主入口，自带双语 YAML 头信息，顶部的「Language / 语言」段负责将中文请求分流到同目录的 `SKILL.zh-CN.md`。
- `SKILL.zh-CN.md` 同样保留了完整的中文 YAML 头信息；如果只想安装纯中文版，可直接将 `SKILL.zh-CN.md` 重命名为 `SKILL.md` 使用。
- 参考资料（`references/*.zh-CN.md`）与示例数据（`assets/*.zh-CN.json`）是 `.zh-CN` 版本，与英文版逐节对应。
- 脚本默认输出英文，通过 `--lang en|zh-CN` 选择产物语言（表头、工作表名、枚举取值、文件名、禁用表达与提示信息）。中文输入漏传 `--lang zh-CN` 时，脚本会给出提示。
- 产物里的真实 UI 文案与字段名始终照抄产品原文。

## 运行示例

在本目录执行以下命令，用随附的中文示例数据生成并校验 XMind、主路径 Excel 与功能测试用例 Excel。命令使用 macOS 或 Linux 的虚拟环境路径。

```bash
mkdir -p demo-output/review demo-output/tp demo-output/main-path demo-output/tc
cp requirement-reviewer/assets/requirement-baseline.zh-CN.md demo-output/review/需求基线.md
cp requirement-reviewer/assets/review-issues.zh-CN.md demo-output/review/需求评审问题清单.md
# 示例问题清单引用的证据图不在仓库里，校验前先为每个路径放一个占位文件
python3 - <<'EOF'
import pathlib, re
root = pathlib.Path("demo-output/review")
for path in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", (root / "需求评审问题清单.md").read_text(encoding="utf-8")):
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).touch()
EOF
python3 requirement-reviewer/scripts/verify_review.py demo-output/review --lang zh-CN

python3 test-point-analyzer/scripts/build_xmind.py \
  test-point-analyzer/assets/example-tree.zh-CN.json \
  -o demo-output/tp/示例应用登录.xmind --lang zh-CN
printf "本次分析无待确认项。\n" > demo-output/tp/待确认项.md
python3 test-point-analyzer/scripts/verify_deliverables.py demo-output/tp --lang zh-CN

python3 -m venv .venv
.venv/bin/python -m pip install openpyxl
.venv/bin/python main-path-test/scripts/build_main_path_xlsx.py \
  main-path-test/assets/main-path-example.zh-CN.json \
  -o demo-output/main-path --lang zh-CN
.venv/bin/python test-case-creator/scripts/build_test_case_xlsx.py \
  test-case-creator/assets/example-cases.zh-CN.json \
  -o demo-output/tc/示例测试用例.xlsx --lang zh-CN
```

## 测试

```bash
python3 -m unittest discover -s tests
```

测试校验中英文两套内容保持同步（脚本文案 key 一致、文档大纲一致、链接有效、示例数据结构一致），并在两种语言下用随附示例端到端跑通全部脚本。修改任一语言的指令、规则或脚本文案后请同步修改另一语言版本，并运行测试。
