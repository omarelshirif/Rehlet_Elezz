---
paths:
  - "frontend/**/*.ts"
  - "frontend/**/*.tsx"
---

# Security Standards (Rehlet Elezz frontend)

Applies to `frontend/` once it's scaffolded. The backend equivalent (permission gaps, `IsStaff`) is covered in `.claude/agents/code-reviewer.md`.

## Input Validation

### Always Validate User Input
```ts
import { z } from 'zod'

// Define strict schemas mirroring what Django's serializers will accept
const propertyRequestSchema = z.object({
  city: z.string().min(1).max(100),
  district: z.string().min(1).max(100),
  purpose: z.enum(['شراء', 'إيجار']),
  property_type: z.string().min(1).max(100),
})

// Validate before forwarding to a Django-proxying Route Handler
const result = propertyRequestSchema.safeParse(input)
if (!result.success) {
  throw new ValidationError(result.error)
}
```

### Sanitize Output
```tsx
// Good - React escapes by default
<div>{property.title}</div>

// DANGEROUS - avoid unless absolutely necessary
<div dangerouslySetInnerHTML={{ __html: sanitizedHtml }} />

// If you must use dangerouslySetInnerHTML
import DOMPurify from 'dompurify'
const sanitized = DOMPurify.sanitize(userHtml)
```

## Authentication & Authorization — this project's actual contract

This project does **not** use NextAuth or any session library. Auth is: Django issues a JWT pair (`djangorestframework-simplejwt`) at `/api/token/`, a Next.js Route Handler receives it and stores it in an **httpOnly cookie**, and every subsequent authenticated call goes through a Route Handler that reads the cookie and forwards `Authorization: Bearer <token>` to Django. **Never store the JWT in `localStorage`/`sessionStorage`, never return it in a JSON body to client code, never read it in a Client Component.**

### Protect Routes
```ts
// Next.js middleware
import { NextResponse } from 'next/server'
import type { NextRequest } from 'next/server'

export function middleware(request: NextRequest) {
  const token = request.cookies.get('access_token')

  if (!token && request.nextUrl.pathname.startsWith('/dashboard')) {
    return NextResponse.redirect(new URL('/login', request.url))
  }

  return NextResponse.next()
}

export const config = {
  matcher: '/dashboard/:path*',
}
```

### Check Permissions

Staff-only checks are ultimately Django's job (`IsStaff` in `listings/api/permissions.py`). The frontend should treat a 403 from a proxied Django call as authoritative, not try to independently re-derive "is this user staff" from client state:

```ts
export async function fetchEmployeeData(token: string) {
  const res = await fetch(`${process.env.DJANGO_API_URL}/api/employee/dashboard/`, {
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
const djangoApiUrl = process.env.DJANGO_API_URL // Not exposed to client

// Bad - exposed to client
const djangoApiUrl = process.env.NEXT_PUBLIC_DJANGO_API_URL // Visible in browser bundle

// Validate env vars at startup
import { z } from 'zod'

const envSchema = z.object({
  DJANGO_API_URL: z.string().url(),
})

export const env = envSchema.parse(process.env)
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

- [ ] Input validation on all user data (Zod)
- [ ] Output encoding/sanitization
- [ ] Auth cookie is httpOnly, secure, sameSite
- [ ] Staff-only data trusts Django's `IsStaff` decision, not client-side role checks alone
- [ ] `NEXT_PUBLIC_*` never used for anything secret (API base URL server-only unless deliberately public)
- [ ] No JWT ever appears in a response body, log line, or client-side storage
- [ ] Security headers configured
