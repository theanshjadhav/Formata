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
  await page.goto(new URL("/benchmarks", page.url()).href);
  await page.getByText("Cleaning benchmarks").waitFor();
  console.log(
    "Approval, download, recipe mapping and benchmark checks passed.",
  );
} finally {
  await browser.close();
}
