import assert from "node:assert/strict";
import { chromium } from "playwright";

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await browser.newPage({ acceptDownloads: true });
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => console.error(e.message));
  page.on("response", (r) => {
    if (r.status() >= 400) console.error(r.status(), r.url());
  });
  await page.goto(
    process.env.WORKSPACE_URL || "http://127.0.0.1:3000/workspace",
  );
  const button = (name) => page.getByRole("button", { name, exact: true });
  await button("Try sample").click();
  await button("Preview changes").click();
  await page.getByText("Review before publishing").waitFor();
  assert(await button("Approve preview").isDisabled());
  await page.getByLabel("Confirm this step").check();
  await button("Approve preview").click();
  const download = page.waitForEvent("download");
  await page.getByText("Download CSV").click();
  const file = await download;
  const stream = await file.createReadStream();
  let csv = "";
  for await (const chunk of stream) csv += chunk;
  assert.match(csv, /00123,Alice,2025-01-14/);
  assert.equal(csv.trim().split("\n").length, 6);
  await page.reload();
  await button("Try sample").click();
  const instruction = page.locator("textarea").first();
  await instruction.fill("Only trim the name column. Preserve duplicates and dates.");
  await button("Apply local instruction").click();
  await page.getByText(/scoped · 0 tokens/).waitFor();
  assert.equal(await instruction.inputValue(), "");
  await button("Preview changes").click();
  await page.getByText("Review before publishing").waitFor();
  assert.equal(await page.getByLabel("Confirm this step").count(), 0);
  await button("Approve preview").click();
  const scopedDownload = page.waitForEvent("download");
  await page.getByText("Download CSV").click();
  let scoped = "";
  for await (const chunk of await (await scopedDownload).createReadStream()) scoped += chunk;
  assert.match(scoped, /00123,Alice,2025\/01\/14/);
  assert.equal(scoped.trim().split("\n").length, 7);
  await page.goto(new URL("/benchmarks", page.url()).href);
  await page.getByText("Cleaning benchmarks").waitFor();
  console.log("Browser approval, download and benchmark checks passed.");
} finally {
  await browser.close();
}
