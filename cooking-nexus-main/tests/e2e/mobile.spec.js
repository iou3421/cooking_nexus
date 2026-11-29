import { test, expect } from '@playwright/test';
import { demoLogin } from './helpers.js';
test.use({ viewport: {width:390,height:844}, isMobile:true, hasTouch:true });
test('mobile navigation opens pantry and shopping list', async ({page}) => {
  await demoLogin(page);
  await page.getByRole('button',{name:'Open menu'}).click();
  await page.getByRole('link',{name:'Pantry',exact:true}).click();
  await expect(page.getByRole('heading',{name:'My Pantry'})).toBeVisible();
  await page.getByRole('button',{name:'Open menu'}).click();
  await page.getByRole('link',{name:'Shopping List',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Shopping list',exact:true})).toBeVisible();
});
