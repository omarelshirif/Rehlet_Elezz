---
name: pr-summary
description: Generate a pull request summary for the current branch's changes in this Django/DRF + Next.js project. Use when the user wants a PR description, a summary of branch changes, or asks "summarize my changes", "لخّص التغييرات", "/pr-summary".
---

# PR Summary (Rehlet Elezz)

Generate a pull request summary for the current branch.

## Instructions

1. **Analyze changes**:
   ```bash
   git log main..HEAD --oneline
   git diff main...HEAD --stat
   ```

2. **Generate summary** with:
   - Brief description of what changed (call out separately: Django/DRF backend changes under `listings/` and `Rehlet_Elezz/`, vs. frontend changes under `frontend/` once that tree exists)
   - List of files modified
   - Breaking changes (if any) — e.g. changed serializer field names, changed API URL under `/api/`, changed migration
   - Testing notes — mention whether `venv\Scripts\python.exe manage.py test` was run, and whether migrations were generated (`manage.py makemigrations` output)

3. **Format as PR body**:
   ```markdown
   ## Summary
   [1-3 bullet points describing the changes]

   ## Changes
   - [List of significant changes]

   ## Test Plan
   - [ ] `venv\Scripts\python.exe manage.py test`
   - [ ] [Other testing checklist items]
   ```
