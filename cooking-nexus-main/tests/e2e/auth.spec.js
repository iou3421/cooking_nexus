import { test, expect } from '@playwright/test';
import { demoLogin } from './helpers.js';
test('protected page redirects guests; demo sign-in and logout work', async ({page}) => {
  await page.goto('/pantry');
  await expect(page).toHaveURL(/\/login$/);
  await demoLogin(page);
  await page.getByRole('button', {name:'Sign out'}).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto('/shopping');
  await expect(page).toHaveURL(/\/login$/);
});
test('demo registration creates an isolated pantry', async ({page}) => {
  await demoLogin(page);
  await page.getByRole('button', {name:'Sign out'}).click();
  await page.getByRole('button', {name:'Create one'}).click();
  await page.getByPlaceholder('Your name').fill('Browser Test');
  await page.getByPlaceholder('you@example.com').fill('browser-test@example.com');
  await page.getByPlaceholder('At least 8 characters').fill('TestPassword123');
  await page.getByRole('button', {name:'Create account'}).click();
  await expect(page.getByText('Frontend preview:', {exact:true})).toBeVisible();
  await page.goto('/pantry');
  await expect(page.getByRole('heading', {name:'No matching pantry items'})).toBeVisible();
});
