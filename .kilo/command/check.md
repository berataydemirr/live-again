---
description: Run lint, typecheck and tests for the whole monorepo and fix trivial failures
---
Run `npm run check -- --ui=stream` from the repo root. It runs turbo `lint`, `typecheck` and
`test` for `web`, `ui` and `api`.

If it fails:

1. Read the failing task output and find the cause.
2. Fix trivial causes only: formatting, unused imports, missing type annotations, simple
   lint rules. Keep each change as small as possible, then rerun until green.
3. If a failure needs a design decision or changes behavior, stop and report it instead of
   guessing.
4. Never silence a check to get green: no `# noqa`, `# type: ignore`, `@ts-ignore`,
   `eslint-disable`, skipped or deleted tests.

Do not commit. Finish with a short summary: which tasks passed, what you changed, what still
fails and why.

Extra instructions from the user: $ARGUMENTS
