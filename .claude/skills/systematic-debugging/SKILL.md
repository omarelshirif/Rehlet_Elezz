---
name: systematic-debugging
description: Four-phase debugging methodology with root cause analysis for the Rehlet Elezz Django + DRF backend (and the Next.js frontend that proxies to it). Use when investigating bugs, fixing failing `manage.py test` runs, or troubleshooting unexpected behavior. Emphasizes NO FIXES WITHOUT ROOT CAUSE FIRST.
---

# Systematic Debugging for Rehlet Elezz

## Core Principle

**NO FIXES WITHOUT ROOT CAUSE FIRST**

Never apply patches that mask underlying problems. Understand WHY something fails before attempting to fix it. This matters especially in `listings/matcher.py` and the Arabic purpose-parsing logic ("بيع"/"إيجار") — a quick patch there can silently break matching for a class of listings.

## Four-Phase Framework

### Phase 1: Reproduce and Investigate

Before touching any code:

1. **Write a failing test** - Captures the bug behavior (`listings/tests.py`, using `django.test.TestCase`; there is no pytest-django installed yet — see the `pytest-django-patterns` skill for the current-vs-future state)
2. **Read error messages thoroughly** - Every word matters, especially DRF `ValidationError` detail dicts
3. **Examine recent changes** - `git diff`, `git log`
4. **Trace data flow** - Follow the call chain: view/API view -> serializer/form -> model -> `matcher.py` if matching is involved

```python
# Write a failing test first (listings/tests.py)
from django.test import TestCase
from django.contrib.auth.models import User
from listings.models import Property, PropertyRequest


class PropertyMatchBugTest(TestCase):
    def test_bug_reproduction(self):
        """Reproduces issue: matches not created when district has trailing dash."""
        prop = Property.objects.create(
            title="شقة تجريبية", city="الرياض", district="النرجس-",
            purpose="بيع", property_type="شقة",
        )
        req = PropertyRequest.objects.create(
            city="الرياض", district="النرجس", purpose="شراء", property_type="شقة",
        )
        # Currently failing / currently passing — state what you expect and run it
        self.assertTrue(prop.matches.exists())
```

### Phase 2: Isolate

Narrow down the problem:

```python
# Add strategic logging
import logging
logger = logging.getLogger(__name__)

def problematic_view(request):
    logger.debug("Method: %s", request.method)
    logger.debug("POST: %s", request.POST)
    logger.debug("User: %s (is_staff=%s)", request.user, getattr(request.user, "is_staff", None))
```

For the DRF layer, log inside the serializer's `validate()`/`create()` or the view's `perform_create`, and check `response.data` in a failing API test via `self.client.post(...)`.

### Phase 3: Identify Root Cause

- Read the full stack trace (Django shows the template/view/model frame that raised)
- Use `breakpoint()` to inspect state
- Check what assumptions are violated — a very common source of bugs in this codebase: **`Property.price_display` is a plain comma-formatted string, not a numeric field.** Anything that filters, sorts, or aggregates on price must parse it explicitly (e.g. strip commas/currency text and `int()`/`Decimal()` it) — never assume a clean numeric price column exists.

### Phase 4: Fix and Verify

1. Implement fix at the root cause
2. Run the reproduction test (should pass)
3. Run the full test suite: `venv\Scripts\python.exe manage.py test`
4. Verify manually with `venv\Scripts\python.exe manage.py runserver` if the bug is UI/API-visible

## Django/DRF Debug Tools

### Query Debugging

```python
# Log all SQL queries (add to LOGGING in Rehlet_Elezz/settings.py)
LOGGING = {
    "version": 1,
    "loggers": {
        "django.db.backends": {"level": "DEBUG", "handlers": ["console"]},
    },
}
```

```python
# Count queries in a test
from django.test.utils import CaptureQueriesContext
from django.db import connection

def test_no_n_plus_one(self):
    with CaptureQueriesContext(connection) as ctx:
        list(Property.objects.select_related("owner", "manager"))
    self.assertLessEqual(len(ctx), 2)
```

### Python Debugger

```python
def problematic_view(request):
    breakpoint()  # Execution stops here
    # Commands: n(ext), s(tep), c(ontinue), p var, q(uit)
```

```powershell
venv\Scripts\python.exe manage.py test --pdb  # if a pdb-on-failure plugin is later added; otherwise add breakpoint() manually
```

### Migration Issues

```powershell
venv\Scripts\python.exe manage.py showmigrations
venv\Scripts\python.exe manage.py migrate listings 0001 --fake
```

### Debugging the DRF API layer

```powershell
# Hit an endpoint directly and inspect the raw response
venv\Scripts\python.exe manage.py shell
>>> from rest_framework.test import APIClient
>>> c = APIClient()
>>> r = c.get('/api/properties/')
>>> r.status_code, r.data
```

- Check `listings/api/permissions.py` — the `IsStaff` permission is the only gate for employee-only endpoints. If an endpoint that should be staff-only returns data to an unauthenticated/non-staff request, that's a **regression of a real bug this project already had once** (older template-based views weren't consistently permission-gated). Treat any missing `IsStaff` on an employee endpoint as a critical finding, not a style nit.
- JWT auth is `djangorestframework-simplejwt`. If a request gets a 401 unexpectedly, check `SIMPLE_JWT` lifetime settings in `Rehlet_Elezz/settings.py` and whether the Next.js Route Handler proxy is forwarding the `Authorization: Bearer <token>` header (the frontend never stores JWTs in `localStorage` — it uses httpOnly cookies set by Next.js Route Handlers, so a missing/expired cookie shows up as a 401 from Django with no client-visible token to inspect).

### Debugging the Next.js -> Django proxy

TODO: once `frontend/` exists, document the actual Route Handler paths here (e.g. `frontend/app/api/**/route.ts`). For now: the frontend never talks to Django directly from the browser — every authenticated request goes through a Next.js Route Handler that reads the httpOnly cookie, attaches the JWT as `Authorization: Bearer`, and forwards to `/api/...` on Django. If data isn't showing up client-side, check (in order): does the Route Handler forward the cookie correctly, does `CORS_ALLOWED_ORIGINS` in `settings.py` include the frontend origin, does Django return the expected JSON shape.

## Checklist

Before claiming fixed:

- [ ] Root cause identified
- [ ] Reproduction test passes
- [ ] Full test suite passes (`venv\Scripts\python.exe manage.py test`)
- [ ] `venv\Scripts\python.exe manage.py check` has no warnings
- [ ] Arabic domain logic (purpose parsing, district matching) was not "cleaned up" without checking with the user first

## Red Flags

Stop if you're thinking:
- "Quick fix now, investigate later"
- "One more attempt" (after 3+ failures)
- "This should work" (without understanding why)
- "I'll just reimplement matching logic here" — matching has exactly one canonical home: `listings/matcher.py` (`norm_text`, `find_matches_for_property`, `find_matches_for_request`), wired into `listings/signals.py`. Never add a second copy in a view, serializer, or management command.

Three consecutive failed fixes = architectural problem. Stop and discuss.

## Integration with Other Skills

- **pytest-django-patterns**: Write reproduction tests (currently via `manage.py test`, `django.test.TestCase`)
- **django-models**: Debug QuerySet issues on `Property`/`PropertyRequest`/`PropertyMatch`
- **code-quality**: Run the manual checklist after a fix lands
