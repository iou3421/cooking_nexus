# Browser acceptance tests
Extract at the repository root, then cd cooking-nexus-main.
Run `npm install -D @playwright/test`, `npx playwright install chromium`, and `npx playwright test`.
Stop any Vite server already using port 5173 first. Run `npx playwright show-report` to inspect results.
These tests use fresh browser contexts and forced mock mode. They do not validate real backend authentication, notifications, rate limits, private uploads, or production behavior. Real API integration should be tested separately with an isolated database. No production credentials needed.
Add playwright-report/ and test-results/ to your frontend .gitignore before committing. Commit package.json and package-lock.json after installing.
