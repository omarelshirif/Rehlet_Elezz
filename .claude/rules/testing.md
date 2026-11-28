---
paths:
  - "frontend/**/*.test.ts"
  - "frontend/**/*.test.tsx"
  - "frontend/**/*.spec.ts"
  - "frontend/**/*.spec.tsx"
  - "frontend/**/tests/**"
  - "frontend/**/__tests__/**"
---

# Testing Standards (Rehlet Elezz frontend)

The frontend has **no test runner and no tests today**: `frontend/package.json` has no vitest, jest, testing-library or msw. What checks frontend code is `npx tsc --noEmit` and `npx eslint <files>`, both run from `frontend/`. A change is not incomplete for having no frontend test, and a test runner is not to be added without the owner asking for one.

The rest of this file is how to write frontend tests if a runner is added; until then it describes nothing that exists. For the Django backend's tests (no pytest: `manage.py test listings.<module>`, files `listings/test_*.py`), see `.claude/skills/pytest-django-patterns/SKILL.md`.

## Test Philosophy

1. Test behavior, not implementation
2. Each test should test one thing
3. Tests should be deterministic
4. Tests should be fast
5. Tests should be independent

## Test Structure

### Arrange-Act-Assert
```ts
it('parses a comma-formatted price string', () => {
  // Arrange
  const raw = '1,250,000'

  // Act
  const result = parsePriceDisplay(raw)

  // Assert
  expect(result).toBe(1250000)
})
```

### Describe Blocks
```ts
describe('parsePriceDisplay', () => {
  describe('valid input', () => {
    it('parses comma-formatted numbers', () => {})
    it('strips trailing currency text', () => {})
  })

  describe('invalid input', () => {
    it('returns null for empty string', () => {})
    it('returns null for null/undefined', () => {})
  })
})
```

## Component Testing

### Use Testing Library
```tsx
import { render, screen, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

describe('LoginForm', () => {
  it('submits with valid credentials', async () => {
    const onSubmit = vi.fn()
    const user = userEvent.setup()

    render(<LoginForm onSubmit={onSubmit} />)

    await user.type(screen.getByLabelText(/اسم المستخدم/i), 'test_user')
    await user.type(screen.getByLabelText(/كلمة المرور/i), 'password123')
    await user.click(screen.getByRole('button', { name: /دخول/i }))

    expect(onSubmit).toHaveBeenCalledWith({
      username: 'test_user',
      password: 'password123',
    })
  })
})
```

### Query Priority
1. `getByRole` - Most accessible
2. `getByLabelText` - Form elements
3. `getByPlaceholderText` - When label unavailable
4. `getByText` - Non-interactive elements (works fine with Arabic text)
5. `getByTestId` - Last resort

## Mocking

### Mock the Django API boundary
```ts
// Mock the Route Handler's upstream Django calls, or mock fetch to /api/* directly
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'

const server = setupServer(
  http.get('/api/properties', () => {
    return HttpResponse.json({
      results: [{ id: 1, title: 'شقة', price_display: '900,000', purpose: 'بيع' }],
    })
  })
)

beforeAll(() => server.listen())
afterEach(() => server.resetHandlers())
afterAll(() => server.close())
```

### Don't Mock Internal Code
```ts
// Bad - mocking implementation details
vi.mock('./price', () => ({
  parsePriceDisplay: vi.fn().mockReturnValue(1000000)
}))

// Good - test the actual behavior
const result = parsePriceDisplay('1,000,000')
expect(result).toBe(1000000)
```

## Test Data

### Use Factories
```ts
interface Property {
  id: number
  title: string
  price_display: string
  purpose: 'بيع' | 'إيجار'
  city: string
}

function createProperty(overrides: Partial<Property> = {}): Property {
  return {
    id: 1,
    title: 'عقار تجريبي',
    price_display: '500,000',
    purpose: 'بيع',
    city: 'الرياض',
    ...overrides,
  }
}

// Usage
const rentalProperty = createProperty({ purpose: 'إيجار' })
```

## Coverage (once there is a runner)

Nothing is measured today, so no number is required of a change. When tests are added, start where a mistake costs most:

| Layer | Start with |
|-------|------------|
| lib/ (formatting, links, filters) | Every exported function |
| Route Handlers (proxy logic) | Critical paths |
| Components | The forms |

## Forbidden Patterns

- Testing implementation details
- Snapshot tests for logic
- Flaky tests (timing-dependent)
- Tests that depend on other tests
- Over-mocking
- Testing framework code
- Empty test blocks
- Commented-out tests
- Asserting `localStorage` holds a token — if a test needs this, the code under test violates the auth contract
