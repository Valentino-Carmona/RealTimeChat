import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const NEUTRAL_INVALID_CREDENTIALS = "Invalid username, email, or password.";
const NEUTRAL_RECOVERY_MESSAGE =
  "If an account exists for that email address, we have sent a password recovery link. Please check your inbox.";
const PASSWORD_RESET_SUCCESS_MESSAGE =
  "Your password has been updated. Please sign in with your new password.";
const NEUTRAL_RATE_LIMIT_BODY = {
  error: {
    code: "rate_limited",
    message: "Too many attempts. Please wait a moment and try again.",
    field_errors: {},
  },
};

interface CapturedEmail {
  to_email: string;
  to_name: string;
  subject: string;
  text_content: string;
  html_content: string;
  email_type: string;
}

interface AuthSessionResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: {
    id: string;
    display_name: string;
    username: string;
    email: string;
  };
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
}

async function resetTestSeams(request: APIRequestContext): Promise<void> {
  const outboxResp = await request.delete(`${API_BASE_URL}/api/v1/__test__/outbox`);
  expect(outboxResp.status()).toBe(204);
  const rateResp = await request.delete(`${API_BASE_URL}/api/v1/__test__/rate-limits`);
  expect(rateResp.status()).toBe(204);
}

async function getOutbox(request: APIRequestContext): Promise<CapturedEmail[]> {
  const response = await request.get(`${API_BASE_URL}/api/v1/__test__/outbox`);
  expect(response.status()).toBe(200);
  return (await response.json()) as CapturedEmail[];
}

async function waitForOutboxCount(
  request: APIRequestContext,
  expectedCount: number,
  timeoutMs = 5_000,
): Promise<CapturedEmail[]> {
  let emails: CapturedEmail[] = [];
  await expect
    .poll(
      async () => {
        emails = await getOutbox(request);
        return emails.length;
      },
      { timeout: timeoutMs },
    )
    .toBe(expectedCount);
  return emails;
}

function extractResetPath(textContent: string): string {
  const match = textContent.match(/https?:\/\/\S+\/reset-password\?token=[^\s]+/);
  expect(match, `Expected recovery link in email text: ${textContent}`).not.toBeNull();
  const parsed = new URL(match![0]);
  return `${parsed.pathname}${parsed.search}`;
}

async function registerViaApi(
  request: APIRequestContext,
  params: { displayName: string; username: string; email: string; password: string },
): Promise<AuthSessionResponse> {
  const response = await request.post(`${API_BASE_URL}/api/v1/auth/register`, {
    data: {
      display_name: params.displayName,
      username: params.username,
      email: params.email,
      password: params.password,
    },
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as AuthSessionResponse;
}

async function signInViaUi(page: Page, identifier: string, password: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Username or email").fill(identifier);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { name: "No conversations yet" })).toBeVisible();
}

test.describe("Accounts and sessions end-to-end journeys (V-01..V-07)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: registers a new account, lands on home, and sends only welcome email", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Alex_${id}`;
    const email = `Alex_${id}@Example.com`;

    await page.goto("/register");
    await page.getByLabel("Display name").fill("Sofía 👋");
    await page.getByLabel("Username").fill(username);
    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("Str0ng!Pass1");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByText("Sofía 👋")).toBeVisible();
    await expect(page.getByText(`@${username}`)).toBeVisible();
    await expect(page.getByRole("heading", { name: "No conversations yet" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Account settings" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();

    const emails = await waitForOutboxCount(request, 1);
    expect(emails[0]?.email_type).toBe("welcome");
    expect(emails[0]?.to_email).toBe(email);
    expect(emails.some((msg) => msg.email_type === "sign_in_alert")).toBe(false);

    await page.reload();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByText("Sofía 👋")).toBeVisible();
  });

  test("V-02: rejects case-insensitive duplicates, reserved names, invalid inputs, and concurrent races", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Alex_${id}`;
    const email = `Alex_${id}@Example.com`;

    await registerViaApi(request, {
      displayName: "Alex Rivera",
      username,
      email,
      password: "Str0ng!Pass1",
    });

    await page.goto("/register");

    // Multi-field invalid + reserved username + whitespace-only symbol password.
    await page.getByLabel("Display name").fill("   ");
    await page.getByLabel("Username").fill("Admin");
    await page.getByLabel("Email address").fill("not-an-email");
    await page.getByLabel("Password", { exact: true }).fill("Abcdefg1 ");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(page.locator("#register-display-name-error")).toBeVisible();
    await expect(page.locator("#register-username-error")).toContainText("reserved");
    await expect(page.locator("#register-email-error")).toBeVisible();
    await expect(page.locator("#register-password-error")).toBeVisible();

    // Case-insensitive duplicate username.
    await page.getByLabel("Display name").fill("Duplicate User");
    await page.getByLabel("Username").fill(username.toLowerCase());
    await page.getByLabel("Email address").fill(`unique_${id}@example.com`);
    await page.getByLabel("Password", { exact: true }).fill("Str0ng!Pass1");
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.locator("#register-username-error")).toContainText(
      "This username is already taken.",
    );

    // Case-insensitive duplicate email.
    await page.getByLabel("Username").fill(`Unique_${id}`);
    await page.getByLabel("Email address").fill(email.toLowerCase());
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.locator("#register-email-error")).toContainText(
      "This email address is already registered.",
    );

    // Display name newline + 51-char + 7-char/129-char password checks at API boundary.
    const apiInvalid = await request.post(`${API_BASE_URL}/api/v1/auth/register`, {
      data: {
        display_name: "Alex\nRivera",
        username: `Valid_${id}`,
        email: `valid_${id}@example.com`,
        password: "A1!",
      },
    });
    expect(apiInvalid.status()).toBe(422);
    const invalidJson = (await apiInvalid.json()) as {
      error: { field_errors: Record<string, string[]> };
    };
    expect(invalidJson.error.field_errors.display_name?.length).toBeGreaterThan(0);
    expect(invalidJson.error.field_errors.password?.length).toBeGreaterThan(0);

    const apiBoundary = await request.post(`${API_BASE_URL}/api/v1/auth/register`, {
      data: {
        display_name: "a".repeat(51),
        username: `Bound_${id}`,
        email: `bound_${id}@example.com`,
        password: `${"Aa1!".repeat(32)}x`,
      },
    });
    expect(apiBoundary.status()).toBe(422);

    // Reset rate limit before concurrent race so all 2 race requests hit the DB constraint.
    await resetTestSeams(request);

    // Concurrent identical-normalized registration yields strictly one 201 and one 409.
    const raceId = uniqueSuffix();
    const [race1, race2] = await Promise.all([
      request.post(`${API_BASE_URL}/api/v1/auth/register`, {
        data: {
          display_name: "Sam Lee",
          username: `sam_lee_${raceId}`,
          email: `sam_${raceId}@example.com`,
          password: "Str0ng!Pass1",
        },
      }),
      request.post(`${API_BASE_URL}/api/v1/auth/register`, {
        data: {
          display_name: "Sam Lee",
          username: `Sam_Lee_${raceId}`,
          email: `SAM_${raceId}@example.com`,
          password: "Str0ng!Pass1",
        },
      }),
    ]);
    expect([race1.status(), race2.status()].sort()).toEqual([201, 409]);
  });

  test("V-03: handles blank login fields, anti-enumeration, untrimmed passwords, sign-in alert, and persistence", async ({
    browser,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Alex_${id}`;
    const email = `Alex_${id}@Example.com`;
    const untrimmedPassword = "  Str0ng!Pass1  ";

    await registerViaApi(request, {
      displayName: "Alex Rivera",
      username,
      email,
      password: untrimmedPassword,
    });
    await resetTestSeams(request);

    const context = await browser.newContext();
    const page = await context.newPage();

    // Blank submission blocked inline.
    await page.goto("/login");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.locator("#login-identifier-error")).toBeVisible();
    await expect(page.locator("#login-password-error")).toBeVisible();

    // Wrong password vs unknown identifier produce identical neutral error.
    await page.getByLabel("Username or email").fill(username.toUpperCase());
    await page.getByLabel("Password", { exact: true }).fill("Str0ng!Pass1");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert").filter({ hasText: NEUTRAL_INVALID_CREDENTIALS })).toBeVisible();

    await page.getByLabel("Username or email").fill(`nobody_${id}`);
    await page.getByLabel("Password", { exact: true }).fill("Wrong!Pass1");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert").filter({ hasText: NEUTRAL_INVALID_CREDENTIALS })).toBeVisible();

    // Successful login with lowercase email and untrimmed password.
    await page.getByLabel("Username or email").fill(email.toLowerCase());
    await page.getByLabel("Password", { exact: true }).fill(untrimmedPassword);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByText("Alex Rivera")).toBeVisible();

    const emails = await waitForOutboxCount(request, 1);
    expect(emails[0]?.email_type).toBe("sign_in_alert");
    expect(emails[0]?.to_email).toBe(email);

    // Reload and reopen tab in the same browser context keep the user signed in.
    await page.reload();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByText("Alex Rivera")).toBeVisible();

    await page.close();
    const reopenedPage = await context.newPage();
    await reopenedPage.goto("/");
    await expect(reopenedPage).toHaveURL(/\/$/);
    await expect(reopenedPage.getByText("Alex Rivera")).toBeVisible();

    await context.close();
  });

  test("V-04: isolates per-device sign-out, syncs sibling tabs, and blocks Back navigation", async ({
    browser,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Alex_${id}`;
    const email = `Alex_${id}@Example.com`;
    const password = "Str0ng!Pass1";

    await registerViaApi(request, {
      displayName: "Alex Rivera",
      username,
      email,
      password,
    });

    const contextA = await browser.newContext();
    const contextB = await browser.newContext();

    const tabA1 = await contextA.newPage();
    const tabA2 = await contextA.newPage();
    const tabB = await contextB.newPage();

    await signInViaUi(tabA1, username, password);
    await tabA1.getByRole("link", { name: "Account settings" }).click();
    await expect(tabA1).toHaveURL(/\/settings$/);
    await tabA2.goto("/");
    await expect(tabA2.getByText("Alex Rivera")).toBeVisible();

    await signInViaUi(tabB, email, password);

    // Sign out on Tab 1 of Device A from /settings (replaces /settings with /login, leaving / in history).
    await tabA1.getByRole("button", { name: "Sign out" }).click();
    await expect(tabA1).toHaveURL(/\/login$/);
    await expect(tabA1.getByText("Alex Rivera")).toHaveCount(0);

    // Back button (to /) and direct protected URLs show zero private data.
    await tabA1.goBack();
    await expect(tabA1).toHaveURL(/\/login$/);
    await tabA1.goto("/settings");
    await expect(tabA1).toHaveURL(/\/login$/);
    await expect(tabA1.getByText("Alex Rivera")).toHaveCount(0);

    // Sibling tab on Device A receives BroadcastChannel / storage sign-out.
    await expect(tabA2).toHaveURL(/\/login$/);
    await expect(tabA2.getByText("Alex Rivera")).toHaveCount(0);

    // Device B stays active and usable.
    await tabB.reload();
    await expect(tabB).toHaveURL(/\/$/);
    await expect(tabB.getByText("Alex Rivera")).toBeVisible();
    await tabB.getByRole("link", { name: "Account settings" }).click();
    await expect(tabB).toHaveURL(/\/settings$/);
    await expect(tabB.getByLabel("Username")).toHaveValue(username);

    // Re-login on Device A preserves saved profile intact.
    await signInViaUi(tabA1, username, password);
    await expect(tabA1.getByText("Alex Rivera")).toBeVisible();
    await expect(tabA1.getByText(`@${username}`)).toBeVisible();

    await contextA.close();
    await contextB.close();
  });

  test("V-05: edits display name with outer trim and internal spaces preserved while keeping username/email read-only", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Alex_Rivera_${id}`;
    const email = `Alex_${id}@Example.com`;
    const password = "Str0ng!Pass1";

    const session = await registerViaApi(request, {
      displayName: "Initial Name",
      username,
      email,
      password,
    });

    await signInViaUi(page, username, password);
    await page.getByRole("link", { name: "Account settings" }).click();
    await expect(page).toHaveURL(/\/settings$/);

    // Read-only fields preserve original casing.
    const usernameInput = page.getByLabel("Username");
    const emailInput = page.getByLabel("Email address");
    await expect(usernameInput).toHaveAttribute("readonly", "");
    await expect(emailInput).toHaveAttribute("readonly", "");
    await expect(usernameInput).toHaveValue(username);
    await expect(emailInput).toHaveValue(email);

    // Auto-trim outer spaces while preserving internal double space.
    const displayNameInput = page.getByLabel("Display name");
    await displayNameInput.fill("  Alex  Rivera  ");
    await page.getByRole("button", { name: "Save changes" }).click();

    await expect(page.getByRole("status").filter({ hasText: "Display name updated." })).toBeVisible();
    const persistedText = await page.locator("header p").first().textContent();
    expect(persistedText).toBe("Alex  Rivera");

    await page.reload();
    expect(await page.locator("header p").first().textContent()).toBe("Alex  Rivera");
    await expect(displayNameInput).toHaveValue("Alex  Rivera");

    await page.getByRole("link", { name: "Back to app" }).click();
    await expect(page).toHaveURL(/\/$/);
    expect(await page.locator("header p").first().textContent()).toBe("Alex  Rivera");

    // Invalid updates leave persisted value unchanged.
    await page.getByRole("link", { name: "Account settings" }).click();
    for (const invalidValue of ["", "   ", "x".repeat(51)]) {
      await displayNameInput.fill(invalidValue);
      await page.getByRole("button", { name: "Save changes" }).click();
      await expect(page.locator("#settings-display-name-error")).toBeVisible();
      expect(await page.locator("header p").first().textContent()).toBe("Alex  Rivera");
    }

    // Backend rejects control characters and extra fields (username/email) with 422.
    const tabResp = await request.patch(`${API_BASE_URL}/api/v1/users/me`, {
      headers: { Authorization: `Bearer ${session.access_token}` },
      data: { display_name: "Alex\tRivera" },
    });
    expect(tabResp.status()).toBe(422);

    const extraFieldResp = await request.patch(`${API_BASE_URL}/api/v1/users/me`, {
      headers: { Authorization: `Bearer ${session.access_token}` },
      data: { display_name: "Alex  Rivera", username: "Hacked_Name", email: "hacked@example.com" },
    });
    expect(extraFieldResp.status()).toBe(422);
  });

  test("V-06: runs full password recovery lifecycle with superseding links, URL strip, reuse allowed, and global revocation", async ({
    browser,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Alex_${id}`;
    const email = `Alex_${id}@Example.com`;
    const password = "Str0ng!Pass1";

    await registerViaApi(request, {
      displayName: "Alex Rivera",
      username,
      email,
      password,
    });
    await resetTestSeams(request);

    const contextA = await browser.newContext();
    const contextB = await browser.newContext();
    const pageA = await contextA.newPage();
    const pageB = await contextB.newPage();

    await signInViaUi(pageA, username, password);
    await signInViaUi(pageB, email, password);

    const sessionBToken = await pageB.evaluate(() => localStorage.getItem("rtc_refresh_token"));
    expect(sessionBToken).toBeTruthy();

    await resetTestSeams(request);

    // /forgot-password stays accessible while signed in and shows identical neutral confirmation.
    await pageA.goto("/forgot-password");
    await expect(pageA.getByRole("link", { name: "Back to app" })).toBeVisible();

    await pageA.getByLabel("Email address").fill(`missing_${id}@example.com`);
    await pageA.getByRole("button", { name: "Send recovery link" }).click();
    await expect(pageA.getByRole("status").filter({ hasText: NEUTRAL_RECOVERY_MESSAGE })).toBeVisible();

    await pageA.getByLabel("Email address").fill(email);
    await pageA.getByRole("button", { name: "Send recovery link" }).click();
    await expect(pageA.getByRole("status").filter({ hasText: NEUTRAL_RECOVERY_MESSAGE })).toBeVisible();
    const firstEmails = await waitForOutboxCount(request, 1);
    const link1Path = extractResetPath(firstEmails[0]!.text_content);

    // Second request supersedes link 1.
    await pageA.getByLabel("Email address").fill(email);
    await pageA.getByRole("button", { name: "Send recovery link" }).click();
    const secondEmails = await waitForOutboxCount(request, 2);
    const link2Path = extractResetPath(secondEmails[1]!.text_content);

    // Superseded link 1 is rejected.
    const link1Refresh = pageA.waitForResponse(
      (res) => res.url().includes("/api/v1/auth/refresh") && res.request().method() === "POST",
    );
    await pageA.goto(link1Path);
    await link1Refresh;
    await expect(pageA).toHaveURL(/\/reset-password$/);
    await expect(pageA.getByRole("heading", { name: "Recovery link unavailable" })).toBeVisible();
    await expect(pageA.getByRole("link", { name: "Request a new recovery link" })).toBeVisible();

    // Active link 2 opens while signed in, strips ?token= immediately.
    const link2Refresh = pageA.waitForResponse(
      (res) => res.url().includes("/api/v1/auth/refresh") && res.request().method() === "POST",
    );
    await pageA.goto(link2Path);
    await link2Refresh;
    await expect(pageA).toHaveURL(/\/reset-password$/);
    await expect(pageA.getByRole("heading", { name: "Choose a new password" })).toBeVisible();

    // Weak password and mismatch fail inline without consuming link 2.
    await pageA.getByLabel("New password", { exact: true }).fill("weak");
    await pageA.getByLabel("Confirm new password").fill("different");
    await pageA.getByRole("button", { name: "Update password" }).click();
    await expect(pageA.locator("#reset-new-password-error")).toBeVisible();
    await expect(pageA.locator("#reset-confirm-password-error")).toBeVisible();
    await expect(pageA.getByRole("heading", { name: "Choose a new password" })).toBeVisible();

    // Current-password reuse is allowed, revokes all devices, and sends password_changed email.
    await pageA.getByLabel("New password", { exact: true }).fill(password);
    await pageA.getByLabel("Confirm new password").fill(password);
    await pageA.getByRole("button", { name: "Update password" }).click();

    await expect(pageA).toHaveURL(/\/login$/);
    await expect(
      pageA.getByRole("status").filter({ hasText: PASSWORD_RESET_SUCCESS_MESSAGE }),
    ).toBeVisible();

    const afterResetEmails = await waitForOutboxCount(request, 3);
    expect(afterResetEmails[2]?.email_type).toBe("password_changed");

    // Device B refresh token is immediately revoked globally.
    const refreshBResp = await request.post(`${API_BASE_URL}/api/v1/auth/refresh`, {
      data: { refresh_token: sessionBToken },
    });
    expect(refreshBResp.status()).toBe(401);

    await pageB.reload();
    await expect(pageB).toHaveURL(/\/login$/);

    // Reusing link 2 or reloading stripped /reset-password shows unavailable state.
    await pageA.goto(link2Path);
    await expect(pageA).toHaveURL(/\/reset-password$/);
    await expect(pageA.getByRole("heading", { name: "Recovery link unavailable" })).toBeVisible();

    await pageA.reload();
    await expect(pageA.getByRole("heading", { name: "Recovery link unavailable" })).toBeVisible();

    // Concurrent double-confirm on a fresh recovery link yields strictly one 200 and one 400.
    await resetTestSeams(request);
    const req3 = await request.post(`${API_BASE_URL}/api/v1/auth/password-recovery/request`, {
      data: { email },
    });
    expect(req3.status()).toBe(202);
    const raceEmails = await waitForOutboxCount(request, 1);
    const token3 = new URLSearchParams(extractResetPath(raceEmails[0]!.text_content).split("?")[1]).get(
      "token",
    );
    expect(token3).toBeTruthy();

    const [confirm1, confirm2] = await Promise.all([
      request.post(`${API_BASE_URL}/api/v1/auth/password-recovery/confirm`, {
        data: { token: token3, new_password: "New!Password2", confirm_password: "New!Password2" },
      }),
      request.post(`${API_BASE_URL}/api/v1/auth/password-recovery/confirm`, {
        data: { token: token3, new_password: "New!Password2", confirm_password: "New!Password2" },
      }),
    ]);
    expect([confirm1.status(), confirm2.status()].sort()).toEqual([200, 400]);

    await contextA.close();
    await contextB.close();
  });

  test("V-07: enforces neutral 429 rate limiting with Retry-After across register, login, and recovery", async ({
    request,
  }) => {
    const id = uniqueSuffix();

    // Register IP limit: 5 allowed, 6th returns neutral 429 + Retry-After.
    for (let i = 0; i < 5; i += 1) {
      const resp = await request.post(`${API_BASE_URL}/api/v1/auth/register`, {
        data: {
          display_name: `User ${i}`,
          username: `invalid name ${i}`,
          email: "bad",
          password: "weak",
        },
      });
      expect(resp.status()).toBe(422);
    }
    const registerLimited = await request.post(`${API_BASE_URL}/api/v1/auth/register`, {
      data: {
        display_name: "Overflow",
        username: `Over_${id}`,
        email: `over_${id}@example.com`,
        password: "Str0ng!Pass1",
      },
    });
    expect(registerLimited.status()).toBe(429);
    expect(Number(registerLimited.headers()["retry-after"])).toBeGreaterThan(0);
    expect(await registerLimited.json()).toEqual(NEUTRAL_RATE_LIMIT_BODY);

    // Login failed-attempt limit is symmetric for registered and unknown identifiers.
    await resetTestSeams(request);
    const existingEmail = `Rate_${id}@Example.com`;
    await registerViaApi(request, {
      displayName: "Rate User",
      username: `Rate_${id}`,
      email: existingEmail,
      password: "Str0ng!Pass1",
    });
    await resetTestSeams(request);

    for (let i = 0; i < 5; i += 1) {
      const existingFail = await request.post(`${API_BASE_URL}/api/v1/auth/login`, {
        data: { identifier: existingEmail, password: "Wrong!Password1" },
      });
      expect(existingFail.status()).toBe(401);
    }
    const existingLimited = await request.post(`${API_BASE_URL}/api/v1/auth/login`, {
      data: { identifier: existingEmail, password: "Wrong!Password1" },
    });
    expect(existingLimited.status()).toBe(429);
    expect(Number(existingLimited.headers()["retry-after"])).toBeGreaterThan(0);
    expect(await existingLimited.json()).toEqual(NEUTRAL_RATE_LIMIT_BODY);

    for (let i = 0; i < 5; i += 1) {
      const unknownFail = await request.post(`${API_BASE_URL}/api/v1/auth/login`, {
        data: { identifier: `missing_${id}@example.com`, password: "Wrong!Password1" },
      });
      expect(unknownFail.status()).toBe(401);
    }
    const unknownLimited = await request.post(`${API_BASE_URL}/api/v1/auth/login`, {
      data: { identifier: `missing_${id}@example.com`, password: "Wrong!Password1" },
    });
    expect(unknownLimited.status()).toBe(429);
    expect(Number(unknownLimited.headers()["retry-after"])).toBeGreaterThan(0);
    expect(await unknownLimited.json()).toEqual(NEUTRAL_RATE_LIMIT_BODY);

    // Password recovery request IP limit: 5 allowed, 6th returns neutral 429 + Retry-After.
    await resetTestSeams(request);
    for (let i = 0; i < 5; i += 1) {
      const resp = await request.post(`${API_BASE_URL}/api/v1/auth/password-recovery/request`, {
        data: { email: `rec_${i}_${id}@example.com` },
      });
      expect(resp.status()).toBe(202);
    }
    const recoveryLimited = await request.post(`${API_BASE_URL}/api/v1/auth/password-recovery/request`, {
      data: { email: `rec_over_${id}@example.com` },
    });
    expect(recoveryLimited.status()).toBe(429);
    expect(Number(recoveryLimited.headers()["retry-after"])).toBeGreaterThan(0);
    expect(await recoveryLimited.json()).toEqual(NEUTRAL_RATE_LIMIT_BODY);
  });
});
