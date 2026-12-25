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
  const picker = page.locator('input[type="file"][accept*=".xlsx"]');
  assert.match(await picker.getAttribute("accept"), /json/);
  await picker.setInputFiles({
    name: "records.json",
    mimeType: "application/json",
    buffer: Buffer.from('[{"id":"00991","name":" Ada "}]'),
  });
  await page.getByRole("cell", { name: "00991" }).waitFor();
  await page.goto(new URL("/benchmarks", page.url()).href);
  await page.getByText("Cleaning benchmarks").waitFor();
  console.log("Browser approval, download and benchmark checks passed.");
} finally {
  await browser.close();
}
