import assert from "node:assert/strict";
import { chromium } from "playwright";

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  for (const width of [1440, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 960 } });
    page.setDefaultTimeout(90000);
    await page.goto(process.env.LANDING_URL || "http://127.0.0.1:3000");
    await page.waitForLoadState("networkidle");
    assert.equal(new URL(page.url()).pathname, "/");
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth),
      width,
    );
    await page.getByRole("link", { name: "Try live demo" }).click();
    const demo = page.locator("#demo");
    const table = demo.getByRole("region", { name: "Order data" });
    assert.ok(await table.evaluate((el) => el.scrollWidth <= el.clientWidth));
    const count = () => demo.locator("tbody tr").count();
    assert.equal(await count(), 5);
    await demo.getByRole("button", { name: "Before" }).click();
    assert.equal(await count(), 6);
    await demo.getByRole("button", { name: "After" }).click();
    await demo.getByLabel("Remove duplicates").uncheck();
    assert.equal(await count(), 6);
    await demo.getByLabel("Standardize dates").uncheck();
    assert.match(await demo.innerText(), /2025\/01\/14/);
    await page.getByText("Do I need an AI key?").click();
    await page.getByText(/Built-in rules suggest/).waitFor();
    await page.getByRole("link", { name: "Open workspace" }).first().click();
    await page.waitForURL("**/workspace");
    await page.getByRole("button", { name: "Try sample" }).waitFor();
    await page.close();
    console.log("Landing checks passed at", width);
  }
} finally {
  await browser.close();
}
