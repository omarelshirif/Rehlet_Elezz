# Third-Party Notices

The following skills and agent were adapted from [waldencui/claude-code-django](https://github.com/waldencui/claude-code-django) (MIT License, Copyright (c) 2026 Walden Cui), rewritten to reference this project's actual layout (`listings` app, `manage.py test`, no ruff/pyright/pytest installed) and to bake in known gotchas specific to this codebase (the `Property.price_display` string-not-numeric field, the single canonical home for matching logic in `listings/matcher.py`, and the `IsStaff` permission requirement for employee-only endpoints):

- `skills/systematic-debugging/`
- `skills/code-quality/`
- `skills/docs-sync/`
- `skills/pr-review/`
- `skills/pr-summary/`
- `skills/worktree-commit-merge/` (kept close to the original — already framework-agnostic; added project-specific caution about `db.sqlite3`/`venv`/`media`)
- `skills/django-models/`
- `skills/pytest-django-patterns/` (heavily adapted — the source assumed pytest-django is installed; this project currently uses `manage.py test` only, so the skill documents that as the present reality and pytest-django as a future option)
- `agents/code-reviewer.md` (the Django/DRF backend reviewer)

The following agents/skills were adapted from [martinacostadev/claude-react-agents](https://github.com/martinacostadev/claude-react-agents) (MIT License, Copyright (c) 2025), taking only the framework-agnostic (`shared/`) and Next.js-specific (`web/`) portions — none of the `mobile/` (Expo/React Native) content was used, since this project has no mobile app:

- `agents/shared/architect.md` (rewritten with this project's actual backend/frontend split and migration sequencing, in place of generic Next.js/Expo project-structure templates)
- `agents/shared/code-reviewer.md` (the Next.js/React frontend reviewer, adapted for the httpOnly-cookie auth contract and RTL requirements)
- `agents/shared/refactorer.md`
- `agents/shared/tester.md`
- `agents/web/nextjs-developer.md`
- `agents/web/api-developer.md` (heavily adapted — the source assumed a database-backed API with Prisma/Drizzle/next-auth; this project's Route Handlers are a pure proxy/BFF layer in front of the existing Django REST API, with no direct database access and no NextAuth)
- `skills/shared/commit/`
- `skills/shared/review/`
- `skills/shared/test/`
- `skills/web/new-page/`
- `skills/web/new-api/`
- `skills/web/new-component/`
- `rules/typescript.md`, `rules/react.md`, `rules/security.md`, `rules/testing.md`, `rules/nextjs.md` (light adaptation — reference material, paths scoped to `frontend/`, examples updated to this project's domain and auth model)

All of the above are placeholders in places where content depends on the `frontend/` Next.js app, which is being scaffolded in a separate, parallel workstream and did not exist at the time these files were written — those sections are marked `TODO` and should be revisited once `frontend/package.json` and the App Router tree exist.

Original MIT License terms apply to the reused portions.
