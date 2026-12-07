# Test Skills

3 个用于软件功能测试的 Agent Skills，覆盖测试点分析、功能用例设计和主路径验收。

## 技能一览

| 技能 | 适用任务 | 主要产物 |
| --- | --- | --- |
| [test-point-analyzer](test-point-analyzer/SKILL.md) | 从 PRD、截图或脑图梳理表单、流程、条件组合和状态迁移测试点 | XMind 逻辑图、含 Mermaid 的 Markdown |
| [test-case-creator](test-case-creator/SKILL.md) | 设计、评审或去重详细的功能测试点和测试用例 | 带需求来源和覆盖记录的 Excel |
| [main-path-test](main-path-test/SKILL.md) | 设计核心业务流程的上线验收或回归 | Mermaid 泳道流程图、每条主路径一份 Excel |

## 安装与使用

将所需技能的完整目录复制到 AI 工具的技能目录，保留 `SKILL.md` 与随附资源的相对位置。在对话中指定技能名称，并提供需求材料、业务流程或目标输出路径。

测试点分析的生成与交付校验脚本只用 Python 3 标准库。功能用例设计与主路径 Excel 生成脚本还需要 `openpyxl`。

## 运行示例

在本目录执行以下命令，用随附的示例数据生成并校验 XMind、主路径 Excel 与功能测试用例 Excel。命令使用 macOS 或 Linux 的虚拟环境路径。

```bash
mkdir -p demo-output/tp demo-output/main-path demo-output/tc
python3 test-point-analyzer/scripts/build_xmind.py \
  test-point-analyzer/assets/example-tree.json \
  -o demo-output/tp/示例应用登录.xmind
printf "本次分析无待确认项。\n" > demo-output/tp/待确认项.md
python3 test-point-analyzer/scripts/verify_deliverables.py demo-output/tp

python3 -m venv .venv
.venv/bin/python -m pip install openpyxl
.venv/bin/python main-path-test/scripts/build_main_path_xlsx.py \
  main-path-test/assets/main-path-example.json \
  -o demo-output/main-path
.venv/bin/python test-case-creator/scripts/build_test_case_xlsx.py \
  test-case-creator/assets/example-cases.json \
  -o demo-output/tc/示例测试用例.xlsx
```
