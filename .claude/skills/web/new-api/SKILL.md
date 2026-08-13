---
name: new-api
description: Create a new Next.js Route Handler that proxies to the Django REST API for the Rehlet Elezz frontend (frontend/, once it exists). This is a proxy/BFF route, not a database-backed endpoint — there is no Prisma/Drizzle here.
user-invocable: true
argument-hint: [route path, e.g., "properties" or "employee/requests/[id]"]
allowed-tools: Write, Read, Glob
---

Create a new Next.js Route Handler following this project's proxy pattern: the handler validates input, attaches auth from the httpOnly cookie when needed, forwards to the Django `/api/` endpoint, and returns Django's response (or a translated error).

TODO: this assumes `frontend/app/api/` exists. Confirm the actual base path and the real Django endpoint shape (`listings/api/urls.py`, `listings/api/serializers.py`) once `frontend/` is scaffolded and the DRF URLs are finalized.

## Arguments
Route path: $ARGUMENTS

## Process

1. **Parse Route**
   - Determine the matching Django endpoint under `/api/` (check `listings/api/urls.py`)
   - Determine whether it's public (no auth) or staff-only (needs the cookie -> Bearer token forward, and Django's `IsStaff` will 403 non-staff)
   - Identify dynamic parameters

2. **Create Files**
   - `route.ts` - Route handler
   - (optional) a shared Zod schema if the same shape is validated in multiple places

## File Templates

### route.ts (Collection, public — /api/properties)
```ts
import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'

const querySchema = z.object({
  page: z.coerce.number().min(1).default(1),
  city: z.string().optional(),
  purpose: z.enum(['بيع', 'إيجار']).optional(),
})

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url)
  const parsed = querySchema.safeParse(Object.fromEntries(searchParams))
  if (!parsed.success) {
    return NextResponse.json({ error: 'معايير بحث غير صالحة' }, { status: 400 })
  }

  const upstream = new URL(`${process.env.DJANGO_API_URL}/api/properties/`)
  Object.entries(parsed.data).forEach(([k, v]) => v !== undefined && upstream.searchParams.set(k, String(v)))

  const djangoRes = await fetch(upstream, { next: { revalidate: 60 } })
  if (!djangoRes.ok) {
    return NextResponse.json({ error: 'تعذر تحميل العقارات' }, { status: djangoRes.status })
  }

  return NextResponse.json(await djangoRes.json())
}
```

### route.ts (Collection, staff-only — /api/employee/requests)
```ts
import { NextRequest, NextResponse } from 'next/server'
import { cookies } from 'next/headers'
import { z } from 'zod'

const createRequestSchema = z.object({
  city: z.string().min(1),
  district: z.string().min(1),
  purpose: z.enum(['شراء', 'إيجار']),
  property_type: z.string().min(1),
})

export async function POST(request: NextRequest) {
  const token = (await cookies()).get('access_token')?.value
  if (!token) {
    return NextResponse.json({ error: 'غير مصرح' }, { status: 401 })
  }

  const parsed = createRequestSchema.safeParse(await request.json())
  if (!parsed.success) {
    return NextResponse.json(
      { error: 'بيانات غير صالحة', details: parsed.error.flatten() },
      { status: 400 }
    )
  }

  const djangoRes = await fetch(`${process.env.DJANGO_API_URL}/api/employee/requests/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify(parsed.data),
  })

  // Django's IsStaff permission will 403 non-staff tokens — pass that straight through.
  return NextResponse.json(await djangoRes.json(), { status: djangoRes.status })
}
```

### route.ts (Single Item — /api/properties/[id])
```ts
import { NextRequest, NextResponse } from 'next/server'

interface RouteParams {
  params: Promise<{ id: string }>
}

export async function GET(request: NextRequest, { params }: RouteParams) {
  const { id } = await params

  const djangoRes = await fetch(`${process.env.DJANGO_API_URL}/api/properties/${id}/`)
  if (djangoRes.status === 404) {
    return NextResponse.json({ error: 'العقار غير موجود' }, { status: 404 })
  }
  if (!djangoRes.ok) {
    return NextResponse.json({ error: 'حدث خطأ' }, { status: djangoRes.status })
  }

  return NextResponse.json(await djangoRes.json())
}
```

## Checklist
- [ ] Created `route.ts` with proper handlers, matching an actual (or clearly TODO-marked target) Django endpoint
- [ ] Added Zod validation for any input before forwarding to Django
- [ ] Staff-only routes read the token from the httpOnly cookie and forward as `Authorization: Bearer` — never accept a token from the request body/query string
- [ ] Django's status codes (401/403/404/400) are passed through, not collapsed to 500
- [ ] No token ever appears in a JSON response body or log line
- [ ] Added proper TypeScript types matching the Django serializer's field names
