---
paths:
  - "frontend/**/*.ts"
  - "frontend/**/*.tsx"
---

# TypeScript Standards (Rehlet Elezz frontend)

Applies to `frontend/` once it's scaffolded. TODO: confirm the actual `tsconfig.json` matches this once the frontend workstream lands.

## Strict Mode Required

All projects must use strict TypeScript configuration:

```json
{
  "compilerOptions": {
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "noImplicitReturns": true,
    "noFallthroughCasesInSwitch": true
  }
}
```

## Type Rules

### Forbidden Patterns
- `any` type - Use `unknown` and narrow with type guards
- Type assertions without validation (`as Type`)
- Non-null assertions (`!`) without justification
- `// @ts-ignore` or `// @ts-expect-error` without explanation

### Required Patterns
- Explicit return types for exported functions
- Interface for object shapes, type for unions/primitives
- Readonly for immutable data
- Discriminated unions for complex state
- Types for API response shapes should mirror the Django DRF serializer fields exactly (e.g. `listings/api/serializers.py`'s `PropertySerializer`/`PropertyDetailSerializer`) — don't rename or reshape fields client-side without a mapping layer

## Examples

### Type Guards
```ts
// Good
function isProperty(value: unknown): value is Property {
  return (
    typeof value === 'object' &&
    value !== null &&
    'id' in value &&
    'price_display' in value
  )
}

// Bad
const property = data as Property
```

### Discriminated Unions
```ts
// Good
type Result<T> =
  | { status: 'success'; data: T }
  | { status: 'error'; error: Error }
  | { status: 'loading' }

// Bad
type Result<T> = {
  data?: T
  error?: Error
  loading?: boolean
}
```

### Null Handling
```ts
// Good
const value = map.get(key)
if (value === undefined) {
  throw new Error('Key not found')
}
return value

// Bad
return map.get(key)!
```

## Naming Conventions

| Type | Convention | Example |
|------|------------|---------|
| Interface | PascalCase + noun | `Property`, `PropertyRequest` (match Django model names) |
| Type alias | PascalCase | `PropertyPurpose` |
| Enum / union | PascalCase | `'بيع' \| 'إيجار'` — keep the Arabic values verbatim, don't translate to English enum members |
| Generic | Single uppercase or descriptive | `T`, `TResponse` |
| Constant | SCREAMING_SNAKE | `MAX_RETRIES` |
