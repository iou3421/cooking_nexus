import { expect } from '@playwright/test';
export async function demoLogin(page) {
  // Block API traffic and external hosts: this suite must never mutate production.
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    return url.origin === 'http://127.0.0.1:5173' && !url.pathname.startsWith('/api/')
      ? route.continue() : route.abort();
  });
  await page.goto('/login');
  await page.getByRole('button', {name:'Fill demo credentials'}).click();
  await page.getByRole('button', {name:'Sign in', exact:true}).click();
  await expect(page.getByText('Frontend preview:', {exact:true})).toBeVisible();
}
