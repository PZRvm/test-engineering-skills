# Sample System Requirement Baseline

Sources: PRD 3.2 User Management; prototype: User Management page, New User dialog.

## 1. Requirement Point List

| ID | Feature | Role | Platform | PRD Location | Prototype Page | Result | Issues |
|---|---|---|---|---|---|---|---|
| F01 | Create user | Administrator | Admin Web | PRD 3.2 User Management | New User dialog | Issues found | R1 |
| F02 | Disable account | Administrator | Admin Web | PRD 3.2 User Management | List row actions | Issues found | R2 |
| F03 | Operation audit record display | Administrator | Admin Web | PRD 3.2 User Management | User Management page | Issues found | R3 |
| F04 | Initial password display | Administrator | Admin Web | PRD 3.2 User Management | New User dialog | Pass | - |

## 2. Field Rule Table

| Point | Field | Required | Type & Limits | Default | Source |
|---|---|---|---|---|---|
| F01 | Name | Yes | Undefined (see R1) | None | PRD 3.2 User Management |
| F01 | Mobile number | Yes | Unique | None | PRD 3.2 User Management |
| F01 | Role | Yes | Single choice, same options as the permission matrix | None | PRD 3.2 Default Roles and Permissions |

## 3. State and Action Table

| Point | State | Available Actions | Next State | Trigger | Source |
|---|---|---|---|---|---|
| F02 | Enabled | Disable | Disabled | Click "Disable" and confirm in the confirmation dialog | PRD 3.2 User Management |
| F02 | Disabled | None | None | None | PRD 3.2 User Management |

## 4. Business Rule Table

| Point | Rule | Definition | Source |
|---|---|---|---|
| F02 | Session after disabling | Existing sessions end immediately | PRD 3.2 User Management |
| F02 | Disable current logged-in account | Default by industry convention (an administrator cannot disable their own active account) | Industry convention |
| F02 | Data owned by disabled account | Undefined (see R2) | PRD 3.2 User Management |
| F03 | Audit record data scope | Undefined (see R3) | PRD 3.2 User Management |
| F04 | Initial password | Shown once in a dialog after the account is created | PRD 3.2 User Management |
