import { test, expect } from '@playwright/test';
import { demoLogin } from './helpers.js';
test('discover search and favorites persist', async ({page}) => {
  await demoLogin(page);
  await page.goto('/discover');
  await page.getByLabel('Search recipes by name or ingredient').fill('Tomato Spinach Pasta');
  await page.getByRole('button', {name:'Find recipes'}).click();
  const card = page.locator('.recipe-card').filter({has:page.getByRole('heading',{name:'Tomato Spinach Pasta',exact:true})});
  await expect(card).toBeVisible();
  await card.getByRole('button', {name:'Add to favorites'}).click();
  await expect(card.getByRole('button', {name:'Remove from favorites'})).toBeVisible();
  await page.goto('/favorites');
  await expect(page.getByRole('heading',{name:'Tomato Spinach Pasta',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Remove from favorites'}).click();
  await expect(page.getByRole('heading',{name:'Tomato Spinach Pasta',exact:true})).toHaveCount(0);
});
