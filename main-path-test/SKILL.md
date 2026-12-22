---
name: main-path-test
description: Pre-release acceptance for end-to-end core main paths. Extract cross-role closed-loop main chains from the PRD and produce a Mermaid swimlane test point .md plus P0/P1 test case .xlsx files split by flow. Excludes single-module field boundaries and decision tables. / 端到端核心主路径上线前验收：基于 PRD 提取跨角色闭环主链路，产出 Mermaid 泳道图测试点 .md 与按流程拆分的 P0/P1 测试用例 .xlsx；不含单模块字段边界与判定表。
disable-model-invocation: true
---

# Pre-Release Main Path Test Design

Extract the end-to-end core main paths and release-critical gates from the PRD, and advance strictly through the three phases in order. Enter the next phase only after the previous one meets its exit criteria.

## Language / 语言

Deliver in the user's language and follow exactly one instruction set. 按用户语言交付，两套指令只加载并执行一套。

- **中文**：用户用中文提问或要求中文产物时，停止阅读本文件，改为读取并执行 [SKILL.zh-CN.md](SKILL.zh-CN.md)（配套 `references/*.zh-CN.md`、`assets/*.zh-CN.json`，脚本加 `--lang zh-CN`），不要执行下文的英文指令。
- **English**: continue below. Scripts default to English.

The language follows the user's own messages, not the language of the PRD, screenshots, or other materials. An explicit language request from the user wins.
语言以用户本人消息为准，不按 PRD、截图等材料的语言判断；用户明确指定语言时以其为准。
In either language, copy real UI copy and field names from the product verbatim. 无论哪种语言，产品内真实 UI 文案与字段名一律照抄原文。

## Execution Phases

### Phase 1: Read All Requirements and Confirm Boundaries

1. Read the PRD, prototypes, screenshots, and supplementary change notes provided by the user in full.
2. Read online document bodies and their embedded canvases/flowcharts through tools authorized in the current environment. If access is denied, ask the user to export the document or images before continuing.
3. Check two preconditions: when no output directory is specified, confirm it with the user first; when a blocking ambiguity decides whether a main path belongs in the first release, confirm it with the user first, and collect non-blocking questions into "pre-release open questions".

- **Exit criteria**: all requirement materials have been read, the output directory is fixed, and every blocking ambiguity that affects the main path boundary has been clarified (or confirmed there are none). While any item remains unconfirmed, stay in Phase 1.

### Phase 2: Extract Main Paths and Produce the Flowchart Test Points

1. Slice out 3–8 end-to-end main paths (`M1..Mn`) by "role × core business goal". Make the shared base data entry or permission initialization the first data-foundation path (`M1`).
2. For each path, keep only the `P0` positive trunk closed loop and `1–2` `P1` release-critical gates (e.g. leakage of unreviewed content, unauthorized access, bypassing interception in an abnormal state): `1–5` items per path and `10–25` items in total per project.
3. Read section 1 of [output-spec.md](references/output-spec.md) and generate `<project>_main-path-test-points.md` in the target directory.
4. If the user asks to review the test points first, wait for the user's explicit confirmation before entering Phase 3.

- **Exit criteria**: `<project>_main-path-test-points.md` has been generated with all 4 sections complete; if review was requested, it has been confirmed by the user.

### Phase 3: Split into Excel Files and Deliver by Tier

1. Following [main-path-example.json](assets/main-path-example.json) and section 2 of [output-spec.md](references/output-spec.md), build standalone path data for each main path and write it to JSON.
2. Run the bundled script in the skill directory to generate standalone `.xlsx` files and run the read-back quality gates:
   ```bash
   python3 scripts/build_main_path_xlsx.py <input.json> -o <output_dir>
   ```
3. Deliver `<project>_main-path-test-points.md` and all standalone `.xlsx` files, and explain the tiered execution order to the user: run the `P0` trunk closed loop first → then run the `P1` critical gates to clear the release → after the release, move to phase 2 for fine-grained single-module supplementary testing.

- **Exit criteria**: the script prints `Quality gate PASSED!` (exit code `0`), all deliverables are handed over, and the tiered execution advice is attached.

## Core Discipline

### Scope and Boundaries

- **Single requirement baseline**: follow strictly what the PRD states. Never invent undeclared business rules, permission roles, or field limits.
- **Slice by closed loop**: string main paths along "data production → state transition → downstream consumption". Never slice vertically by menu or page.
- **One chart, one workbook**: each main path flowchart gets its own `<code>_<short_name>_main-path-test-cases.xlsx`. Never mix paths in one workbook by default.
- **Chain the data**: reference the business objects created by upstream paths such as `M1` explicitly in `Preconditions` and `Test Data`, so executing in order runs end to end.

### Writing Rules

- **Separate actions from checks**: flowchart nodes and `Test Steps` state only concrete operations. Display, prompts, and state checks all go into `Expected Result`. Empty-shell verbs (e.g. `observe`, `view the page response`, `check against`) are forbidden.
- **Natural data references**: put concrete values only in the `Test Data` column, and express only the input intent in `Test Steps`. Mechanical prefixes such as `enter the test data`, `per the test data`, and `from the test data` are forbidden.
- **Plain language and punctuation**: write test points, case titles, and preconditions in short, direct subject-verb-object sentences that non-QA teammates can understand. Preserve PRD facts, terms, actors, and numbers without changing the original claim. Strip filler, nominalization, translationese, and invented jargon or abbreviations. Put real UI copy in double quotes. Use English punctuation only: commas between consecutive actions and clauses, never `，` `、` `；` or `「」`.
- **One item per line for bulleted lists**: in `.md` test point sections and `.xlsx` cells, put every bullet item (`-`, `*`, numbered lists, `•`, etc.) and parallel item on its own line; never pack them onto one line. Use `\n` in JSON for line breaks inside Excel cells (never Chinese `；`; ASCII `;` is ordinary English punctuation and stays as is), and `<br>` or separate rows in Markdown table cells.
- **Core granularity**: each case focuses on one core closed loop or gate verification point. Do not cram several independent boundaries into a running account, and do not write an interception case as a two-step shell.

### Three "do not test" red lines (all go into "Scope deferred to phase 2")

1. Single-field boundary values and equivalence classes (length limits, format validation, missing-required-field combinations).
2. Multi-condition Cartesian decision tables and complex filter combinations (pairwise filter combinations, reset and paging, etc.).
3. Non-blocking UI motion and edge helper features (loading animations, disabled Save when nothing changed, empty-state copy, export styling, verification code countdown throttling).
