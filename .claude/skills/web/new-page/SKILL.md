---
name: new-page
description: Create a new Next.js App Router page for the Rehlet Elezz frontend (frontend/, once it exists) with proper RTL structure
user-invocable: true
argument-hint: [route path, e.g., "dashboard/settings" or "properties/[id]"]
allowed-tools: Write, Read, Glob
---

Create a new Next.js page following App Router conventions, for this project's RTL Arabic real-estate CRM frontend.

TODO: this assumes `frontend/app/` exists at the App Router root. Confirm the exact base path once `frontend/` is scaffolded.

## Arguments
Route path: $ARGUMENTS

## Process

1. **Parse Route**
   - Extract route segments from argument
   - Identify dynamic segments (e.g., `[id]`)
   - Determine if it belongs under `(public)` (property browsing) or `(dashboard)` (staff-only, needs an auth check) route group

2. **Create Files**
   - `page.tsx` - Main page component
   - `loading.tsx` - Loading state
   - `error.tsx` - Error boundary
   - `layout.tsx` (if needed, e.g. to enforce a staff-only check for `(dashboard)` routes)

## File Templates

### page.tsx (public page)
```tsx
import { Metadata } from 'next'

export const metadata: Metadata = {
  title: 'العنوان | رحلة العز',
  description: 'وصف الصفحة',
}

interface PageProps {
  params: Promise<{ /* dynamic params */ }>
  searchParams: Promise<{ [key: string]: string | undefined }>
}

export default async function Page({ params, searchParams }: PageProps) {
  const resolvedParams = await params

  return (
    <main dir="rtl" className="container mx-auto px-4 py-8">
      <h1 className="text-3xl font-bold text-[#0f172a]">العنوان</h1>
      {/* Content */}
    </main>
  )
}
```

### page.tsx (staff-only dashboard page)
```tsx
import { Metadata } from 'next'
import { cookies } from 'next/headers'
import { redirect } from 'next/navigation'

export const metadata: Metadata = {
  title: 'لوحة التحكم | رحلة العز',
}

export default async function DashboardPage() {
  const token = (await cookies()).get('access_token')?.value
  if (!token) {
    redirect('/login')
  }

  // Fetch through a Route Handler that hits an IsStaff-gated Django endpoint;
  // a 403 from Django means this user isn't staff — redirect them out.
  const res = await fetch(`${process.env.NEXT_PUBLIC_APP_URL}/api/employee/dashboard-summary`, {
    headers: { Cookie: `access_token=${token}` },
    cache: 'no-store',
  })
  if (res.status === 403) {
    redirect('/')
  }

  const data = await res.json()

  return (
    <main dir="rtl" className="container mx-auto px-4 py-8">
      {/* Dashboard content */}
    </main>
  )
}
```

### loading.tsx
```tsx
export default function Loading() {
  return (
    <div className="flex items-center justify-center min-h-[400px]" dir="rtl">
      <div className="animate-spin h-8 w-8 border-4 border-[#eab308] border-t-transparent rounded-full" />
    </div>
  )
}
```

### error.tsx
```tsx
'use client'

import { useEffect } from 'react'

interface ErrorProps {
  error: Error & { digest?: string }
  reset: () => void
}

export default function Error({ error, reset }: ErrorProps) {
  useEffect(() => {
    console.error(error)
  }, [error])

  return (
    <div dir="rtl" className="flex flex-col items-center justify-center min-h-[400px] gap-4">
      <h2 className="text-xl font-semibold">حدث خطأ ما</h2>
      <button
        onClick={reset}
        className="px-4 py-2 bg-[#0f172a] text-white rounded-md"
      >
        حاول مرة أخرى
      </button>
    </div>
  )
}
```

## Checklist
- [ ] Created `page.tsx` with proper metadata (Arabic title/description)
- [ ] Created `loading.tsx` for suspense
- [ ] Created `error.tsx` for error boundary
- [ ] Used Server Component by default
- [ ] `dir="rtl"` set on the page's root element (root `layout.tsx` should already set `lang="ar" dir="rtl"` on `<html>`, but confirm)
- [ ] Staff-only pages check auth server-side before fetching/rendering sensitive data, not just hiding UI client-side
- [ ] Added proper TypeScript types
