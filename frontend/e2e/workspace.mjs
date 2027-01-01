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
  await button("Return to editor").click();
  const patches = [];
  page.on("request", (request) => {
    if (request.method() === "PATCH") patches.push(request.postDataJSON().plan);
  });
  const recipe = {
    engine: "1.0",
    columns: [
      "Full Name",
      "customer_id",
      "Joined Date",
      "email",
      "salary",
      "country",
    ],
    plan: {
      operations: [{ type: "trim_whitespace", column: 0 }],
      protected: [1],
    },
  };
  const importRecipe = () =>
    page.getByLabel("Import recipe").setInputFiles({
      name: "saved.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(recipe)),
    });
  await importRecipe();
  const target = page.getByLabel("Map Full Name");
  await target.waitFor();
  assert.equal(await target.inputValue(), "1");
  await target.selectOption("0");
  await page
    .getByText("Choose a different column for each header.")
    .first()
    .waitFor();
  assert(await button("Confirm mapping").isDisabled());
  await button("Cancel import").click();
  await importRecipe();
  await target.waitFor();
  assert.equal(patches.length, 0);
  assert.equal(await button("Preview changes").count(), 0);
  await button("Confirm mapping").click();
  await button("Preview changes").waitFor();
  assert.equal(patches[0].operations[0].column, 1);
  assert(patches[0].protected.includes(0));
  await button("Preview changes").click();
  await page.getByText("Review before publishing").waitFor();
  assert(await button("Approve preview").isEnabled());
  await page.getByText("6 rows retained · 0 removed · 2 changes").waitFor();
  await button("Return to editor").click();
  recipe.columns = [
    "customer_id",
    "name",
    "joined_date",
    "email",
    "salary",
    "country",
  ];
  recipe.plan = { operations: [], protected: [0] };
  const unchanged = page.waitForResponse(
    (r) => r.request().method() === "PATCH",
  );
  await importRecipe();
  assert((await unchanged).ok());
  assert.equal(await button("Confirm mapping").count(), 0);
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


  const picker = page.locator('input[type="file"][accept*=".xlsx"]');
  assert.match(await picker.getAttribute("accept"), /json/);
  await picker.setInputFiles({
    name: "records.json",
    mimeType: "application/json",
    buffer: Buffer.from('[{"id":"00991","name":" Ada "}]'),
  });
  await page.getByRole("cell", { name: "00991" }).waitFor();
  await page.goto(new URL("/benchmarks", page.url()).href);
  await page
    .getByRole("heading", { name: "Cleaning benchmarks", level: 1 })
    .waitFor();
  console.log(
    "Approval, download, recipe mapping and benchmark checks passed.",
  );
  if (staging) {
    assert.equal((await list(page)).length, 3);
    const visitor = await browser.newPage();
    assert.deepEqual(await list(visitor), []);
    console.log("HTTPS health, secure cookie and session isolation passed.");
  }
} finally {
  await browser.close();
}
