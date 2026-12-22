# Output Format and Field Rules

> Read section 1 in Phase 2 and section 2 in Phase 3. All descriptive text in `.md` and `.xlsx` files follows the plain-language and one-item-per-line list rules in the main file.

## 1. Fixed 4 sections of `<project>_main-path-test-points.md`

1. **Release acceptance scope statement**
   - List "Must-pass scope for this release" and "Scope deferred to phase 2" separately, with one bullet item per line:

   ```markdown
   **Must-pass scope for this release**:
   - Content created, approved, and published in the admin console displays consistently on the storefront
   - Unreviewed drafts and rejected content never appear on the storefront

   **Scope deferred to phase 2**:
   - Single-field character length and format boundaries
   - Multi-condition list filter combinations, reset, and paging
   ```

2. **Global main path overview diagram**
   - Use one `mermaid flowchart LR` to show the order dependencies and data flow between `M1..Mn`.

3. **Per-path swimlane flowcharts and test point tables (one section per path, `M1..Mn`)**
   - Under each section title, note the matching standalone Excel file name:
     `> Test case document: <code>_<short_name>_main-path-test-cases.xlsx`
   - Draw one Mermaid flowchart per main path (`flowchart TD` or `flowchart LR`):
     - Use `subgraph` to divide swimlanes when roles or platforms differ;
     - The positive trunk uses solid arrows `-->`, and release-critical gate branches use dotted arrows `-.gate.->`.
   - Directly below the flowchart, add the test point table with IDs `MP-M1-01`, `MP-M1-02`, … (use `<br>` line breaks for parallel items in a cell; never pack them onto one line):

   ```markdown
   | Test Point ID | Type | Roles & Platforms | Core Verification Goal | PRD Basis |
   |---|---|---|---|---|
   | MP-M1-01 | Positive | Maintainer (Admin)<br>Reviewer (Admin)<br>User (Storefront) | Content created, approved, and published in the admin console appears consistently in the storefront list and detail pages | PRD 2.1 Content Management<br>PRD 3.1 Review and Publish |
   | MP-M1-02 | Negative (Gate) | Maintainer (Admin)<br>User (Storefront) | Drafts and rejected content do not appear in the storefront list or detail pages | PRD 3.1 Review and Publish |
   ```

4. **Pre-release open questions table**
   - Fixed header: `ID | Related Path | Question | Notes` (IDs `Q1`, `Q2`, …; use `<br>` or separate rows for parallel items inside a cell).
   - When there are no open questions, write: `No blocking open questions from this main path analysis.`

---

## 2. Standalone Excel business fields and data rules

The workbook structure and column names are defined by `scripts/build_main_path_xlsx.py` and `assets/main-path-example.json`. Follow these business rules when building the JSON:

- **File naming**: `<code>_<short_name>_main-path-test-cases.xlsx` (e.g. `M1_Base Data Setup and Multi-Role Authorization_main-path-test-cases.xlsx`).
- **Module**: fill in `<code>-<short_name>` (e.g. `M3-Device Borrow-and-Return Closed Loop`). Never include `/`.
- **Priority**: only `P0` (positive trunk closed loop) and `P1` (release-critical gate, negative). Never set single-point display or filter details to `P0`.
- **Category**: only `Positive` or `Negative`.
- **Automation**: only one of `API`, `Browser`, `API + Browser`, `Manual`. Mark `Manual` for real-device QR scanning, on-site photo capture, or strongly manual visual/pop-up interaction.
- **Case Source**: trace precisely back to the flowchart document and test point ID, e.g. `<project>_main-path-test-points.md MP-M3-01`.
- **Two-way coverage**: `Test Points.Linked Case IDs` and `Test Cases.Case ID` must cover each other completely, with no orphans on either side.
- **Upstream object references**: reference objects created by upstream paths with general business descriptions (e.g. "the idle device created in TC-MP-01"). Never hard-code fake phone numbers or fake IDs.
- **One item per line in cells and format examples**: put every bullet item (`-`, `*`, numbered lists, `•`) and parallel item on its own line; use `\n` in JSON for line breaks inside Excel cells (never Chinese `；`; ASCII `;` is ordinary English punctuation and stays as is).

```text
Test steps (one step per line):
1. Maintainer signs in to the admin console, fills in required fields, and clicks "Save draft"
2. Reviewer opens the pending record, clicks "Approve", and clicks "Publish"
3. Storefront user opens the matching list page and enters the record detail page

Multiple data groups (group heading and fields on separate lines):
Group 1 (draft):
- Record A: a business record in draft status
Group 2 (rejected):
- Record B: a business record in rejected status

Single data group (omit the group prefix, one item per line):
- Content record: a valid business record with all required fields completed
```
