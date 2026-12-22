# Test Engineering Skills

[中文](README.zh-CN.md)

4 Agent Skills for software functional testing, covering requirement review, test point analysis, functional test case design, and main path acceptance.

## Skills

| Skill | Use for | Main deliverables |
| --- | --- | --- |
| [requirement-reviewer](requirement-reviewer/SKILL.md) | Audit a finalized PRD and prototype on macro business logic before test design, filtering out industry-convention defaults | Concise product decision list (problems + screenshots, plain language), plus requirement baseline and internal issue list with captioned red-box evidence for traceability |
| [test-point-analyzer](test-point-analyzer/SKILL.md) | Extract form, flow, condition-combination, and state-transition test points from PRDs, screenshots, or mind maps | XMind logic chart, Markdown with Mermaid, and open-questions summary (plain language, one item per line) |
| [test-case-creator](test-case-creator/SKILL.md) | Design, review, or deduplicate detailed functional test points and test cases | 3-sheet Excel with requirement sources and coverage records (plain language, one item per line) |
| [main-path-test](main-path-test/SKILL.md) | Design pre-release acceptance or regression for core business flows | Mermaid swimlane flowcharts and one P0/P1 Excel per main path (plain language, one item per line) |

Run requirement-reviewer first. Its requirement baseline (including review confirmations and industry-convention defaults) becomes an extra input for test-point-analyzer and test-case-creator, with review confirmations taking precedence over the PRD text.

## Installation and Usage

Copy the complete directory of each skill you need into your AI tool's skills directory, keeping `SKILL.md` and the bundled resources in their relative positions. Name the skill in the conversation and provide the requirement materials, business flows, or the target output path.

The test point generation and delivery check scripts and the requirement review check script use only the Python 3 standard library. The functional test case and main path Excel scripts also need `openpyxl`, and the requirement review evidence image script `evidence_images.py` also needs `Pillow`.

## Languages

Each skill ships complete instructions in English and Chinese and follows the user's language automatically:

- `SKILL.md` is the English main entry with bilingual frontmatter; the "Language / 语言" section near the top routes Chinese requests to `SKILL.zh-CN.md` in the same directory.
- `SKILL.zh-CN.md` also carries full Chinese frontmatter so users who want a Chinese-only installation can use it directly (for example, by replacing `SKILL.md` with `SKILL.zh-CN.md`).
- References (`references/*.zh-CN.md`) and sample data (`assets/*.zh-CN.json`) have `.zh-CN` versions that mirror the English files section by section.
- Scripts default to English and take `--lang en|zh-CN` for sheet names, headers, enum values, file names, gate expressions, and messages. When the flag is missing on input written in the other language, the scripts print a hint.
- Real UI copy and field names are always copied verbatim from the product.

## Tests

```bash
python3 -m unittest discover -s tests
```

The tests check that both language packs stay in step (locale keys, document outlines, links, sample data shape) and run every script end to end in both languages. When you change the instructions, rules, or script messages in one language, update the other language version and run the tests.
