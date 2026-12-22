---
name: requirement-reviewer
description: Requirement review before test design. Audit finalized PRD and prototype on macro business logic and deliver a concise product decision list (problems + screenshots), with baseline and internal issues for traceability only. / 需求评审：测试设计前评审定稿 PRD 与原型宏观业务逻辑，主交付精简产品决策清单（问题+截图），基线与全量问题仅作内部追溯。
disable-model-invocation: true
---

# Requirement Review

## Language / 语言

Follow the user's message language; an explicit language request wins.

- **中文**: stop reading this file and execute [SKILL.zh-CN.md](SKILL.zh-CN.md) with its `references/*.zh-CN.md` and `assets/*.zh-CN.md`; pass `--lang zh-CN` to scripts.
- **English**: continue below.

## Core Discipline

- **Read all sources**: read every requirement text, diagram, design draft, and prototype page via authorized tools; list unreadable files for user export.
- **Macro business logic only**: review business flows, state transitions, roles and permissions, and business data rules; exclude UI interaction, implementation details, and static design/prototype errors ([review-checklist.md](references/review-checklist.md) §1.6).
- **Default allow**: treat PRD silence on restrictions, exceptions, or failure handling as allowed; log `Missing` strictly for required business rules.
- **Chapter review, full-PRD lookup (unique inference)**: review chapter by chapter by default; collect suspected issues in a candidate list without logging cards, then check each item against the full PRD (body text, flow and state diagrams, feature list, earlier and later chapters); mark rules already answered elsewhere, uniquely deducible from context, or self-evident as defined and drop them, keeping only unresolved candidates for filtering.
- **Industry convention default**: treat candidates matching established industry conventions (standard permission models, common interaction conventions, standard workflows) with no explicit product deviation as defined — annotate `Default by industry convention (<convention>)` in the baseline (or candidate layer) and raise no issue; escalate strictly when the product explicitly deviates or test-design expected results stay blocked or non-unique ([review-checklist.md](references/review-checklist.md) §1.7).
- **Prototype as current-state reference**: derive business rules solely from the PRD; treat prototypes and design drafts purely as current-state reference.
- **Test-design blocker gate**: retain strictly candidates that block test design — broken flows, contradictions making expected results non-unique, or critical uninferable rule gaps.
- **Same-root merge and plain language**: merge issues sharing a business topic or root cause into one product item; write short plain sentences as `blocker → product decision`, preserving facts, terms, actors, numbers, and claim direction/strength, quoting real UI copy and field names verbatim, and stripping filler, pleasantries, and translationese ([product-decision-list.md](references/product-decision-list.md)).
- **Product list first and trace separated**: deliver the concise product list (problems + screenshots only) first; keep R/F IDs, PRD quotes, section locations, and captions strictly inside `requirement-baseline.md` and internal issue files.
- **Evidence first**: log cards strictly for gaps or conflicts left unresolved after full-PRD lookup; anchor every internal card to a PRD section or prototype page with verbatim source.

## Phase 1: Read All Materials and Lock Scope

1. Read every input material in full (requirement text, flow and state diagrams, design drafts, prototype pages, change notes).
2. Save all materials under `<output_dir>/source/raw/`: embedded design drafts as originals; prototype pages, dialogs, and states screen by screen.
3. Lock `<output_dir>`; ask the user only when unspecified.

**Exit criteria**: every material is read in full and saved locally, and `<output_dir>` is locked.

## Phase 2: Build Baseline and Capture Candidates Exhaustively

1. Read [review-checklist.md](references/review-checklist.md) and [requirement-baseline.md](assets/requirement-baseline.md); build `<output_dir>/requirement-baseline.md` (feature × role × platform × prototype page).
2. Walk through chapter by chapter, filling rule tables as `precondition + input → expected result` while cross-checking text, diagrams, and prototype; collect every gap or multiple reading into the candidate list without writing issue cards.

**Exit criteria**: every requirement point (`F01..`) and rule-table cell is walked through, all candidates are collected in the candidate list, and zero issue cards are written.

## Phase 3: Filter Strictly and Build Internal Trace

1. Search the full PRD for each candidate, backfill baseline sources and drop items already answered; then gate remaining candidates through all Core Discipline rules, dropping non-blockers and annotating industry-convention defaults directly in the baseline.
2. Write surviving blockers as atomic internal `R` cards with captioned red-box evidence per [review-checklist.md](references/review-checklist.md) and [evidence-images.md](references/evidence-images.md); backfill `Result` and `Issues` for every requirement point.

**Exit criteria**: every candidate is checked against the full PRD, only test-design blockers remain in internal trace, industry-convention defaults are annotated in the baseline, every requirement point has `Result` and `Issues`, and every defect card has a captioned image or stated no-image reason.

## Phase 4: Write Primary Product Decision List

1. Read [product-decision-list.md](references/product-decision-list.md) and [evidence-images.md](references/evidence-images.md); build `<output_dir>/product-decision-list.md` (plus an item-for-item consistent `.html` when requested or delivered) from Blocker and Major internal issues needing a product decision.
2. Keep strictly the one-line summary and `P` items (P ID, severity badge, title, blocker, decision points, reused screenshots); strip all R/F IDs, PRD quotes, section locations, and captions, rewriting ID references into natural language.

**Exit criteria**: only Blocker and Major decision items remain, numbered continuously from `P01`, written in plain language with reused screenshots and zero internal-trace text.

## Phase 5: Verify and Deliver

1. Run `scripts/verify_review.py <output_dir>` and fix every reported failure until it prints `PASSED` (exit code `0`) — covering baseline/internal R integrity, product-list `P` continuity, `md`/`html` parity (when `.html` exists), relative image existence, and absence of leaked R/F IDs or captions.
2. Deliver the product decision list first; hand over `requirement-baseline.md` and internal issue files as traceability backup, instructing downstream test design to consume the baseline with review confirmations overriding the PRD text.

**Exit criteria**: `verify_review.py` prints `PASSED` (exit code `0`), the product list contains zero convention noise or trace metadata, and deliverables are handed off product-list-first.

## Reply Loop

1. Write product decisions back into `P` items, internal `R` cards' `Reply`, and `requirement-baseline.md` per [product-decision-list.md](references/product-decision-list.md) §4 and [review-checklist.md](references/review-checklist.md) §5 (keeping P/R IDs stable), then rerun Phase 5 verification.

**Exit criteria**: `verify_review.py` prints `PASSED` (exit code `0`), with decided items and uncertain markers synced across both deliverables.
