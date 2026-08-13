---
name: django-models
description: Django model design patterns for the `listings` app (Customer, Property, PropertyRequest, PropertyImage, Inquiry, PropertyMatch) emphasizing fat models/thin views, QuerySet optimization, and keeping matching/business logic in its one canonical place. Use when designing models, optimizing queries, implementing business logic, or working with the ORM in this project.
---

# Django Model Patterns (Rehlet Elezz / `listings`)

## Core Philosophy: Fat Models, Thin Views (and Thin Serializers)

**Business logic belongs in models and `listings/matcher.py`, not views or DRF serializers.** Views/API views orchestrate workflows; models implement domain behavior. This principle creates testable, reusable code that stays maintainable as the DRF API and Next.js frontend grow around it.

**Good**: Model methods/manager methods handle business rules, state transitions, validation
**Bad**: Views or serializers contain if/else logic for domain rules, calculate derived values inline

## This app's models

- `Customer` — `customer_type` choices (`owner`/`buyer`/`tenant`/`agent`), `phone` unique
- `Property` — the core listing. `purpose` is free text holding "بيع"/"إيجار" (sale/rent); `price_display` is a **`CharField`, not numeric** (see below); `district`/`city`/`property_type` drive matching
- `PropertyRequest` — customer-side demand record; `REQUEST_TYPE_CHOICES` includes `'إيجار'`; `district` can hold multiple districts separated by `-`
- `PropertyImage` — related images, has a `get_url()` helper used by `listings/api/serializers.py`
- `Inquiry` — customer inquiry against a `Property`
- `PropertyMatch` — join row between `Property` and `PropertyRequest`, created by `listings/matcher.py`

## Field-Level Gotchas Specific to This Codebase

### `Property.price_display` is not numeric

It's `models.CharField(max_length=100, ...)`, storing comma-formatted display strings (e.g. `"1,250,000"`). **Any code that filters, sorts, or aggregates by price must explicitly parse it** (strip commas/currency text, then `int()`/`Decimal()`). Never write `Property.objects.filter(price_display__gte=500000)` or similar — it will silently do lexicographic string comparison, not numeric comparison. If you need real numeric filtering (e.g. a `min_price`/`max_price` DRF filter), either add a proper numeric field via migration, or parse in Python at query time — don't assume a clean numeric column exists.

### Arabic business logic — preserve verbatim

The "بيع" (sale) / "إيجار" (rent) purpose values, and the district-splitting-on-`-` logic in `listings/matcher.py`, are real domain logic already validated against real data. When refactoring code that touches `purpose`, `district`, or other Arabic-valued fields:
- Don't "clean up" the string comparisons (e.g. `icontains`, substring-both-ways matching) without asking — they were written to tolerate real-world data variance (e.g. RTL marks stripped by `norm_text`, partial district name overlap)
- Don't re-encode or "normalize" Arabic text beyond what `norm_text()` already does
- If a change to this logic is genuinely needed, confirm with the user first — it's a business rule, not incidental code

## Matching logic has ONE canonical home

`listings/matcher.py` (`norm_text`, `find_matches_for_property`, `find_matches_for_request`), wired into `listings/signals.py` via `post_save` on `Property` and `PropertyRequest`. **Never reintroduce a second copy** of this logic in a view, a DRF serializer's `create()`, a management command, or the future frontend. If new code needs matching, call into `listings/matcher.py`.

## Query Optimization: Avoid N+1 Queries

### The Golden Rules
1. **select_related()**: For `Property.owner`, `Property.manager`, `Property.final_customer`, `PropertyMatch.request`/`PropertyMatch.property` (all ForeignKey — creates SQL JOIN)
2. **prefetch_related()**: For `Property.images` (reverse FK from `PropertyImage`) — used already in `PropertySerializer.get_main_image`, watch for callers that iterate a queryset of properties and call `.images.first()` per-object without prefetching
3. **only()/defer()**: Load specific fields when listing many `Property` rows for the API's list endpoint (avoid pulling `description`/`features` TextFields for list views)
4. **.exists()** instead of `if queryset:`, **.count()** instead of `len(queryset)`

```python
# Bad - N+1 queries
for prop in Property.objects.all():
    print(prop.owner.name)  # Query per property!

# Good - single query
for prop in Property.objects.select_related("owner", "manager").prefetch_related("images"):
    print(prop.owner.name if prop.owner else None)
```

## Managers vs QuerySets

Use custom QuerySet classes for chainable, testable query logic (e.g. a `PropertyQuerySet.for_sale()` / `.for_rent()` that reads `purpose`, or `.in_city(city)`). Attach via `objects = PropertyQuerySet.as_manager()`. Prefer this over ad-hoc `.filter()` chains repeated across `listings/views.py` and `listings/api/views.py`.

## Signals: Use Sparingly, But This Is a Legitimate Use

`listings/signals.py` uses `post_save` to trigger matching on `Property`/`PropertyRequest` creation. This is an accepted use of signals here (decoupling model creation from matching side-effects) — don't "simplify" it into inline calls inside every place a `Property`/`PropertyRequest` might be created (views, DRF serializers, admin, management commands, fixtures) since that would fragment the single trigger point. If a new creation path bypasses `save()` (e.g. `bulk_create`), be aware signals won't fire — call `find_matches_for_property`/`find_matches_for_request` explicitly in that case.

## Migrations

### Workflow
```powershell
venv\Scripts\python.exe manage.py makemigrations listings
venv\Scripts\python.exe manage.py migrate
```
- Review generated migration files before applying
- Migrations should be reversible when possible

### Data Migrations
Create with `venv\Scripts\python.exe manage.py makemigrations listings --empty`. Use `apps.get_model()` to access models (not direct imports). Write both forward and reverse operations.

## DRF Serializer Alignment (`listings/api/serializers.py`)

The API layer already has `CustomerSerializer`, `PropertyImageSerializer`, `PropertySerializer` (list, lighter), `PropertyDetailSerializer` (detail, includes nested `images`/`owner`). Keep this split: list serializers stay lean (avoid heavy TextFields, avoid N+1), detail serializers can nest related objects. Don't duplicate model-level computed values (like the main image lookup) outside the serializer/model — keep `get_main_image`/`get_url` as the single source.

## Anti-Patterns to Avoid

### Query Anti-Patterns
- Iterating `Property`/`PropertyRequest` querysets and accessing `.owner`/`.manager`/`.images` without `select_related()`/`prefetch_related()`
- Using `if queryset:` instead of `.exists()`
- Assuming `price_display` sorts/filters correctly as-is

### Design Anti-Patterns
- Business/matching logic in views or serializers instead of `listings/matcher.py`
- A second, drifted copy of `norm_text()` or district-matching logic anywhere else
- New `IsAuthenticated`-only views for endpoints that should be staff-only — use `IsStaff` from `listings/api/permissions.py`

## Integration

Works with:
- **pytest-django-patterns**: Model/QuerySet testing via `manage.py test` today; factory-based testing if `factory_boy`/pytest-django are added later
- **systematic-debugging**: When a match doesn't appear, trace through `signals.py` -> `matcher.py` -> `PropertyMatch.objects.get_or_create`
