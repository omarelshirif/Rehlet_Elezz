---
name: pytest-django-patterns
description: Testing patterns for the `listings` app. IMPORTANT — pytest-django is NOT installed in this project yet; the current reality is Django's built-in `manage.py test` / `TestCase`. Use this skill when writing tests today (via `manage.py test`), and as a reference for what to adopt if/when pytest-django is added later.
---

# Testing Patterns (Rehlet Elezz)

## Current reality vs. future option — read this first

`requirements.txt` has **no `pytest`, no `pytest-django`, no `factory_boy`**. There is a stub `listings/tests.py` (currently empty of real tests). Today, tests are written with Django's built-in test framework:

```powershell
venv\Scripts\python.exe manage.py test              # all tests
venv\Scripts\python.exe manage.py test listings      # just the listings app
venv\Scripts\python.exe manage.py test listings.tests.SomeTestCase.test_something
```

Everything below marked "**(pytest-django, future)**" describes patterns to adopt *if and when* pytest-django is added to this project — don't write code today that imports `pytest` or uses `@pytest.mark.django_db`, since that dependency isn't installed and `manage.py test` won't pick up bare pytest-style test functions reliably. If the user asks to add pytest-django, that's a `requirements.txt` change + `pytest.ini`/`pyproject.toml` setup — flag it as a separate step, don't silently assume it's there.

## TDD Workflow (RED-GREEN-REFACTOR)

**Always follow this cycle, regardless of test runner:**

1. **RED**: Write a failing test first that describes desired behavior
2. **GREEN**: Write minimal code to make the test pass
3. **REFACTOR**: Clean up code while keeping tests green
4. **REPEAT**: Never write production code without a failing test

**Critical rule**: If implementing a feature or fixing a bug in `listings/`, write the test in `listings/tests.py` BEFORE touching production code.

## Today: `django.test.TestCase` Patterns

```python
# listings/tests.py
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from listings.models import Customer, Property, PropertyRequest


class PropertyModelTests(TestCase):
    def setUp(self):
        self.owner = Customer.objects.create(name="أحمد", phone="0500000001", customer_type="owner")

    def test_str_returns_title(self):
        prop = Property.objects.create(title="شقة في الرياض", owner=self.owner)
        self.assertEqual(str(prop), "شقة في الرياض")


class PropertyMatchingTests(TestCase):
    def test_match_created_on_request_creation(self):
        Property.objects.create(
            title="فيلا", city="الرياض", district="النرجس", purpose="بيع", property_type="فيلا",
        )
        req = PropertyRequest.objects.create(
            city="الرياض", district="النرجس", purpose="شراء", property_type="فيلا",
        )
        self.assertTrue(req.matches.exists())  # adjust related_name to match PropertyMatch's FK


class StaffOnlyApiTests(TestCase):
    """Example pattern for testing listings/api/ views once they're wired to urls.py."""

    def setUp(self):
        self.client = APIClient()
        self.staff_user = User.objects.create_user("staff1", password="pw", is_staff=True)
        self.regular_user = User.objects.create_user("user1", password="pw", is_staff=False)

    def test_employee_endpoint_rejects_non_staff(self):
        self.client.force_authenticate(user=self.regular_user)
        response = self.client.get("/api/employee/some-endpoint/")
        self.assertEqual(response.status_code, 403)

    def test_employee_endpoint_allows_staff(self):
        self.client.force_authenticate(user=self.staff_user)
        response = self.client.get("/api/employee/some-endpoint/")
        self.assertIn(response.status_code, (200, 404))  # 404 only if the URL doesn't exist yet
```

### Database Access

- No special marker needed with `TestCase` — every test method runs inside a transaction that rolls back automatically
- Use `TransactionTestCase` only if you specifically need to test transaction behavior (e.g. signal side effects that themselves depend on commit)

### Test Organization

Keep it flat for now, mirroring the small app:
```
listings/
└── tests.py     # grows into a few TestCase classes; split into tests/ package only if it gets large
```

### What to Test

- **Models**: `__str__`, any future model methods, `PropertyMatch` creation via signals
- **Matcher**: `norm_text()` edge cases (RTL marks, empty strings), `find_matches_for_property`/`find_matches_for_request` district-overlap logic — this is the highest-value place for tests since it's real business logic
- **Views/API views**: status codes, `IsStaff` enforcement, correct serializer used for list vs detail
- **Price parsing**: whenever code parses `price_display`, test it against realistic comma-formatted strings and malformed/empty input

## Common Pitfalls

- **Assuming pytest fixtures/markers work** — they don't here yet; stick to `TestCase.setUp()`
- **Testing framework code** — don't test Django's ORM or DRF's serializer validation itself; test YOUR logic (matcher, price parsing, permission gating)
- **Skipping TDD** — writing tests after code means tests follow implementation, missing edge cases (especially in Arabic string matching, where edge cases are easy to miss)
- **Forgetting `IsStaff` tests** — every new employee-only endpoint needs both an "allowed for staff" and "rejected for non-staff/anonymous" test

## (pytest-django, future) If this project later adds pytest-django

**In `pyproject.toml` or `pytest.ini`:**
```ini
[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "Rehlet_Elezz.settings"
python_files = ["test_*.py"]
addopts = ["--reuse-db", "-ra"]
```

Then patterns like `@pytest.mark.django_db`, Factory Boy factories (`PropertyFactory()`), and `pytest tests/apps/listings/` become available. Don't write code assuming this today — TODO: revisit this skill once/if pytest-django lands in `requirements.txt`.

## Integration with Other Skills

- **systematic-debugging**: When fixing bugs, write a failing `TestCase` first to reproduce
- **django-models**: Test custom QuerySet/manager methods, `PropertyMatch` creation
- **code-quality**: Run `manage.py test` as part of the quality checklist
