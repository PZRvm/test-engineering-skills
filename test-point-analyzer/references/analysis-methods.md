# Test Point Modeling Methods and Summary Rules

Read the section for each feature type on demand. All descriptive text in `.md` and `.xmind` files follows the plain-language and one-item-per-line list rules in the main file.

---

## 1. Form test point analysis

Analyze a feature as a form when it has input fields and submit validation. Write all results into XMind.

### 1.1 Hierarchy

- **Multi-field form**: `Feature → Analysis/Combinations`
  - `Analysis`: `Field → Positive/Negative → Test points`
  - `Combinations`: `Positive/Negative → Combination nodes`
- **Single-field form**: omit `Analysis/Combinations` and go directly `Feature → Positive/Negative → Test points`.

### 1.2 Per-field analysis rules

1. **Upper and lower bounds** (number, length, date, quantity, etc.): apply boundary value analysis with `min-1`, `min`, `min+1`, a middle value, `max-1`, `max`, and `max+1`.
   - Take neighboring values at the field's smallest allowed precision (e.g. if days are integers, use `89 / 90 / 91`).
   - With a one-sided limit only (e.g. "at most 100 characters"), take values near that boundary only.
   - Skip values that do not exist (e.g. invalid dates) and deduplicate repeated semantics (e.g. when `min=0`, keep only one of `min-1` and a negative number).
2. **Fields with business rules only** (e.g. "the phone number must be registered"): extract positive and negative points directly from the PRD rule.
3. **Classification**: boundary points go directly under "Positive" or "Negative" (e.g. `90 days` is positive and `91 days` is negative). There is no separate "Boundary" category.

### 1.3 Combination and node format

1. **Positive combinations**: the base number of groups equals the largest number of positive points across fields. Group n takes the n-th positive point of each field, filling in a regular valid value for fields without an n-th point, so that every positive point is covered at least once.
2. **Completing positive points under conditional dependencies**: when a field's display or validation depends on a condition, cover all positive points of the dependent fields under the triggering condition (e.g. after selecting "Enterprise user", cover every positive point of the credit code).
3. **Negative combinations**: each negative point forms its own group while the other fields take regular valid values. Negative points of conditionally displayed fields must be covered under the condition that displays them.
4. **Combination node format**: the first line states the business result in a short direct sentence, followed by one `- Field: value` per line (use `\n` for line breaks in JSON). Do not write detailed steps or lengthy expectations:

```text
Login succeeds
- Email: a registered email
- Password: correct password
```

---

## 2. Flow test point analysis

Output file: `<feature>-flow-analysis.md`.

- Draw the flow with a **Mermaid `flowchart`**, add node/branch descriptions and testable paths, and cover the normal paths, failure branches, returns, retries, and loops stated explicitly in the PRD.
- **Loop convergence**: for a repeatable loop, list only the "no retry" and "retry once" paths, and note that further repeats follow the same rule.
- Put preconditions, triggering action, and expected result on separate lines for each path (do not expand into detailed test cases). Format example:

```markdown
### Path P1: Submit order and complete payment
- Preconditions: account is signed in, cart contains valid items
- Triggering action: submit the order, click "Pay now", and complete payment
- Expected result:
  - Order status changes to "To be shipped"
  - Page shows the payment confirmation screen and order number
```

---

## 3. Condition combination test point analysis (decision table)

Output file: `<feature>-condition-combination-analysis.md`.

- Define **condition stubs** (inputs or states that affect the result) and **action stubs** (actions the system performs) one per line first, then provide rule numbers and the decision table. Do not guess reachability or actions left unanswered across the full PRD; put them into blocking clarifications or open questions.
- **Full set and pruning**: first list the **Cartesian product** of all multi-valued conditions, marking each unreachable combination with the reason. Then output the **final decision table with unreachable combinations removed**, where each rule maps to one testable point.
- Condition and action stub format example (one item per line):

```markdown
- Condition stubs:
  - C1: User tier (Regular / VIP)
  - C2: Order amount (under 100 / 100 or more)
- Action stubs:
  - A1: Free shipping
  - A2: Charge standard shipping fee
```

---

## 4. State transition test point analysis

Output file: `<feature>-state-transition-analysis.md`.

- Draw the state machine with a **Mermaid `stateDiagram`** and list the allowed state transitions defined explicitly in the PRD one by one.
- Put trigger condition, action, and expected result on separate lines for each transition. Format example:

```markdown
- M1 (Pending Payment → Cancelled)
  - Trigger condition: order is in "Pending Payment" status
  - Action: click "Cancel order" and confirm
  - Expected result: order status changes to "Cancelled", inventory is released
```

---

## 5. `open-questions.md` rules

After all `.xmind` files and analysis `.md` files are generated, create the single summary file `open-questions.md` in the same directory.

- **With open questions**: collect only the "open question" entries from each analysis `.md` that remain unanswered across the full PRD and affect expected results (exclude items answered elsewhere in the PRD and plain status notes), one-to-one, adding none and missing none. Number them `Q1`, `Q2`, … consecutively and uniquely. "Source" is the original file name, and "Reply" is initially set to `(Pending reply)`. Split entries containing multiple parallel sub-questions into separate numbered rows (or use `<br>` line breaks inside the cell); never pack them onto one line:

| ID | Source | Question | Reply |
|---|---|---|---|
| Q1 | order-flow-analysis.md | How many minutes is the payment timeout? | (Pending reply) |
| Q2 | order-state-transition-analysis.md | Can a cancelled order be restored? | (Pending reply) |

- **Without open questions**: still generate `open-questions.md` with the body `No open questions from this analysis.`
