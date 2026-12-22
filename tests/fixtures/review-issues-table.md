# Sample System Review Issues

Scope: PRD 3.2 User Management and its prototype, functional requirements only.

| ID | Severity | Type | Requirement Point | Location | Source Text | Issue | Impact | Suggestion | Reply |
|---|---|---|---|---|---|---|---|---|---|
| R1 | Minor | Missing | F01 | PRD 3.2 User Management | "Creating a single user requires: name, mobile number (unique), role." | The name field has no length limit and no over-limit prompt | Boundary values and the over-limit expectation cannot be determined | Add the name length limit and the over-limit prompt copy | (Pending reply) |
| R2 | Blocker | Missing | F02 | PRD 3.2 User Management | "Once an account is disabled, its existing sessions end immediately and it can no longer access the system." | Whether a disabled account can be enabled again is undefined | State transition cases after disabling cannot be designed | State whether an "Enable" action exists and who may use it | Not in this release; disabling is irreversible |
| R3 | Major | Ambiguous | F03 | PRD 3.2 User Management | "View all circulation, exception, and operation audit records" | "All" does not state the default sort field or order | The list display expectation is not unique | State the default sort field and ascending or descending order | (Pending reply) |
