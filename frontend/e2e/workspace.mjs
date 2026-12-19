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
  const steps = page.locator(".step");
  await steps.nth(2).getByRole("button", { name: "Reject" }).click();
  await steps.nth(1).getByRole("button", { name: "Accept" }).click();
  await steps.nth(2).locator("select").selectOption("dmy");
  const saving = page.waitForRequest((r) => r.method() === "PATCH");
  await button("Preview changes").click();
  const patch = (await saving).postDataJSON();
  assert.equal(patch.revision, 1);
  assert.deepEqual(patch.decisions, [
    { index: 1, outcome: "accept" },
    { index: 2, outcome: "reject" },
    { index: 3, outcome: "edit" },
  ]);
  await page
    .getByText("3 decisions · 33% accepted · 33% rejected · 33% edited")
    .waitFor();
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
  await page.goto(new URL("/benchmarks", page.url()).href);
  await page.getByText("Cleaning benchmarks").waitFor();
  console.log("Browser approval, download and benchmark checks passed.");
} finally {
  await browser.close();
}
