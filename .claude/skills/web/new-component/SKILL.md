---
name: new-component
description: Create a new React component with TypeScript and tests for the Rehlet Elezz frontend (frontend/, once it exists), styled for RTL Arabic UI
user-invocable: true
argument-hint: [ComponentName]
allowed-tools: Write, Read, Glob
---

Create a new React component following this project's conventions: RTL-aware, TypeScript-typed, navy `#0f172a` / gold `#eab308` palette, Tajawal font inherited from the root layout.

TODO: confirm the actual `frontend/components/` layout once `frontend/` is scaffolded.

## Arguments
Component name: $ARGUMENTS

## Process

1. **Determine Location**
   - UI primitive (button, card, badge) → `frontend/components/ui/`
   - Domain feature component (PropertyCard, InquiryForm, MatchList) → `frontend/components/features/`
   - Ask if unclear

2. **Create Files**
   - `ComponentName.tsx` - Component implementation
   - `ComponentName.test.tsx` - Unit tests
   - `index.ts` - Barrel export

## File Templates

### ComponentName.tsx
```tsx
import { forwardRef, type ComponentPropsWithoutRef } from 'react'
import { cn } from '@/lib/utils'

export interface ComponentNameProps extends ComponentPropsWithoutRef<'div'> {
  /** Description of variant prop */
  variant?: 'default' | 'primary' | 'secondary'
  /** Description of size prop */
  size?: 'sm' | 'md' | 'lg'
}

const ComponentName = forwardRef<HTMLDivElement, ComponentNameProps>(
  ({ className, variant = 'default', size = 'md', children, ...props }, ref) => {
    return (
      <div
        ref={ref}
        dir="rtl"
        className={cn(
          'base-styles',
          {
            'variant-default': variant === 'default',
            'variant-primary bg-[#0f172a] text-white': variant === 'primary',
            'variant-secondary border border-[#eab308] text-[#0f172a]': variant === 'secondary',
          },
          {
            'size-sm': size === 'sm',
            'size-md': size === 'md',
            'size-lg': size === 'lg',
          },
          className
        )}
        {...props}
      >
        {children}
      </div>
    )
  }
)

ComponentName.displayName = 'ComponentName'

export { ComponentName }
```

### Domain example: a component consuming a Django-shaped prop (PropertyCard)
```tsx
interface Property {
  id: number
  title: string
  price_display: string   // string from the API — never assume numeric, see .claude/skills/django-models/SKILL.md
  purpose: 'بيع' | 'إيجار'
  city: string
  district: string
}

export function PropertyCard({ property }: { property: Property }) {
  return (
    <article dir="rtl" className="rounded-lg border p-4">
      <h3 className="font-bold text-[#0f172a]">{property.title}</h3>
      <p className="text-sm text-gray-600">{property.city} - {property.district}</p>
      <p className="font-semibold text-[#eab308]">{property.price_display} ريال</p>
      <span className="text-xs">{property.purpose}</span>
    </article>
  )
}
```

### ComponentName.test.tsx
```tsx
import { render, screen } from '@testing-library/react'
import { ComponentName } from './ComponentName'

describe('ComponentName', () => {
  it('renders children correctly', () => {
    render(<ComponentName>محتوى تجريبي</ComponentName>)
    expect(screen.getByText('محتوى تجريبي')).toBeInTheDocument()
  })

  it('renders with dir="rtl"', () => {
    render(<ComponentName data-testid="component">Content</ComponentName>)
    expect(screen.getByTestId('component')).toHaveAttribute('dir', 'rtl')
  })

  it('applies default variant styles', () => {
    render(<ComponentName data-testid="component">Content</ComponentName>)
    expect(screen.getByTestId('component')).toHaveClass('variant-default')
  })

  it('applies custom variant styles', () => {
    render(<ComponentName data-testid="component" variant="primary">Content</ComponentName>)
    expect(screen.getByTestId('component')).toHaveClass('variant-primary')
  })

  it('merges custom className', () => {
    render(<ComponentName data-testid="component" className="custom-class">Content</ComponentName>)
    expect(screen.getByTestId('component')).toHaveClass('custom-class')
  })

  it('forwards ref correctly', () => {
    const ref = { current: null }
    render(<ComponentName ref={ref}>Content</ComponentName>)
    expect(ref.current).toBeInstanceOf(HTMLDivElement)
  })
})
```

### index.ts
```ts
export { ComponentName, type ComponentNameProps } from './ComponentName'
```

## Checklist
- [ ] Created component with TypeScript props interface
- [ ] Used `forwardRef` for DOM element components
- [ ] Added `displayName`
- [ ] `dir="rtl"` applied (directly or inherited correctly from a parent that has it)
- [ ] Navy/gold palette used where the component needs brand color, not arbitrary colors
- [ ] Any Django-sourced prop (price, purpose, etc.) typed to match the actual serializer field, not invented
- [ ] Created comprehensive tests
- [ ] Added barrel export
- [ ] Documented props with JSDoc
