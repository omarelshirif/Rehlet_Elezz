---
name: code-quality
description: Run a manual code-quality review checklist over a Django/DRF Python file or directory in this project. Use when the user wants to audit code quality, sanity-check a change before considering it done, or asks "check code quality", "شغّل الفحوصات", "/code-quality listings/".
---

# Code Quality Review (Rehlet Elezz)

Review code quality in the directory or file provided by the user.

## Reality check first

This project has **no linter/formatter/type-checker installed yet** — `requirements.txt` has no `ruff`, `black`, `flake8`, `mypy`, or `pyright`. Do not invent commands for tools that aren't there. If the user wants to add one later, that's a separate decision — flag it as a suggestion, don't assume it silently.

What IS available:

```powershell
venv\Scripts\python.exe manage.py check          # Django system checks
venv\Scripts\python.exe manage.py test            # test suite (listings/tests.py — currently a stub)
```

Run both before and after a change touching `listings/` or `Rehlet_Elezz/settings.py`.

## Instructions

1. **Identify files to review**:
   - Find `.py` files in the given directory (default focus areas: `listings/models.py`, `listings/matcher.py`, `listings/views.py`, `listings/api/*.py`)
   - Exclude `migrations/`, `__pycache__`, and `venv/`

2. **Run the available automated checks**:
   ```powershell
   venv\Scripts\python.exe manage.py check
   venv\Scripts\python.exe manage.py test
   ```

3. **Manual review checklist**:
   - [ ] No bare `except:`/silent exception swallowing
   - [ ] N+1 queries avoided (`select_related`/`prefetch_related`) — e.g. `Property.objects.select_related("owner", "manager")`
   - [ ] Forms/serializers validate input; views/API views don't reimplement validation inline
   - [ ] Views/viewsets return correct HTTP status codes
   - [ ] Employee-only endpoints carry the `IsStaff` permission (`listings/api/permissions.py`) — this project had a real gap where old template views weren't consistently permission-gated; treat a missing `IsStaff` on a staff-only DRF view as a **critical** finding, not a suggestion
   - [ ] Price logic never assumes `Property.price_display` is numeric — it's a comma-formatted string (`CharField`); any filtering/sorting/aggregation needs explicit parsing
   - [ ] No duplicate copies of matching logic outside `listings/matcher.py` (`norm_text`, `find_matches_for_property`, `find_matches_for_request`) — that file plus `listings/signals.py` is the one canonical home
   - [ ] Arabic business-logic strings (e.g. "بيع"/"إيجار" purpose values, district-splitting on `-`) are preserved verbatim — don't "clean up" or re-encode Arabic text without asking, and don't silently change comparison logic (`icontains`, substring-both-ways district matching)
   - [ ] JWT/auth: no code reads or writes tokens to `localStorage`/`sessionStorage` on the frontend side — auth is httpOnly cookies via Next.js Route Handlers proxying to the Django JWT endpoints
   - [ ] Tests use Django's `TestCase`/`APIClient` (or fixtures/factories if the project later adds `factory_boy`), not ad-hoc object creation scattered through unrelated tests

4. **Report findings** organized by severity:
   - Critical (must fix) — e.g. missing `IsStaff`, numeric-price assumption, duplicated matcher logic
   - Warning (should fix) — e.g. N+1 queries, missing status codes
   - Suggestion (could improve) — e.g. adding ruff/mypy to the project, extracting a helper
