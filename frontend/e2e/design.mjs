import assert from "node:assert/strict";
import { chromium } from "playwright";

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  for (const width of [390, 1440]) {
    const page = await browser.newPage({
      colorScheme: "light",
      viewport: { width, height: 940 },
      baseURL: process.env.LANDING_URL || "http://127.0.0.1:3000",
    });
    page.setDefaultTimeout(25000);
    await page.goto("/workspace", { waitUntil: "networkidle" });
    assert.equal(
      await page.getByRole("link", { name: "Formata home" }).count(),
      1,
    );
    const fits = async (name) => {
      assert.equal(
        await page.evaluate(() => document.documentElement.scrollWidth),
        width,
        name,
      );
    };
    for (const name of ["Benchmarks", "Convert", "Import", "Workspace"]) {
      if (width < 768)
        await page.getByRole("button", { name: "Open menu" }).click();
      await page.getByRole("link", { name, exact: true }).first().click();
      await page.waitForURL(
        "/" + (name === "Import" ? "ingest" : name.toLowerCase()),
      );
      await page.locator("main h1").waitFor();
      await page.waitForLoadState("networkidle");
      if (name === "Benchmarks")
        await page.locator("dd").filter({ hasText: "50.0%" }).waitFor();
      await fits(name);
      if (name === "Import") {
        await page.locator("#file-upload").setInputFiles({
          name: "example.csv",
          mimeType: "text/csv",
          buffer: Buffer.from("name,city\nAlice,London\n"),
        });
        await page.getByRole("cell", { name: "Alice" }).waitFor();
        await fits("Preview");
      }
    }
    // Exercise the legacy job layouts without creating a real processing job.
    await page.route("**/status/example", (route) =>
      route.fulfill({
        json: {
          job_id: "example",
          status: "processing",
          progress: 0.42,
          result: { afterData: { rows: [{ name: "Alice" }], rowCount: 1 } },
        },
      }),
    );
    await page.route("**/error-report/example/file?*", (route) =>
      route.fulfill({ contentType: "text/html", body: "Sample report" }),
    );
    for (const path of ["process", "result", "error-report"]) {
      await page.goto("/" + path + "/example", { waitUntil: "networkidle" });
      await page.locator("main h1").waitFor();
      if (path === "process") await page.getByText("Progress: 42%").waitFor();
      await fits(path);
    }
    await page.getByRole("button", { name: "Toggle theme" }).click();
    await page.locator("html.dark").waitFor();
    await page.close();
    console.log("Navigation, layout and theme passed at", width);
  }
} finally {
  await browser.close();
}
