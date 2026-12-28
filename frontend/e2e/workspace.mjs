import assert from "node:assert/strict";
import { chromium } from "playwright";

const staging = process.env.STAGING_CERT_PIN;
const browser = await chromium.launch({
  // Trust only the disposable CI certificate's public key.
  args: staging ? [`--ignore-certificate-errors-spki-list=${staging}`] : [],
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await browser.newPage({ acceptDownloads: true });
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => console.error(e.message));
  page.on("response", (r) => {
    if (r.status() >= 400) console.error(r.status(), r.url());
  });
  const datasets = "https://127.0.0.1:8443/api/v1/datasets";
  async function list(session) {
    const response = await session.goto(datasets);
    assert.equal(response.status(), 200);
    return response.json();
  }
  if (staging) {
    assert.equal(process.env.WORKSPACE_URL, "https://127.0.0.1:8443/workspace");
    const health = await page.goto("https://127.0.0.1:8443/health");
    assert.equal((await health.json()).status, "healthy");
    await page.context().clearCookies();
    assert.deepEqual(await list(page), []);
    const cookie = (await page.context().cookies()).find(
      (item) => item.name === "formata_session",
    );
    assert(cookie?.secure && cookie.httpOnly && cookie.sameSite === "Strict");
  }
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
  await page.goto(new URL("/benchmarks", page.url()).href);
  await page.getByText("Cleaning benchmarks").waitFor();
  if (staging) {
    assert.equal((await list(page)).length, 1);
    const visitor = await browser.newPage();
    assert.deepEqual(await list(visitor), []);
    console.log("HTTPS health, secure cookie and session isolation passed.");
  }
  console.log("Browser approval, download and benchmark checks passed.");
} finally {
  await browser.close();
}
