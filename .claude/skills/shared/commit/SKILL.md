---
name: commit
description: Create a well-formatted conventional commit with proper message, for either the Django backend or the Next.js frontend side of this repo
user-invocable: true
argument-hint: [commit type or description]
allowed-tools: Bash
---

Create a git commit following conventional commits specification. This repo (`D:\Projects\Rehlet Elezz\Rehlet_Elezz`) holds both the Django backend (`listings/`, `Rehlet_Elezz/`) and, once scaffolded, the Next.js frontend (`frontend/`) — scope the commit type to whichever side actually changed.

## Commit Types
- `feat`: New feature
- `fix`: Bug fix
- `refactor`: Code refactoring
- `test`: Adding tests
- `docs`: Documentation
- `style`: Formatting (no code change)
- `perf`: Performance improvement
- `chore`: Maintenance tasks

## Process

1. Run `git status` to see changes
2. Run `git diff --staged` to review staged changes — double check nothing under `venv/`, `db.sqlite3`, `media/`, or `dealapp_images/` is accidentally staged
3. If no staged changes, suggest files to stage
4. Generate commit message based on changes:
   - Use conventional commit format: `type(scope): description` — good scopes here: `listings`, `api`, `matcher`, `frontend`, `auth`
   - Keep subject line under 72 characters
   - Use imperative mood ("add" not "added")
   - Include body for complex changes

## Commit Message Format

```
type(scope): short description

[optional body with more details]

[optional footer with breaking changes or issue references]
```

## Examples

```bash
# Backend feature
git commit -m "feat(api): add IsStaff-gated employee properties endpoint"

# Backend bug fix
git commit -m "fix(matcher): handle trailing dash in district split"

# Frontend feature (once frontend/ exists)
git commit -m "feat(frontend): add RTL property search page"

# Frontend auth
git commit -m "feat(auth): proxy Django JWT login through httpOnly cookie route handler"
```

If argument provided: $ARGUMENTS
