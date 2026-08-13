---
paths:
  - "frontend/app/**"
---

# Next.js App Router Standards (Rehlet Elezz frontend)

Applies to `frontend/app/` once it's scaffolded. Root layout must set `lang="ar" dir="rtl"` and load the Tajawal font — this isn't optional per-page styling, it's the whole app's default direction.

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
  const property = await fetch(`${process.env.DJANGO_API_URL}/api/properties/${id}/`).then(r => r.json())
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
  const data = await fetch(`${process.env.DJANGO_API_URL}/api/properties/`, {
    next: { revalidate: 3600 } // Cache for 1 hour
  }).then(r => r.json())
  return <PropertyGrid properties={data.results} />
}
```

### Server Components — authenticated data (must go through the Route Handler proxy or attach the cookie's token manually)
```tsx
import { cookies } from 'next/headers'

export default async function EmployeeDashboardPage() {
  const token = (await cookies()).get('access_token')?.value
  const data = await fetch(`${process.env.DJANGO_API_URL}/api/employee/dashboard/`, {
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
  const djangoRes = await fetch(`${process.env.DJANGO_API_URL}/api/properties/`)
  return NextResponse.json(await djangoRes.json(), { status: djangoRes.status })
}
```

### Always Validate Input
```ts
import { z } from 'zod'

const schema = z.object({
  city: z.string().min(1),
})

export async function POST(request: NextRequest) {
  const body = await request.json()
  const result = schema.safeParse(body)

  if (!result.success) {
    return NextResponse.json(
      { error: result.error.flatten() },
      { status: 400 }
    )
  }

  // forward validated data to Django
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
- Exposing `DJANGO_API_URL` or any secret as `NEXT_PUBLIC_*`
- Not using `next/image` for images
- Not using `next/font` for the Tajawal font
- A page that omits `dir="rtl"` inheritance (check it isn't accidentally overridden to `ltr`)
