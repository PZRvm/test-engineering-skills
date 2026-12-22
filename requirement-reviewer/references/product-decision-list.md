# Product Decision List Rules

Read this file before Phase 4. Deliver one concise primary file containing **problems + screenshots only**; keep all traceability in `requirement-baseline.md` and internal `review-issues` files.

## 1. File, Header, and Scope

- Write `<output_dir>/product-decision-list.md`. When a browser-viewable `.html` companion (`<output_dir>/product-decision-list.html`) is also delivered, keep it strictly item-for-item consistent with the `.md`.
- Open with `# <Project/Version> Product Decision List`, then **one single summary line**: e.g. `35 items: 10 Blocker / 25 Major`.
- Keep strictly `Blocker` and `Major` items needing a product decision; exclude `Minor`, `Suggestion`, §1.6 negative-list items, and §1.7 industry-convention defaults.

## 2. Structure and Minimal Item Format

- Group items under plain business-topic headings `## <Business Topic>` (no PRD chapter numbers; skip empty topics).
- Merge same-root issues within each topic (typically 2–5 items per topic; never split one root cause to pad counts); sort Blockers before Majors; number continuously from `P01`.
- Include strictly these 6 elements per item:

```markdown
### P01 | 🔴 Blocker | <One-sentence problem title>

**Blocker**: <short plain statement>

**Decision needed**:
1. <concrete question or option and its impact>
2. <concrete question or option and its impact> (uncertain, pending confirmation)

![](source/annotated/<existing-image>.png)
```

- Use `🟠 Major` for major items; when no screenshot is genuinely available, replace the image line with `**No image reason**: <reason>`.
- **Strict exclusions**: zero `R`/`F` IDs, zero PRD verbatim quotes, zero PRD chapter/section locations, zero `> Caption:` blockquotes, zero `**Rxx evidence**` headings, and zero `**Linked internal issues**` metadata.

## 3. Plain-Language Writing Rules

- **Preserve truth and precision**: keep facts, domain terms, actors (who operates, who sees, what is affected), numbers, conditions, scope, negation, and claim direction/strength; never blur distinct gaps into vague summaries (e.g. "rules unclear").
- **Short direct sentences**: write straight to `blocker → product decision`; delete pleasantries, meta-openers, filler, nominalized bloat, translationese, and complete duplicates.
- **Quote UI copy verbatim**: copy real UI labels, button names, field names, state names, and figures verbatim in quotes; avoid synonym swaps and unstated details.
- **Replace IDs with natural language**: rewrite any draft phrasing relying on `R`/`F` or section IDs into natural business language (e.g. write "creating a user conflicts with phone-number reuse after disabling an account" instead of "F01 conflicts with R2").

## 4. Uncertain Items, Reply Write-Back, and Verification

- Keep `(uncertain, pending confirmation)` inline on unresolved subquestions. When any exist, append a trailing `## Uncertain Items for Confirmation` section listing strictly `P ID + one-sentence summary` (no locations or `R` IDs).
- When the product replies, write `**Decision**: <conclusion> (<date>)` into the affected `P` item, resolve uncertain markers, keep `P` IDs stable, and sync internal `R` cards' `Reply` and `requirement-baseline.md` per [review-checklist.md](review-checklist.md) §5 (matching via internal trace or evidence filenames).
- Phase 5 verification (`scripts/verify_review.py`) enforces continuous `P` numbering, `md`/`html` item-by-item parity (when `.html` exists), relative image existence, and absence of leaked `R`/`F` IDs, captions, or internal labels.
