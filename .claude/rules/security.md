---
paths:
  - "frontend/**/*.ts"
  - "frontend/**/*.tsx"
---

# Security Standards (Rehlet Elezz frontend)

Applies to `frontend/`. The backend equivalent (permission gaps, `IsStaff`) is covered in `.claude/agents/code-reviewer.md`.

What is and isn't installed: there is no `zod`, no `dompurify`, no `middleware.ts`/`proxy.ts` and no session library. The examples below are written for what the code has.

## Input Validation

### Validate User Input
Django's serializers are the one place that decides whether data is valid; the frontend has no validation library. A Route Handler checks by hand only what it uses itself (the body is an object, a path id is a number) and forwards the rest, and the form shows Django's own error for each field.
```ts
const id = Number(params.id)
if (!Number.isInteger(id) || id <= 0) {
  return NextResponse.json({ detail: 'المعرّف غير صالح' }, { status: 400 })
}
```

### Sanitize Output
```tsx
// Good - React escapes by default
<div>{property.title}</div>

// DANGEROUS - avoid unless absolutely necessary
<div dangerouslySetInnerHTML={{ __html: sanitizedHtml }} />

// Nothing in the project uses dangerouslySetInnerHTML, and no sanitizer is installed:
// adding one is a new dependency to agree on first, not a quiet import.
```

## Authentication & Authorization — this project's actual contract

This project does **not** use NextAuth or any session library. Auth is: Django issues a JWT pair (`djangorestframework-simplejwt`), a Next.js Route Handler receives it and stores it in two **httpOnly cookies** named `access` and `refresh` (`frontend/lib/auth-cookies.ts`), and every subsequent authenticated call goes through a Route Handler or a Server Component that reads the cookie and forwards `Authorization: Bearer <token>` to Django (`frontend/lib/api-server.ts`). **Never store the JWT in `localStorage`/`sessionStorage`, never return it in a JSON body to client code, never read it in a Client Component.**

### Protect Routes
There is no middleware. A page under `app/employee` or `app/(public)/account` asks Django for its data on the server through `lib/api-server.ts`, and a 401 or 403 from Django is what sends the visitor to the sign-in page. A new protected page does the same; it does not decide by itself who is signed in.

### Check Permissions

Staff-only checks are ultimately Django's job (`IsStaff` in `listings/api/permissions.py`). The frontend should treat a 403 from a proxied Django call as authoritative, not try to independently re-derive "is this user staff" from client state:

```ts
export async function fetchEmployeeData(token: string) {
  const res = await fetch(`${process.env.API_BASE_URL}/api/employee/dashboard/`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  if (res.status === 403) {
    throw new ForbiddenError() // trust Django's IsStaff decision
  }
  return res.json()
}
```

## Secrets Management

### Environment Variables
```ts
// Good - server-side only
const apiBase = process.env.API_BASE_URL // Not exposed to client

// Visible in the browser bundle: only ever an address, never a key or a token.
// NEXT_PUBLIC_API_BASE_URL exists for the two public forms that call Django from the browser.
const publicApiBase = process.env.NEXT_PUBLIC_API_BASE_URL
```

### Never Commit Secrets
- Use `.env.local` for local development (mirrors the backend's `.env`/`.env.example` pattern already in this repo's root)
- Add `.env*` to `.gitignore` (except `.env.example`)
- Use secret management for production

## API Security (Route Handler proxy layer)

### CORS

CORS is configured on the Django side (`CORS_ALLOWED_ORIGINS` in `Rehlet_Elezz/settings.py`, driven by the `FRONTEND_ORIGIN` env var) — the Next.js Route Handlers call Django server-to-server, so browser CORS mostly doesn't apply to that hop. Don't add a redundant/looser CORS config in `next.config.js` that would widen access beyond what Django already permits.

### Rate Limiting

If public endpoints (property search, inquiry submission) need rate limiting, prefer implementing it once on the Django side rather than duplicating logic in every Route Handler — flag this as a backend decision if it comes up, don't silently add a frontend-only rate limiter that gives a false sense of protection.

## Forbidden Patterns

- Storing passwords or JWTs in plain text or in client-readable storage
- Using `eval()` or `new Function()`
- SQL/NoSQL injection vulnerabilities (not directly applicable here since the frontend has no DB — applies to the Django side)
- Exposing Django stack traces to the browser (Route Handlers should translate 500s into a generic message, not pass through `DEBUG=True` tracebacks)
- Hardcoded secrets in code
- Disabling HTTPS in production
- Using outdated dependencies with known vulnerabilities
- Logging sensitive data (passwords, tokens, PII)

## Security Checklist

- [ ] Input is validated by Django, and its field errors reach the form
- [ ] Output encoding/sanitization
- [ ] Auth cookie is httpOnly, secure, sameSite
- [ ] Staff-only data trusts Django's `IsStaff` decision, not client-side role checks alone
- [ ] `NEXT_PUBLIC_*` never used for anything secret (only the API's address, for the public forms)
- [ ] No JWT ever appears in a response body, log line, or client-side storage
- [ ] Security headers configured
