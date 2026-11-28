---
description: Regenerate the OpenAPI contract and TypeScript types, then typecheck the web app
---
Use the `api-contract` skill.

1. Run `npm run contract` from the repo root. It needs `apps/api/app/main.py`. If that file
   does not exist yet, say so and stop.
2. Run `npm run typecheck -- --filter=web` and fix web call sites that the contract change
   broke. Fix only what the change requires.
3. Summarize what changed in the API: new, removed or changed paths and schemas, in plain
   words. Use `git diff --stat -- apps/api/openapi.json apps/web/lib/api/schema.d.ts` and the
   diff itself as input.
4. Remind the user to commit the source change and both generated files together.

Never hand-edit `apps/api/openapi.json` or `apps/web/lib/api/schema.d.ts`. Do not commit.

Extra instructions from the user: $ARGUMENTS
