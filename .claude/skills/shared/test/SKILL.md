---
name: test
description: Run tests and analyze results, fix failing tests, for either the Django backend or the Next.js frontend side of this project
user-invocable: true
argument-hint: [test file, pattern, or "backend"/"frontend"]
allowed-tools: Bash, Read, Write, Edit, Glob
---

Run tests and provide detailed analysis of results. This repo has two independent test setups — pick the right one based on the argument or on which files changed.

## Process

1. **Detect which side to test**
   - Argument mentions `frontend`, a `.ts`/`.tsx` path, or `frontend/` files changed → frontend
   - Otherwise (default) → backend, since that's what exists today

2. **Run Tests**

   **Backend (Django) — the only test setup that exists right now:**
   ```powershell
   venv\Scripts\python.exe manage.py test $ARGUMENTS
   venv\Scripts\python.exe manage.py test listings          # just the listings app
   ```
   There is no pytest/pytest-django installed (see `.claude/skills/pytest-django-patterns/SKILL.md`) — don't run `pytest` here, it isn't in `requirements.txt`.

   **Frontend (Next.js, once `frontend/` exists) — TODO: confirm the actual scripts in `frontend/package.json` before relying on these:**
   ```bash
   npm run test -- $ARGUMENTS        # unit/component tests (Vitest or Jest — confirm which)
   npm run test:e2e -- $ARGUMENTS    # E2E (likely Playwright — confirm)
   ```

3. **Analyze Results**
   - Parse test output
   - Identify failures
   - Backend: note whether a migration is missing (`manage.py makemigrations --check`) as a common cause of unexpected failures

4. **Fix Failures** (if requested)
   - Read failing test files
   - Identify the issue — apply `.claude/skills/systematic-debugging/SKILL.md`'s root-cause-first approach, don't patch symptoms
   - Propose fix

## Coverage Requirements (frontend, once tooling exists)
- Domain/lib logic (price parsing, purpose helpers): 100%
- Route Handler proxy logic: critical paths
- Components: 80%

## Output Format

```markdown
## Test Results

### Side tested
[Backend (manage.py test) | Frontend (npm test)]

### Summary
- Total: X tests
- Passed: X
- Failed: X

### Failures
[Details of any failing tests]

### Recommendations
[Suggestions for improving test coverage]
```

Target: $ARGUMENTS
