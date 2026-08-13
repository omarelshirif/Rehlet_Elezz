---
name: pr-review
description: Review a GitHub pull request against this project's Django/DRF + Next.js standards. Use when the user wants to review a PR or get structured feedback on changes. Accepts a PR number or URL. Triggers on "review PR 123", "راجع الـ PR", "/pr-review 123".
---

# PR Review (Rehlet Elezz)

Review the pull request provided by the user (PR number or URL). Requires the `gh` CLI and this repo to have a GitHub remote.

## Instructions

1. **Get PR information**:
   - Run `gh pr view <PR>` to get PR details
   - Run `gh pr diff <PR>` to see changes

2. **Read review standards**:
   - Backend changes (`listings/`, `Rehlet_Elezz/`): read `.claude/agents/code-reviewer.md`
   - Frontend changes (`frontend/`, once it exists): read `.claude/agents/shared/code-reviewer.md`

3. **Apply the checklist** to all changed files:
   - **Backend**: N+1 queries avoided, `IsStaff` present on employee-only DRF views, no numeric assumptions about `Property.price_display`, no duplicate matcher logic outside `listings/matcher.py`, Arabic domain strings/logic untouched unless explicitly requested
   - **Frontend**: no `any` types, no JWT stored in `localStorage`/`sessionStorage` (auth must go through httpOnly cookies + Route Handler proxy), RTL/Arabic layout preserved (`dir="rtl"`, `lang="ar"`), loading/error states present
   - Test coverage for the change (`listings/tests.py` via `manage.py test`, or the frontend's test setup once it exists)
   - Documentation updates if behavior visibly changed

4. **Provide structured feedback**:
   - **Critical**: Must fix before merge (security, permission gaps, broken matching logic, price parsing bugs)
   - **Warning**: Should fix (query performance, convention drift)
   - **Suggestion**: Nice to have

5. **Post review comments** using `gh pr comment`
