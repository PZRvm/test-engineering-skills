---
name: test-case-creator
description: Design and review (deduplicate) comprehensive or fine-grained functional test points and test cases, and generate a 12-column .xlsx workbook. Not for automation scripts, unit tests, or pure defect analysis. / 全量/精细化功能测试点与测试用例设计、评审去重及 12 列 .xlsx 生成；不用于自动化脚本、单元测试或单纯缺陷分析。
disable-model-invocation: true
---

# Functional Test Case Design

Turn requirement materials into reviewed, deduplicated functional test points and executable test cases, producing a standard 3-sheet Excel workbook strictly across three ordered phases.

## Language / 语言

Deliver in the user's language and follow exactly one instruction set. 按用户语言交付，两套指令只加载并执行一套。

- **中文**：用户用中文提问或要求中文产物时，停止阅读本文件，改为读取并执行 [SKILL.zh-CN.md](SKILL.zh-CN.md)（配套 `references/*.zh-CN.md`、`assets/*.zh-CN.json`，脚本加 `--lang zh-CN`），不要执行下文的英文指令。
- **English**: continue below. Scripts default to English.

The language follows the user's own messages, not the language of the PRD, screenshots, or other materials. An explicit language request from the user wins.
语言以用户本人消息为准，不按 PRD、截图等材料的语言判断；用户明确指定语言时以其为准。
In either language, copy real UI copy and field names from the product verbatim. 无论哪种语言，产品内真实 UI 文案与字段名一律照抄原文。

## Execution Phases

### Phase 1: Task Triage and Requirement Baseline

1. **Task triage**: when the user only asks to review existing test cases, prompts, or specifications, output add, merge, and delete suggestions only, then stop. Do not create case files.
2. **Read all text and images**: read all text, mind maps, prototypes, and original images in full. Sample values and live-system behavior seen in screenshots are clues only and are never promoted to rules without requirement confirmation.
3. **Conflict arbitration**: resolve conflicts in this order: `explicit current user instruction > later corrections > PRD body > mind map > prototype/screenshot`.
4. **Extract the baseline**:
   - Entry and permissions: feature entries, roles/permissions, preconditions, the main flow, and batch flows.
   - Rules and results: field requiredness, enums and defaults, uniqueness, quantity/format limits, state transitions, and success and explicit failure results.

- **Exit criteria**: all materials have been read, conflicts or gaps that affect main-flow expectations have been clarified with the user (or confirmed there are no blockers), and non-blocking questions are recorded as open questions. While any blocker remains unclarified, stay in Phase 1.

### Phase 2: Write Test Points and Review Them Substantively

1. **Write test points**: every explicit feature, main flow, and business rule maps to at least one test point, labeled "Positive" or "Negative" with its requirement basis.
2. **Review substantively** (give a verdict for every test point):
   - **Add**: new test points for uncovered explicit requirements.
   - **Merge**: equivalent combinations with the same entry, the same validation rule, and identical expected results are merged into one case with multiple data groups. Never merge independent boundaries.
   - **Step-coverage dedup**: under the same page, entry, and operation sequence, when one case's steps fully cover another case's, keep only the covering case. Fold the covered case's unique assertions, entries, or data differences into the covering case and list them under "Case Source".
   - **Delete**: remove items with no requirement basis, duplicates, over-split items, and explicitly excluded items.
3. **Link check**: repoint the test points of removed cases to the covering case, and record the dedup details in `Requirements & Review`.

- **Exit criteria**: all explicit requirements are covered, zero orphaned "Keep" test points remain, and zero duplicate cases are fully covered by another case's steps.

### Phase 3: Convert to Cases and Deliver Excel

1. **Load on demand**: read [design-rules.md](references/design-rules.md) for granularity by material type, boundary convergence, priority, automation, smoke criteria, and data format examples.
2. **Build the input**: generate the `Requirements & Review`, `Test Points`, and `Test Cases` JSON data following the structure of [example-cases.json](assets/example-cases.json).
3. **Script generation and quality gate**:

   ```bash
   python3 scripts/build_test_case_xlsx.py <input.json> -o <output.xlsx>
   ```

- **Exit criteria**: the script prints `Quality gate PASSED!` (exit code `0`), and a spot check confirms the key worksheets have no truncation or misalignment.

## Core Discipline

- **Stay within requirement boundaries**: cover only rules stated in the requirements or explicitly declared by the user. Never extend to undeclared format, uniqueness, debounce, security, or technical failure checks.
- **Follow the material's structure**: when the material provides a mind-map combination, flowchart, state machine, or decision table, create cases unit by unit along that structure. Do not merge even when expectations look similar.
- **Separate actions from checks**: `Test Steps` contain only concrete operations. Display, prompts, and state checks all go into `Expected Result`. Empty-shell verbs such as "observe" or "view the page response" are forbidden.
- **General data, natural flow**: `Preconditions` and `Test Data` use general descriptions (no concrete values). `Test Steps` express the input intent naturally. Mechanical prefixes such as "enter the test data defined in…" are forbidden.
- **Plain language and punctuation**: write test points, case titles, and preconditions in short, direct subject-verb-object sentences that non-QA teammates can understand. Preserve requirement facts, terms, actors, and numbers without changing the original claim. Strip filler, nominalization, translationese, and invented jargon or abbreviations. Put real UI copy in double quotes. Use English punctuation only: commas between clauses and between parallel items, never `，` `、` `；` or `「」`.
- **Single focus, general expectations**: each case focuses on one core verification point. For list/detail display expectations, write the general goal, and call out special display rules only where a single-point requirement defines them.
- **One item per line for bulleted lists**: in deliverables (Excel cells, review notes, etc.), put every bullet item (`-`, `*`, numbered lists, `•`, etc.) and parallel item on its own line; never pack them onto one line. Use `\n` in JSON for line breaks inside Excel cells (never Chinese `；`; ASCII `;` is ordinary English punctuation and stays as is).
- **Traceable sources**: fill `Case Source` with "file name + node location" and keep merged dedup sources listed one per line. `Module` is automatically trimmed to the segment after the last `/` by the script.
