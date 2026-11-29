import { test, expect } from '@playwright/test';
import { demoLogin } from './helpers.js';
test('shopping item can be added, checked and removed', async ({page}) => {
  await demoLogin(page);
  await page.goto('/shopping');
  await page.getByLabel('Ingredient name').fill('Browser Test Flour');
  await page.getByRole('button', {name:'Add', exact:true}).click();
  const item = page.getByRole('checkbox', {name:'Browser Test Flour'});
  await expect(item).toBeVisible();
  await expect(item).not.toBeChecked();
  await item.click();
  await expect(item).toBeChecked({
    timeout: 5000
  });
  await page.reload();
  await expect(item).toBeChecked();
  await page.getByRole('button', {name:'Remove Browser Test Flour'}).click();
  await expect(item).toHaveCount(0);
});
test('repeated recipe additions do not duplicate ingredients', async ({page}) => {
  await demoLogin(page);
  await page.goto('/recipes/r-1');
  const add = page.getByRole('button', {name:'Add missing ingredients', exact:true});
  await add.click();
  await expect(page.getByRole('status')).toContainText('3 new ingredients');
  await add.click();
  await expect(page.getByRole('status')).toContainText('0 new ingredients');
  await page.goto('/shopping');
  await expect(page.getByRole('checkbox')).toHaveCount(3);
  for (const name of ['Pasta','Parmesan','Garlic']) await expect(page.getByRole('checkbox', {name,exact:true})).toBeVisible();
});
