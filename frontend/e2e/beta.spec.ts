import fs from "node:fs";
import { test, expect, type Page } from "@playwright/test";

// These run against the real stack (frontend + API + PostgreSQL). Nothing is mocked: where a
// request is delayed with page.route it is still forwarded to the real backend.
// Only "complete user journey" needs a working OPENAI_API_KEY (it waits for a real AI reply);
// every other test here is independent of the AI provider.

const password = "Strong-pass-123!";

async function registerUser(page: Page, displayName = "Beta Tester") {
  const email = `e2e-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`;
  await page.goto("/register");
  await page.getByLabel(/display name/i).fill(displayName);
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/password/i).fill(password);
  await page.getByLabel(/i am at least 16/i).check();
  await page.getByRole("button", { name: /create account/i }).click();
  await expect(page).toHaveURL(/\/$/);
  return email;
}

test("complete user journey (requires a real OpenAI key)", async ({ page }) => {
  await registerUser(page);

  await expect(page.getByRole("heading", { name: /discover characters/i })).toBeVisible();
  await page.locator('a[href^="/characters/"]').first().click();
  await page.getByRole("link", { name: /start chatting/i }).click();
  await expect(page).toHaveURL(/\/chat\//);

  const composer = page.getByLabel(/message character/i);
  await composer.fill("Remember that my favorite drink is coffee.");
  await page.getByRole("button", { name: /^send$/i }).click();
  await expect(page.getByText(/coffee/i).last()).toBeVisible({ timeout: 120_000 });
});

test("registration requires accepting the terms", async ({ page }) => {
  await page.goto("/register");
  await expect(page.getByLabel(/i am at least 16/i)).not.toBeChecked();
  await expect(page.getByLabel(/i am at least 16/i)).toHaveAttribute("required", "");
});

test.describe("settings", () => {
  test("direct navigation loads the display name even when /api/auth/me is slow", async ({ page }) => {
    await registerUser(page, "Slow Loader");
    // Delay (not replace) the real auth response so /settings renders before the user is known.
    await page.route("**/api/auth/me", async (route) => {
      await new Promise((r) => setTimeout(r, 1500));
      await route.continue();
    });
    await page.goto("/settings");
    await expect(page.getByLabel("Display name")).toHaveValue("Slow Loader", { timeout: 15_000 });
  });

  test("display name can be edited and persists after refresh", async ({ page }) => {
    await registerUser(page);
    await page.goto("/settings");
    const field = page.getByLabel("Display name");
    await expect(field).toHaveValue("Beta Tester");
    await field.fill("Renamed Tester");
    await page.getByRole("button", { name: /update name/i }).click();
    await expect(page.getByText(/profile updated/i)).toBeVisible();
    await page.reload();
    await expect(page.getByLabel("Display name")).toHaveValue("Renamed Tester");
  });

  test("data export contains the user's own data", async ({ page }) => {
    const email = await registerUser(page, "Export Person");
    await page.goto("/settings");
    await expect(page.getByLabel("Display name")).toHaveValue("Export Person");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: /export my data/i }).click(),
    ]);
    const data = JSON.parse(fs.readFileSync((await download.path())!, "utf8"));
    expect(data.account.email).toBe(email);
    expect(data.account.display_name).toBe("Export Person");
    expect(Array.isArray(data.characters)).toBe(true);
    expect(Array.isArray(data.conversations)).toBe(true);
    expect(JSON.stringify(data)).not.toMatch(/password/i);
  });

  test("Delete forever is disabled until a password is entered and while deleting", async ({ page }) => {
    await registerUser(page);
    await page.goto("/settings");
    await page.getByRole("button", { name: /^delete account$/i }).click();

    const confirm = page.getByRole("button", { name: /delete forever/i });
    await expect(confirm).toBeDisabled();
    await page.getByLabel("Confirm password").fill("   ");
    await expect(confirm).toBeDisabled(); // whitespace only
    await page.getByLabel("Confirm password").fill(password);
    await expect(confirm).toBeEnabled();

    // Slow the real delete request down so the in-progress state can be observed.
    await page.route("**/api/auth/me/delete", async (route) => {
      await new Promise((r) => setTimeout(r, 1500));
      await route.continue();
    });
    await confirm.click();
    await expect(page.getByRole("button", { name: /deleting/i })).toBeDisabled();
    await expect(page).toHaveURL(/\/login/, { timeout: 15_000 });
  });

  test("cancelling the delete dialog closes it and clears the password", async ({ page }) => {
    await registerUser(page);
    await page.goto("/settings");
    await page.getByRole("button", { name: /^delete account$/i }).click();
    await page.getByLabel("Confirm password").fill("something");
    await page.getByRole("button", { name: /^cancel$/i }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: /^delete account$/i }).click();
    await expect(page.getByLabel("Confirm password")).toHaveValue("");
  });

  test("theme choice persists across a refresh", async ({ page }) => {
    await registerUser(page);
    await page.goto("/settings");
    await page.getByRole("button", { name: /^dark$/i }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await page.getByRole("button", { name: /^light$/i }).click();
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  });
});
