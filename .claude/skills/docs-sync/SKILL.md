---
name: docs-sync
description: Check if README.md and .env.example are in sync with the actual code in this Django + DRF + Next.js project (model fields, API routes, environment variables). Use when the user wants to verify documentation matches current code, find outdated docs, or asks "check docs", "التوثيق محدّث؟", "/docs-sync".
---

# Documentation Sync (Rehlet Elezz)

Check if documentation matches the current code state. `README.md` currently only contains a title (`# Rehlet_Elezz`) — most "sync" work here means noticing when the README has fallen further behind, not finding stale text.

## Instructions

1. **Find recent code changes**:
   ```bash
   git log --since="30 days ago" --name-only --pretty=format: -- "*.py" "*.ts" "*.tsx" | sort -u
   ```

2. **Check these specific sync points**:
   - `README.md` — does it describe how to run the project (`venv\Scripts\python.exe manage.py runserver`, `manage.py migrate`), the `listings` app, and (once it exists) the `frontend/` Next.js app?
   - `.env.example` vs `.env` vs `Rehlet_Elezz/settings.py` — every `os.environ.get(...)` / `os.environ[...]` key referenced in `settings.py` should have a matching placeholder entry in `.env.example` (check `FRONTEND_ORIGIN`, database/secret settings, etc.)
   - `Rehlet_Elezz/urls.py` and `listings/urls.py` / `listings/api/urls.py` — if a documented endpoint list exists anywhere, verify routes still match
   - Docstrings/comments in changed files (`listings/models.py`, `listings/matcher.py`, `listings/api/*.py`)

3. **Verify documentation accuracy**:
   - Do code examples still work?
   - Are DRF serializer field lists in any docs still accurate against `listings/api/serializers.py`?
   - Are model field names/choices (e.g. `Property.purpose` choices, `PropertyRequest.REQUEST_TYPE_CHOICES`) documented anywhere and still correct?

4. **Report only actual problems**:
   - Only flag things that are WRONG, not missing
   - Don't suggest documentation for documentation's sake
   - TODO: once `frontend/` exists, also diff its `package.json` scripts against anything documented as the frontend dev/build/test commands — don't invent script names before the frontend is scaffolded

5. **Output a checklist** of documentation that needs updating
