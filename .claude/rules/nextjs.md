---
paths:
  - "frontend/app/**"
---

# Next.js App Router Standards (Rehlet Elezz frontend)

Applies to `frontend/app/` (Next.js 16.3, App Router, React 19, Tailwind 4). Read `frontend/AGENTS.md` first: this Next.js differs from older versions, and its own docs are in `frontend/node_modules/next/dist/docs/`.

The root layout (`app/layout.tsx`) sets `lang="ar" dir="rtl"` and loads IBM Plex Sans Arabic through `next/font/google` as the one family for everything — this isn't optional per-page styling, it's the whole app's default direction and face.

What the frontend really has, so a review doesn't flag what isn't there: no `zod` or any validation library, no test runner, no `middleware.ts`/`proxy.ts`. Dependencies are `next`, `react`, `react-dom` only.

## Server vs Client Components

### Default to Server Components
- Components are Server Components by default
- Only add `'use client'` when needed for:
  - Event handlers (onClick, onChange)
  - Browser APIs (localStorage, window) — note: never use `localStorage` for auth tokens regardless
  - React hooks (useState, useEffect)
  - Third-party client libraries

### Client Component Boundaries
```tsx
// Good - minimal client boundary
// app/(public)/properties/[id]/page.tsx (Server Component)
import { InquiryForm } from './InquiryForm'

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const property = await fetch(`${process.env.API_BASE_URL}/api/properties/${id}/`).then(r => r.json())
  return (
    <div dir="rtl">
      <h1>{property.title}</h1>
      <InquiryForm propertyId={property.id} />
    </div>
  )
}

// InquiryForm.tsx
'use client'
export function InquiryForm({ propertyId }: { propertyId: number }) {
  const [state, setState] = useState()
  // ...
}
```

## Data Fetching

### Server Components — public data (safe to call Django directly, server-to-server)
```tsx
export default async function PropertiesPage() {
  const data = await fetch(`${process.env.API_BASE_URL}/api/properties/`, {
    next: { revalidate: 3600 } // Cache for 1 hour
  }).then(r => r.json())
  return <PropertyGrid properties={data.results} />
}
```

### Server Components — authenticated data (must go through the Route Handler proxy or attach the cookie's token manually)
```tsx
import { cookies } from 'next/headers'

export default async function EmployeeDashboardPage() {
  // The cookie names are `access` and `refresh` (lib/auth-cookies.ts); lib/api-server.ts
  // wraps this, with the refresh on a 401. Use it rather than reading the cookie by hand.
  const token = (await cookies()).get('access')?.value
  const data = await fetch(`${process.env.API_BASE_URL}/api/employee/dashboard/`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
  }).then(r => r.json())
  return <Dashboard data={data} />
}
```

### Caching Strategies
```tsx
// Static/public listing data (cached, periodically revalidated)
fetch(url, { next: { revalidate: 3600 } })

// Staff/authenticated data (always fresh, never cached across users)
fetch(url, { cache: 'no-store' })
```

## Route Handlers

### API Route Structure — proxy to Django, not a database-backed endpoint
```ts
// app/api/properties/route.ts
import { NextRequest, NextResponse } from 'next/server'

export async function GET(request: NextRequest) {
  const djangoRes = await fetch(`${process.env.API_BASE_URL}/api/properties/`)
  return NextResponse.json(await djangoRes.json(), { status: djangoRes.status })
}
```

### Validate Input by Hand
No validation library is installed (no `zod`), and Django's serializers are what decides whether data is valid. A Route Handler checks only what it uses itself before forwarding: that the body is JSON, and that an id in the path is a number.
```ts
export async function POST(request: NextRequest) {
  const body: unknown = await request.json().catch(() => null)
  if (typeof body !== 'object' || body === null) {
    return NextResponse.json({ detail: 'البيانات غير صالحة' }, { status: 400 })
  }

  // forward to Django, which validates the fields and answers with its own errors
}
```

## File Conventions

| File | Purpose |
|------|---------|
| `page.tsx` | Route UI |
| `layout.tsx` | Shared layout (root layout sets `lang="ar" dir="rtl"`) |
| `loading.tsx` | Loading UI |
| `error.tsx` | Error boundary |
| `not-found.tsx` | 404 page |
| `route.ts` | Django API proxy endpoint |
| `template.tsx` | Re-rendered layout |
| `default.tsx` | Parallel route fallback |

## Forbidden Patterns

- Using `getServerSideProps` / `getStaticProps` (Pages Router)
- Fetching in Client Components when a Server Component works
- Missing error boundaries
- Missing loading states
- Exposing a secret as `NEXT_PUBLIC_*` (the server reads `API_BASE_URL`; `NEXT_PUBLIC_API_BASE_URL` exists only for the two public forms that call Django from the browser)
- Not using `next/image` for images
- Loading a font any other way than `next/font` (the family is IBM Plex Sans Arabic)
- A page that omits `dir="rtl"` inheritance (check it isn't accidentally overridden to `ltr`)
