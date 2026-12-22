# 01 User Management · Review Issue List

Internal traceability record and sole carrier of R IDs, PRD citations, and captioned evidence, not the primary product deliverable.

Scope: PRD 3.2 User Management and its prototype, functional requirements only. This file covers PRD 3.2 "User Management".

This chapter has 3 issues: 1 Blocker, 1 Major, and 1 Minor. Issue IDs keep the original review numbering and map one to one to the linked issues in the requirement baseline.

![User management page design](source/raw/design-01.png)

> Design 01 (the design draft embedded in the PRD and the review baseline, not the prototype): overall layout of the user list page.

![Prototype: user management page](source/raw/prototype-user-list.png)

> Prototype. Current-state reference for the user list page.

## Chapter Overview

- **Blocker (1)**: R1 phone number uniqueness scope
- **Major (1)**: R2 ownership and edit rules for data owned by a disabled account
- **Minor (1)**: R3 audit record data scope

---

## R1 Phone number uniqueness: the uniqueness scope is not defined

**Severity**: Blocker | **Type**: Missing | **Requirement Point**: F01

**Location**: PRD 3.2 User Management "Add user"; prototype Add user dialog.

**Source and Prototype State**: The PRD says "Single-point creation requires name, phone number (unique), and role." The prototype shows "Phone number already exists" when a duplicate phone number is submitted.

![Annotated PRD source: required fields for adding a user](source/annotated/text-R1-required-fields.png)

> Caption: PRD source (3.2 User Management) in the red box, "Single-point creation requires name, phone number (unique), and role." It says "unique" without defining the scope.

![Prototype: duplicate phone number prompt in the Add user dialog](source/annotated/R1-duplicate-phone.png)

> Caption: the red box marks the prompt "Phone number already exists"; whether uniqueness is per account, per organization, or global is not defined in the PRD.

**Issue**: It is not defined whether phone number uniqueness is per account, per organization, or global, nor whether a phone number held by a disabled account can be reused.

**Impact**: The expected result for duplicate phone numbers cannot be pinned down.

**Suggestion**: Define the uniqueness scope and the rule for phone numbers held by disabled accounts.

**Reply**: (Pending reply)

---

## R2 Disabled account data: ownership and edit rules are not defined

**Severity**: Major | **Type**: Missing | **Requirement Point**: F02

**Location**: PRD 3.2 User Management "Account status".

**Source and Prototype State**: The PRD says "Once an account is disabled, its existing sessions end immediately and it can no longer access the system." It does not define what happens to data owned by the disabled account, such as pending approvals or shared reports; the prototype still displays the account's records as current state.

![Annotated PRD source: session rule after disabling](source/annotated/text-R2-disable.png)

> Caption: PRD source (3.2 User Management) in the red box, "Once an account is disabled, its existing sessions end immediately and it can no longer access the system." It covers access only and leaves data ownership undefined.

**Issue**: The PRD does not define whether data owned by a disabled account stays owned by it, transfers to another owner, or becomes read-only, nor whether pending approvals continue.

**Impact**: Ownership and edit expectations for the disabled account's data cannot be pinned down.

**Suggestion**: Define the ownership, transfer, and edit rules for data owned by a disabled account, including pending approvals.

**Reply**: (Pending reply)

---

## R3 Data scope: it only says "full", without saying whether it is per organization or cross-organization

**Severity**: Minor | **Type**: Ambiguous | **Requirement Point**: F03

**Location**: PRD 3.2 User Management "User list".

**Source and Prototype State**: The PRD says "View the full history of transfers, exceptions, and audit records" without saying whether the scope is the current organization only or cross-organization, or whether records of disabled accounts are included.

![Annotated PRD source: list data scope](source/annotated/text-R3-data-scope.png)

> Caption: PRD source (3.2 User Management) in the red box, "View the full history of transfers, exceptions, and audit records", without saying whether the scope is per organization or cross-organization, or whether records of disabled accounts are included.

**Issue**: "Full" does not say whether the scope is the current organization only or cross-organization, or whether records of disabled accounts are included.

**Impact**: The data scope and visibility boundary of audit records cannot be determined.

**Suggestion**: Define the data scope (current organization only or cross-organization) and whether records of disabled accounts are included.

**Reply**: (Pending reply)
