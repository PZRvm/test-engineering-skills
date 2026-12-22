# Test Case Design Rules

> Read this file on demand only in Phase 3, when converting to test cases.

## 1. Determine case granularity from the shape of the requirement material

- **xmind equivalence classes/boundary values**: write one case per combination entry in the mind map. When there are no combination entries, write cases from the analyzed test points.
- **Flowchart**: design one test case for each flow path, covering every path.
- **State machine diagram**: write one test case for each state transition, covering every transition.
- **Decision table**: write one test case for each rule entry, without merging entries with similar expectations.

## 2. Boundary convergence and exclusion list

Cover the following items only when the requirements or the user state them explicitly; do not extend by default:

- Undeclared character types, lengths, case handling, whitespace handling, special characters, or regex formats;
- Undeclared uniqueness, duplicate submission, debounce, or repeated clicks;
- Security tests such as SQL injection and XSS;
- Technical failures such as HTTP failures, timeouts, network loss, and service exceptions;
- Performance, concurrency, compatibility, accessibility, and privilege escalation;
- Undeclared limits on file size, image dimensions, name format, and encoding bit depth.

**Convergence rules**:

- When a field is declared "required" only, verify requiredness only; verify uniqueness only when it is stated explicitly.
- Design boundaries only when the requirements state a threshold. For "at most N", verify only that the `N+1`-th item is rejected. Do not create separate cases for `0`, `1`, `N-1`, and `N` (unless the results differ or the user asks for it).
- Merge multiple wrong image/file formats into one negative case, covered by multiple groups of test data.

## 3. Category, priority, and smoke criteria

- **Category**: always `Positive` or `Negative`.
- **Priority**: always follows the business attribute, never subjective risk:
  - `P0`: positive scenarios that cover the complete business main flow.
  - `P1`: negative scenarios that cover business-rule interception and exception handling in the main flow.
  - `P2`: single-function positive (verifying a single feature point or a single rule only).
  - `P3`: single-function negative (verifying a single feature point or a single rule only).
  - `P4`: other scenarios (e.g. boundary supplements, UI/experience items).
- **Smoke test**: always `Yes` or `No`. Fill in `Yes` for positive main-link scenarios (happy paths) included in smoke testing; fill in `No` for exception branches, boundaries, UI details, heavy-environment dependencies, and unfinished items.

## 4. Automation applicability (4 values)

`Automation` denotes the **recommended execution method** under current conditions, judged from the verification goal, precondition setup, step execution, and assertion feasibility. Always fill in one of these four values:

| Value | Criteria |
|---|---|
| `API` | Verifies backend authentication, business rules, state, or data results, and can be completed without observing the page. |
| `Browser` | Verifies page display, input validation, interaction, prompts, navigation, or login-state handling. Even when a real API is triggered, it belongs here as long as the verification focus is the page layer. |
| `API + Browser` | Both the backend rule and the page behavior have independent verification value and need separate coverage at both layers (API covers rules and data combinations, Browser covers representative scenarios and the main flow). |
| `Manual` | Key preconditions, steps, or result observation cannot currently be completed automatically, the overall visual effect needs human acceptance, or the user explicitly asks for manual execution. |

**Core judgment principles**:

1. Evaluate the complete case: when a key step or expected result needs a human, mark it `Manual` and record the automatable part, the manual scope, and the blocking conditions in `Requirements & Review`. When independent sub-cases exist, classify each separately; never split a case just for classification.
2. The failure reason must match the verification goal: when verifying an identity restriction, use valid credentials so a failure caused by a wrong password or verification code is not mistaken for identity interception.
3. Mocks verify only handling logic under simulated responses and never replace real authentication or actual external delivery results.
4. Authentication rules are verified mainly at the API layer, while the Browser covers the real login main flow and differentiated page feedback; do not mechanically copy the full set of data combinations.
5. When environment capabilities are unknown, do not assume verification codes can be fetched automatically, time can be controlled, or credentials can be prepared. Record the capability in `Requirements & Review` and fill in the value based on what is currently executable.
6. An explicit user choice comes first, and applies only to the current project or cases.

## 5. Cell line breaks and format examples

When an Excel cell contains a bulleted list (`-`, `*`, numbered lists, `•`) or parallel items, use `\n` in JSON so each item sits on its own line (never Chinese `；`; ASCII `;` is ordinary English punctuation and stays as is).

- **Single data group** (omit the `Group 1:` prefix and list items one per line):

```text
- Phone: a registered and active phone number
- Password: the matching password for that phone number
```

- **Multiple data groups** (start each group with `Group N:`, and list each `- Field name: value` on its own line; JSON example: `Group 1:\n- Phone: ""\n- Password: non-empty password\nGroup 2:\n- Phone: registered phone number\n- Password: ""`):

```text
Group 1:
- Phone: ""
- Password: non-empty password
Group 2:
- Phone: registered phone number
- Password: ""
```

- **Steps and expected results** (one action or result per line, written in plain business sentences):
  - JSON example (steps): `Enter a registered phone number and a wrong password\nClick the "Login" button`
  - JSON example (expected): `The login API returns failure\nThe page shows "Incorrect account or password" and does not establish a login session`
  - Display-type expected result example: `The list information displays correctly and matches the data source` (put requirement-defined special rules such as masking or status badges on a separate line).
- **Case Source example**: `PRD 3.4.1 Order List` or `login-flow-analysis.md Path P1\nlogin-flow-analysis.md Path P2 (merged by dedup)`.
