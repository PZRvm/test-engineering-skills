---
name: test-point-analyzer
description: PRD test point analysis. Extract form, flow, condition-combination, and state-transition test points from requirement documents, screenshots, or mind maps, producing a .xmind right-logic chart, analysis .md files, and an open-questions summary (no test cases or Excel). / PRD 测试点分析：从需求文档、截图或脑图提炼表单、流程、条件组合与状态切换测试点，产出 .xmind 向右逻辑图、分析 .md 与待确认项汇总（不含测试用例与 Excel）。
disable-model-invocation: true
---

# PRD Test Point Analysis

Turn requirement materials into structured test points (answering only "what to verify"), strictly following the three phases in order.

## Language / 语言

Deliver in the user's language and follow exactly one instruction set. 按用户语言交付，两套指令只加载并执行一套。

- **中文**：用户用中文提问或要求中文产物时，停止阅读本文件，改为读取并执行 [SKILL.zh-CN.md](SKILL.zh-CN.md)（配套 `references/*.zh-CN.md`、`assets/*.zh-CN.json`，脚本加 `--lang zh-CN`），不要执行下文的英文指令。
- **English**: continue below. Scripts default to English.

The language follows the user's own messages, not the language of the PRD, screenshots, or other materials. An explicit language request from the user wins.
语言以用户本人消息为准，不按 PRD、截图等材料的语言判断；用户明确指定语言时以其为准。
In either language, copy real UI copy and field names from the product verbatim. 无论哪种语言，产品内真实 UI 文案与字段名一律照抄原文。

## Core Discipline

- **PRD is the single baseline with cross-chapter deduplication**: when materials conflict, the PRD wins and the conflict is reported to the user. Model chapter by chapter against the full PRD as one baseline; derive only direct consequences of explicit PRD rules, and never add undefined validations, concurrency or debounce behavior, or illegal transitions. Raise or skip test points on demand: skip any feature or test point already covered by a duplicate feature in another chapter instead of repeating it.
- **Check the full PRD first, record non-blocking gaps later**: when a question arises during chapter modeling, search the full PRD (body text, flow and state diagrams, feature list, earlier and later chapters) before logging it. Model directly from any answer found without recording a question; raise or log in `open-questions.md` strictly what remains unanswered and affects expected results, keeping the main flow moving for non-blocking items.
- **Separate actions from checks**: in flow paths and state transitions, an action states only the triggering operation. UI display, prompt copy, and state-change checks all go into the expected result or the action stub.
- **Natural data expression**: put concrete values in combination nodes (`- Field: value`) or condition stubs. Summary titles and paths express only the input intent.
- **Plain language and punctuation**: state the business behavior being verified in short, direct subject-verb-object sentences that non-QA teammates can understand. Preserve PRD facts, terms, actors, and numbers without changing the original claim. Strip filler, nominalization, translationese, and invented jargon or abbreviations. Put real UI copy in double quotes. Use English punctuation only: commas between clauses and between parallel items, never `，` `、` `；` or `「」`.
- **One item per line for bulleted lists**: in `.md` and `.xmind` deliverables, put every bullet item (`-`, `*`, numbered lists, `•`, etc.) and parallel item on its own line; never pack them onto one line. Use `\n` for multi-line XMind nodes in JSON, and `<br>` or separate rows in Markdown table cells.
- **Delivery boundaries**: output only `<feature>.xmind`, the three analysis `.md` files (flow, condition combination, state transition), and `open-questions.md`. Never output a form-analysis `.md`, test cases, or Excel.
- **Dawn palette is mandatory**: every generated `.xmind` must embed XMind's native Dawn palette in the `theme` object of the sheet inside `content.json` (modern XMind stores theme styling inline in `content.json`, not in a separate `styles.xml`): pure white canvas (`#ffffff`), black central topic (`#000000`) with white text, six branch colors cycling across level-1 branches (`#FF6B6B`, `#FF9F69`, `#97D3B6`, `#88E2D7`, `#6FD0F9`, `#E18BEE`) with dark text, and descendants inheriting their branch color's 20% alpha tint (`+33` 8-digit hex such as `#FF6B6B33`) with dark text and solid branch-colored lines/borders. The chart stays a right-logic chart (`structureClass` `org.xmind.ui.logic.right`). `build_xmind.py` writes the theme and each topic's style automatically, and `verify_deliverables.py` verifies all six colors exist in `theme`, every level-1 branch color belongs to the six-color set, and every descendant uses its branch color's `+33` tint.

## Phase 1: Read Everything and Clear Blockers

1. Read every input material in full (the PRD text, prototype images, and the original mind-map images), extracting rules from the original text and images.
2. Cross-check the materials for differences, check suspected gaps against the full PRD first, and list only rules left unanswered across the full PRD that block modeling (missing validation rules, ambiguous state definitions, undecided branch destinations or decision actions).
3. Confirm the deliverable directory with the user and raise all blocking questions in one go.

**Exit criteria (Phase 1 → Phase 2)**: the deliverable directory is fixed, and all blocking questions have been clarified (or confirmed there are no blocking questions). While any item remains unconfirmed, stay in Phase 1; never jump ahead to modeling.

## Phase 2: Load References on Demand and Model Test Points

1. Classify each feature chapter by chapter as a form, a flow, a condition combination, a state transition, or a simple feature, skipping test points already covered by a duplicate feature in another chapter. When one feature involves several methods, model each separately.
2. Load the matching section of [analysis-methods.md](references/analysis-methods.md) by feature type: write test points for forms and simple features directly into the XMind node tree; for flows, condition combinations, and state transitions, output a separate `<feature>-<method>-analysis.md` for each, and annotate the matching XMind node with only `See <filename>.md`.
3. Check each modeling question against the full PRD, drop items already answered or without impact on expected results, then collect the remaining non-blocking open questions from each analysis `.md` and verify one-to-one parity.

**Exit criteria (Phase 2 → Phase 3)**: every explicit PRD rule is mapped without duplication to an XMind node or an analysis `.md` reference, every retained open question is verified unanswered across the full PRD, and every file name referenced in XMind exactly matches its target `.md`.

## Phase 3: Generate Deliverables and Run Deterministic Checks

1. Write the test point JSON following the structure of [example-tree.json](assets/example-tree.json), then run the script to generate the right-logic chart with the embedded Dawn palette:

```bash
python3 scripts/build_xmind.py <tree.json> -o <output_dir>/<feature>.xmind
```

   The script embeds XMind's native Dawn theme in `sheet.theme` of `content.json` and writes matching styles to every topic: pure white canvas (`#ffffff`), black central topic (`#000000`) with white text and black line/border, six native branch colors (`#FF6B6B`, `#FF9F69`, `#97D3B6`, `#88E2D7`, `#6FD0F9`, `#E18BEE`) assigned in cycle order to level-1 branches with dark text, and descendants (level 2 and deeper) inheriting their branch color's 20% alpha tint (`+33` 8-digit hex, e.g. `#FF6B6B33`) with dark text and solid branch-colored lines and borders. All colors live in the `PALETTE` and Dawn constants in `scripts/build_xmind.py`; keep that as the single source of truth.

2. Write each analysis `.md` and `open-questions.md` into `<output_dir>` (see section 5 of [analysis-methods.md](references/analysis-methods.md) for the summary format).
3. Run the delivery check script to catch missing references, forbidden files, and forbidden expressions:

```bash
python3 scripts/verify_deliverables.py <output_dir>
```

4. If the check fails, fix the deliverables at the reported locations and rerun steps 1–3. After the user replies to `open-questions.md`, revise the matching test points, the original analysis `.md`, and `open-questions.md`, then rerun the check.

**Exit criteria (Phase 3 → delivery)**: `verify_deliverables.py` prints `PASSED` (exit code `0`), which includes the embedded Dawn theme, level-1 six-color palette, and descendant `+33` tint checks.
