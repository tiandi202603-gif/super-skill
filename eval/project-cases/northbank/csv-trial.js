async page => {
  await page.setViewportSize({width: 520, height: 720});
  await page.getByLabel('铺位').fill('A-08');
  await page.getByRole('button', {name: '确认登记'}).click();
  const confirmation = await page.getByRole('status').innerText();
  await page.getByRole('combobox').selectOption({label: '东区'});
  const visible = await page.locator('li:visible').allTextContents();
  const pending = page.waitForEvent('download');
  await page.getByRole('button', {name: '导出 CSV'}).click();
  const download = await pending;
  await download.saveAs('northbank-downloaded.csv');
  return {confirmation, visible, filename: download.suggestedFilename()};
}
