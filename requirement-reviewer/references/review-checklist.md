# Requirement Review Checklist and Deliverable Rules

Read §1 and §2 before the walk-through; read §3, §4, and `assets/` before internal trace deliverables; read [product-decision-list.md](product-decision-list.md) before Phase 4.

---

## 1. Review Gate, Dimensions, and Issue Types

All dimensions enforce Core Discipline: check the full PRD for answers first, keep strictly test-design blockers, exclude §1.6 items, treat prototypes as current-state reference only, and filter established industry conventions via §1.7.

| Type | Dimension | What to ask | Example |
|---|---|---|---|
| `Missing` | Completeness | Is a required business rule unresolved across the full PRD, not deducible from context/common sense, not covered by industry convention (§1.7), and blocking test design? Unwritten restrictions, exceptions, and limits default to allowed. | Account disabling is described, but ownership and edit rules for data owned by the disabled account are not |
| `Conflict` | Consistency | Do PRD text, diagrams, and design draft state business rules differently enough to make expected results non-unique? | The flow diagram has "Rejected → Resubmit" but the state table has no such transition |
| `Ambiguous` | Clarity | Do the full PRD, context, common sense, and industry convention (§1.7) still leave multiple readings that make expected results non-unique and block test design? | Vague words, missing numbers, or conditions without priority |
| `Untestable` | Testability | Can "precondition + input → expected result" be written and set up, and does it block test design? | "Lock for 30 minutes after 5 failures" does not say whether the count is per account or per IP |
| `Suggestion` | None | Is there an internal improvement idea? (Stays internal; never enters the product list) | The same rule is repeated across chapters and could be defined once |

### 1.1 Completeness

Check each rule-table cell against five groups:

- **Fields**: required, type, enum, uniqueness, editability, source.
- **States**: all states, enabled and disabled actions, transitions, rollbacks.
- **Rules**: calculation, filtering, quotas, time conventions (time zone, calendar day, rolling duration).
- **Interaction**: role scope, no-permission handling, action blocking and transitions in key states, consequential confirmations (e.g. delete or publish effects).
- **Impact**: affected existing features, notifications, export, search, upstream or downstream data.

### 1.2 Consistency

- **Three-way check**: text ↔ flow and state diagrams ↔ prototype pages across features, fields, states, and rules.
- **Old-versus-new**: align with existing rules and terminology, one name per concept.
- **Typing**: record `Missing` when full-PRD lookup finds no answer for a required rule (and it is neither uniquely inferable nor industry-standard), `Conflict` when sources disagree.

### 1.3 Clarity

- Vague words: friendly, fast, reasonable, as much as possible, appropriate, large amounts, timely.
- Missing numbers: "up to a number of", "as soon as possible", "after a timeout" without a value.
- Missing subject: "notify the relevant people" without who.

### 1.4 Testability

- When an assertion cannot be written or splits two ways, record `Ambiguous` if multiple reasonable readings remain and `Untestable` if verification cannot be constructed.
- Check test-environment setup: specific-state data, SMS and third-party callbacks, time-dependent rules.

### 1.5 Prototype

- **Coverage**: every text feature has a prototype; every prototype page and dialog is described in the text.
- **States**: key business states, transitions, no-permission and disabled states.
- **Destinations**: business action, state change, or flow behind each button and entry.
- **Platforms**: every platform in the text has a prototype or a "same as X" note.

### 1.6 Excluded Scope (Negative List)

Never review, record, or count:

1. Prompt copy, error messages, prompt timing and form (toast, dialog, inline error), success or failure feedback.
2. Exception prompts and routine failure states (e.g. unregistered phone login failing), form validation presentation, input preservation after failed save, and input details (empty, whitespace, truncation).
3. Defaults, zoom limits, dimensions/resolution/format, output specs, crop parameters, dev-choice options, and details that do not alter test expectations.
4. Non-business UI interaction and display: click details, missing entries needing only a link, control interactions, loading/debounce/focus/hover/expand-collapse, confirmation copy, default sort/pagination, empty states, layout, styling, and copy differences.
5. Prototype JS logic, interaction implementation differences, and static errors in design drafts or prototypes.

### 1.7 Industry Convention Filter

Skip any candidate that matches an established industry convention when the PRD shows no explicit deviation:

- **Scope**: standard permission models (e.g. standard RBAC scopes, admins unable to disable their own active session), common interaction conventions (e.g. cancelling a form discards unsaved edits), and industry-standard workflows (e.g. logout invalidates the current session, soft-deleted accounts keep historical audit logs).
- **Handling**: raise no issue and ask product nothing; write `Default by industry convention (<convention>)` directly in the baseline rule cell (or candidate layer) with `Source` set to `Industry convention`.
- **Escalation**: escalate to an issue strictly when (a) the product explicitly deviates from the convention, or (b) following the convention still leaves test-design expected results blocked or non-unique.

---

## 2. Severity

| Severity | Basis | Example |
|---|---|---|
| `Blocker` | Test design cannot proceed until clarified | A core flow branch is undefined; PRD text and design draft conflict with no authoritative side |
| `Major` | Affects main-flow expectations and likely causes a defect if built as written | A state transition is missing; role scope or a business data rule is undefined |
| `Minor` | Non-main-flow business rule gap that can be assumed reasonably for now | A notification trigger scope or non-core sync scope is undefined |
| `Suggestion` | Improvement idea, not a defect | The same rule is repeated in several places and could be defined once |

`Suggestion` always takes severity `Suggestion`; the other four take `Blocker`, `Major`, or `Minor` by impact. Only `Blocker` and `Major` items needing a product decision enter the product decision list.

---

## 3. `requirement-baseline.md` Rules

Follow [requirement-baseline.md](../assets/requirement-baseline.md) (four sections in fixed order). Keep `Result` and `Issues` synced with internal `R` IDs.

### 3.1 Requirement Point List

- Split points by `feature × role × platform × prototype page`, covering every text feature and prototype page/dialog; number from `F01`.
- Set `Result` to `Issues found` with every linked `R` ID in `Issues` when defects exist, otherwise `Pass` with `-`.

### 3.2 Rule Tables

- Restrict `Point` to IDs defined in the requirement point list.
- Record PRD section numbers in `Source`; rewrite confirmed rules as `Confirmed in review Rn`.
- Record `Default by industry convention (<convention>)` with `Source` set to `Industry convention` for convention-resolved cells (§1.7).
- Write `Undefined (see Rn)` in open cells; for inapplicable tables, keep the heading and state `Not involved in this requirement.`

---

## 4. `review-issues.md` Rules

Follow [review-issues.md](../assets/review-issues.md). This chapter-split file set is the **sole internal carrier** of `R` IDs, PRD verbatim quotes, section locations, and captioned evidence — none of these enter the product list ([product-decision-list.md](product-decision-list.md)).

- **Split naming**: name chapter files `NN-review-issues-<chapter>.md`; put cross-chapter and global issues in the last file.
- **File header**: include review scope, issue counts, full chapter design draft (captioned as design draft, not prototype), and chapter overview.
- **Numbering**: run `R1..` continuously across all files (gaps inside a chapter are allowed).
- **Cards**: follow the template fields in `assets/review-issues.md` (enforced by `scripts/verify_review.py`); keep `Location` to the PRD section number or prototype page name, and copy source verbatim in `Source and Prototype State` alongside current prototype behavior.
- **No issues**: write `No functional requirement issues found in this review.` in the body.
- **Evidence**: follow [evidence-images.md](evidence-images.md).

---

## 5. Reply Loop

- Fill product replies into `Reply`; keep `R` IDs, `Result`, and `Issues` unchanged as the audit trail.
- Replace `Undefined (see Rn)` in rule tables with the confirmed rule and set `Source` to `Confirmed in review Rn`.
- Append a new `R` ID when a reply introduces a new issue and register it in the requirement point list's `Issues` column.
- Sync the product decision list per [product-decision-list.md](product-decision-list.md) §4.
