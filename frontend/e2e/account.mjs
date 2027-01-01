// Test the real browser SDK against synthetic responses. No external accounts.
import assert from "node:assert/strict";
import { chromium } from "playwright";

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  page.setDefaultTimeout(12000);
  const url = "https://example.supabase.co";
  let authenticated = false;
  await page.route("**/api/v1/session", (route) =>
    route.fulfill({
      json: { authenticated, supabase: { url, key: "sb_publishable_example" } },
    }),
  );
  await page.route(url + "/**", (route) => {
    assert(route.request().url().includes("/auth/v1/token"));
    return route.fulfill({
      headers: { "Access-Control-Allow-Origin": "*" },
      json: {
        access_token: "mock.access.token",
        refresh_token: "mock-refresh",
        expires_in: 3600,
        token_type: "bearer",
        user: { id: "example", email: "demo@example.org" },
      },
    });
  });
  await page.route("**/api/v1/login/supabase", (route) => {
    authenticated = route.request().postData() === "mock.access.token";
    return route.fulfill({
      status: authenticated ? 200 : 401,
      json: { authenticated },
    });
  });
  await page.route("**/api/v1/logout", (route) => {
    authenticated = false;
    return route.fulfill({ json: { authenticated } });
  });
  await page.goto("http://127.0.0.1:3000/workspace");
  const summary = page.getByText("Sign in or create an account");
  await summary.click();
  await page.getByLabel("Email", { exact: true }).fill("demo@example.org");
  await page.getByLabel("Password", { exact: true }).fill("dummy-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await summary.waitFor();
  assert.equal(authenticated, false);
  assert.equal(
    await page.evaluate(() =>
      JSON.stringify([localStorage, sessionStorage]).includes("mock-refresh"),
    ),
    false,
  );
  console.log(
    "Supabase email sign-in, token exchange and logout passed with mock endpoints.",
  );
} finally {
  await browser.close();
}
