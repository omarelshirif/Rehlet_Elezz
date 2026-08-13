---
name: review
description: Quick review of local, uncommitted code changes (frontend or backend) for quality, security, and best practices — distinct from the GitHub-PR-focused .claude/skills/pr-review/SKILL.md
user-invocable: true
argument-hint: [file path or PR number]
allowed-tools: Read, Glob, Grep, Bash
---

Review local code changes following this project's senior-reviewer standards. For a full GitHub PR review with `gh pr comment` posting, use `.claude/skills/pr-review/SKILL.md` instead.

## Review Process

1. **Gather Context**
   - If a PR number is provided, run `gh pr view $ARGUMENTS --json files,body`
   - If a file path is provided, read the file
   - If nothing provided, run `git diff` for unstaged changes

2. **Route to the right checklist**
   - Files under `listings/`, `Rehlet_Elezz/` → apply `.claude/agents/code-reviewer.md` (Django/DRF)
   - Files under `frontend/` (once it exists) → apply `.claude/agents/shared/code-reviewer.md` (Next.js/React)

3. **Generate Report**

## Review Checklist

### Backend (Django/DRF)
- [ ] No N+1 queries (`select_related`/`prefetch_related`)
- [ ] `IsStaff` present on employee-only views
- [ ] No numeric assumptions about `Property.price_display`
- [ ] No duplicate matcher logic outside `listings/matcher.py`
- [ ] Arabic domain values/logic untouched unless explicitly requested

### Frontend (Next.js/React, once `frontend/` exists)
- [ ] No `any` types
- [ ] No JWT/token in `localStorage`/`sessionStorage` — auth is httpOnly cookies via Route Handler proxy
- [ ] RTL layout intact (`dir="rtl"`, `lang="ar"`)
- [ ] Proper dependency arrays, no unnecessary re-renders
- [ ] Loading/error states present

### Security (either side)
- [ ] Input validation at the boundary (DRF serializer / Zod schema)
- [ ] No exposed secrets
- [ ] No XSS vulnerabilities (`dangerouslySetInnerHTML` avoided or sanitized)

## Output Format

```markdown
## Code Review Summary

### Overview
[Brief description of changes]

### Strengths
- [What's done well]

### Issues
#### Critical
- [Must fix before merge]

#### Suggestions
- [Recommended improvements]

### Security
[Any security concerns]
```

Target: $ARGUMENTS
