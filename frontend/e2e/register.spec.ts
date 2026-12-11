import { test, expect, type Page } from "@playwright/test";

// The invite gate is a server-side setting, so these tests *intercept GET /api/auth/config* to put
// the page into each state (required / not required / failing). That is the only thing stubbed:
// the registration POST is forwarded to the real backend, which stays authoritative. Backend
// enforcement of the invite code is covered by backend/tests/test_invite_registration.py.

async function stubConfig(page: Page, body: { invite_required: boolean } | "fail") {
  await page.route("**/api/auth/config", async (route) => {
    if (body === "fail") {
      await route.fulfill({ status: 500, contentType: "application/json", body: '{"detail":"boom"}' });
    } else {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    }
  });
}

async function fillCommonFields(page: Page, email: string) {
  await page.getByLabel(/display name/i).fill("Invitee");
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/password/i).fill("Strong-pass-123!");
  await page.getByLabel(/i am at least 16/i).check();
}

test.describe("registration invite gate", () => {
  test("invite input is hidden when no invite is required", async ({ page }) => {
    await stubConfig(page, { invite_required: false });
    await page.goto("/register");
    await expect(page.getByRole("button", { name: /create account/i })).toBeEnabled();
    await expect(page.getByLabel(/invite code/i)).toHaveCount(0);
  });

  test("invite input is shown, labelled and required when an invite is required", async ({ page }) => {
    await stubConfig(page, { invite_required: true });
    await page.goto("/register");
    const invite = page.getByLabel(/invite code/i);
    await expect(invite).toBeVisible();
    await expect(invite).toHaveAttribute("required", "");
    await expect(invite).toHaveAttribute("autocomplete", "off");
  });

  test("invite code is sent in the registration request body, not the URL", async ({ page }) => {
    await stubConfig(page, { invite_required: true });
    let posted: Record<string, unknown> | null = null;
    let postedUrl = "";
    await page.route("**/api/auth/register", async (route) => {
      posted = route.request().postDataJSON();
      postedUrl = route.request().url();
      await route.continue(); // real backend decides
    });
    await page.goto("/register");
    await fillCommonFields(page, `invite-${Date.now()}@example.com`);
    await page.getByLabel(/invite code/i).fill("  MY-BETA-CODE ");
    await page.getByRole("button", { name: /create account/i }).click();
    await expect.poll(() => posted).not.toBeNull();
    expect(posted!.invite_code).toBe("MY-BETA-CODE");
    expect(postedUrl).not.toContain("MY-BETA-CODE");
    expect(page.url()).not.toContain("MY-BETA-CODE");
  });

  test("a rejected invite code is reported accessibly next to the field", async ({ page }) => {
    await stubConfig(page, { invite_required: true });
    await page.route("**/api/auth/register", (route) =>
      route.fulfill({
        status: 403,
        contentType: "application/json",
        body: JSON.stringify({ detail: "A valid invite code is required during beta" }),
      }),
    );
    await page.goto("/register");
    await fillCommonFields(page, `bad-${Date.now()}@example.com`);
    await page.getByLabel(/invite code/i).fill("nope");
    await page.getByRole("button", { name: /create account/i }).click();
    await expect(page.getByRole("alert").filter({ hasText: /valid invite code/i })).toBeVisible();
    await expect(page.getByLabel(/invite code/i)).toHaveAttribute("aria-invalid", "true");
  });

  test("when the configuration cannot be loaded, registration is not offered as open", async ({ page }) => {
    await stubConfig(page, "fail");
    let registerRequests = 0;
    await page.route("**/api/auth/register", async (route) => {
      registerRequests += 1;
      await route.continue();
    });
    await page.goto("/register");
    await expect(page.getByRole("alert").filter({ hasText: /couldn.t check the registration settings/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /create account/i })).toBeDisabled();
    await expect(page.getByLabel(/invite code/i)).toHaveCount(0);
    expect(registerRequests).toBe(0); // no unverified registration request was sent
  });
});

test("login page offers honest manual password recovery via the configured contact email", async ({ page }) => {
  await page.goto("/login");
  const expected = process.env.NEXT_PUBLIC_CONTACT_EMAIL ?? "support@example.com";
  const link = page.getByRole("link", { name: expected });
  await expect(link).toHaveAttribute("href", `mailto:${expected}`);
  await expect(page.getByText(/manual account recovery during beta/i)).toBeVisible();
  await expect(page.locator('a[href*="forgot"]')).toHaveCount(0); // no fake automated flow
});
