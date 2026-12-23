import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const SPANISH_COPY_PATTERN =
  /\b(iniciar sesión|registrarse|crear cuenta|contraseña|olvidaste|cerrar sesión|configuración|correo electrónico|guardar cambios|volver|error de validación|usuario o correo)\b/i;

interface CapturedEmail {
  text_content: string;
  email_type: string;
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `a11y${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
}

async function resetTestSeams(request: APIRequestContext): Promise<void> {
  expect((await request.delete(`${API_BASE_URL}/api/v1/__test__/outbox`)).status()).toBe(204);
  expect((await request.delete(`${API_BASE_URL}/api/v1/__test__/rate-limits`)).status()).toBe(204);
}

async function createAccountAndSignIn(
  page: Page,
  request: APIRequestContext,
): Promise<{ username: string; email: string; password: string }> {
  const id = uniqueSuffix();
  const username = `User_${id}`;
  const email = `User_${id}@Example.com`;
  const password = "Str0ng!Pass1";

  const resp = await request.post(`${API_BASE_URL}/api/v1/auth/register`, {
    data: {
      display_name: "Alex Rivera",
      username,
      email,
      password,
    },
  });
  expect(resp.status()).toBe(201);

  await page.goto("/login");
  await page.getByLabel("Username or email").fill(username);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { name: "No conversations yet" })).toBeVisible();

  return { username, email, password };
}

async function requestFreshResetPath(
  request: APIRequestContext,
  email: string,
): Promise<string> {
  expect((await request.delete(`${API_BASE_URL}/api/v1/__test__/outbox`)).status()).toBe(204);
  const resp = await request.post(`${API_BASE_URL}/api/v1/auth/password-recovery/request`, {
    data: { email },
  });
  expect(resp.status()).toBe(202);

  let emails: CapturedEmail[] = [];
  await expect
    .poll(async () => {
      const outboxResp = await request.get(`${API_BASE_URL}/api/v1/__test__/outbox`);
      emails = (await outboxResp.json()) as CapturedEmail[];
      return emails.length;
    })
    .toBeGreaterThan(0);

  const recovery = emails.find((msg) => msg.email_type === "password_recovery");
  expect(recovery).toBeDefined();
  const match = recovery!.text_content.match(/https?:\/\/\S+\/reset-password\?token=[^\s]+/);
  expect(match).not.toBeNull();
  const parsed = new URL(match![0]);
  return `${parsed.pathname}${parsed.search}`;
}

async function assertCommonA11yInvariants(page: Page, viewName: string): Promise<void> {
  // Language attribute and landmarks.
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("main")).toHaveCount(1);
  await expect(page.locator("h1")).toHaveCount(1);
  await expect(page.locator("h1")).toBeVisible();

  // Every visible input has a programmatic label.
  const unlabeledInputs = await page.evaluate(() => {
    const inputs = Array.from(document.querySelectorAll<HTMLInputElement>("input"));
    return inputs
      .filter((input) => input.type !== "hidden" && input.offsetParent !== null)
      .filter((input) => {
        const hasLabel = input.labels && input.labels.length > 0;
        const hasAriaLabel = Boolean(input.getAttribute("aria-label")?.trim());
        const hasAriaLabelledBy = Boolean(input.getAttribute("aria-labelledby")?.trim());
        return !hasLabel && !hasAriaLabel && !hasAriaLabelledBy;
      })
      .map((input) => input.id || input.name || input.outerHTML);
  });
  expect(unlabeledInputs, `Unlabeled inputs on ${viewName}`).toEqual([]);

  // Check visible focus indicator via keyboard Tab.
  await page.keyboard.press("Tab");
  const focusCheck = await page.evaluate(() => {
    const active = document.activeElement as HTMLElement | null;
    if (!active || active === document.body) {
      return { focused: false, hasVisibleFocus: false, tag: "BODY" };
    }
    const style = window.getComputedStyle(active);
    const hasOutline =
      style.outlineStyle !== "none" && Number.parseFloat(style.outlineWidth) >= 1;
    const hasBoxShadow = style.boxShadow !== "none" && style.boxShadow.length > 0;
    return {
      focused: true,
      hasVisibleFocus: hasOutline || hasBoxShadow,
      tag: active.tagName,
    };
  });
  expect(focusCheck.focused, `Expected keyboard focus on ${viewName}`).toBe(true);
  expect(focusCheck.hasVisibleFocus, `Expected visible focus ring on ${viewName}`).toBe(true);

  // Check WCAG 2.2 AA contrast ratios (>= 4.5:1 normal text, >= 3.0:1 large text).
  const contrastFailures = await page.evaluate(() => {
    function parseRgba(color: string): [number, number, number, number] | null {
      const match = color.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/);
      if (!match) {
        return null;
      }
      return [
        Number(match[1]),
        Number(match[2]),
        Number(match[3]),
        match[4] === undefined ? 1 : Number(match[4]),
      ];
    }

    function relativeLuminance(r: number, g: number, b: number): number {
      const channels = [r, g, b].map((v) => {
        const s = v / 255;
        return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * channels[0]! + 0.7152 * channels[1]! + 0.0722 * channels[2]!;
    }

    function contrastRatio(
      fg: [number, number, number],
      bg: [number, number, number],
    ): number {
      const l1 = relativeLuminance(fg[0], fg[1], fg[2]);
      const l2 = relativeLuminance(bg[0], bg[1], bg[2]);
      const lighter = Math.max(l1, l2);
      const darker = Math.min(l1, l2);
      return (lighter + 0.05) / (darker + 0.05);
    }

    function effectiveBackground(el: Element): [number, number, number] {
      let current: Element | null = el;
      while (current) {
        const parsed = parseRgba(window.getComputedStyle(current).backgroundColor);
        if (parsed && parsed[3] > 0.9) {
          return [parsed[0], parsed[1], parsed[2]];
        }
        current = current.parentElement;
      }
      return [255, 255, 255];
    }

    const candidates = Array.from(
      document.querySelectorAll<HTMLElement>("h1, h2, h3, p, a, button, label, span"),
    );
    const failures: string[] = [];

    for (const el of candidates) {
      if (el.offsetParent === null || el.getAttribute("aria-hidden") === "true") {
        continue;
      }
      const directText = Array.from(el.childNodes)
        .filter((node) => node.nodeType === Node.TEXT_NODE)
        .map((node) => node.textContent?.trim() ?? "")
        .join("");
      if (!directText) {
        continue;
      }
      const style = window.getComputedStyle(el);
      const fg = parseRgba(style.color);
      if (!fg) {
        continue;
      }
      const bg = effectiveBackground(el);
      const fontSize = Number.parseFloat(style.fontSize);
      const fontWeight = Number.parseInt(style.fontWeight, 10) || 400;
      const isLarge = fontSize >= 24 || (fontSize >= 18.66 && fontWeight >= 700);
      const minRatio = isLarge ? 3.0 : 4.5;
      const ratio = contrastRatio([fg[0], fg[1], fg[2]], bg);
      if (ratio < minRatio) {
        failures.push(
          `${el.tagName} "${directText.slice(0, 30)}" ratio=${ratio.toFixed(2)} < ${minRatio}`,
        );
      }
    }
    return failures;
  });
  expect(contrastFailures, `Contrast failures on ${viewName}`).toEqual([]);

  // English-only copy check across UI text.
  const bodyText = await page.locator("main").innerText();
  expect(bodyText, `Unexpected non-English copy on ${viewName}`).not.toMatch(SPANISH_COPY_PATTERN);
}

async function assertMobileTouchTargets(page: Page, viewName: string): Promise<void> {
  const smallTargets = await page.evaluate(() => {
    const controls = Array.from(
      document.querySelectorAll<HTMLElement>("a, button, input:not([type='hidden'])"),
    );
    const failures: string[] = [];
    for (const control of controls) {
      const rect = control.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) {
        continue;
      }
      if (rect.height < 43.5) {
        const label =
          control.getAttribute("aria-label") ||
          control.textContent?.trim() ||
          control.id ||
          control.tagName;
        failures.push(`${control.tagName} "${label}" height=${rect.height.toFixed(1)}px`);
      }
    }
    return failures;
  });
  expect(smallTargets, `Touch targets below 44px on ${viewName}`).toEqual([]);
}

async function assertDescribedByErrors(
  page: Page,
  inputIds: readonly string[],
  viewName: string,
): Promise<void> {
  for (const id of inputIds) {
    const input = page.locator(`#${id}`);
    await expect(input, `${id} aria-invalid on ${viewName}`).toHaveAttribute("aria-invalid", "true");
    const describedBy = await input.getAttribute("aria-describedby");
    expect(describedBy, `${id} aria-describedby on ${viewName}`).toBeTruthy();
    const errorIds = describedBy!.split(/\s+/).filter(Boolean);
    const hasAlertText = await page.evaluate((ids) => {
      return ids.some((errId) => {
        const el = document.getElementById(errId);
        return Boolean(el && el.getAttribute("role") === "alert" && el.textContent?.trim());
      });
    }, errorIds);
    expect(hasAlertText, `${id} should point to non-empty role=alert on ${viewName}`).toBe(true);
  }
}

test.describe("WCAG 2.2 AA accessibility and English copy audit across all 7 views (V-08)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("audits all 7 views for semantics, keyboard focus, error linkage, contrast, mobile targets, and English copy", async ({
    page,
    request,
  }) => {
    // View 1: /login
    await page.goto("/login");
    await assertCommonA11yInvariants(page, "/login");
    await page.getByRole("button", { name: "Sign in" }).click();
    await assertDescribedByErrors(page, ["login-identifier", "login-password"], "/login");

    // Keyboard Enter submission check on /login.
    await page.getByLabel("Username or email").fill("nonexistent_a11y_user");
    await page.getByLabel("Password", { exact: true }).fill("Wrong!Pass1");
    await page.getByLabel("Password", { exact: true }).press("Enter");
    await expect(
      page.getByRole("alert").filter({ hasText: "Invalid username, email, or password." }),
    ).toBeVisible();

    // View 2: /register
    await page.goto("/register");
    await assertCommonA11yInvariants(page, "/register");
    await page.getByRole("button", { name: "Create account" }).click();
    await assertDescribedByErrors(
      page,
      ["register-display-name", "register-username", "register-email", "register-password"],
      "/register",
    );

    // View 3: /forgot-password
    await page.goto("/forgot-password");
    await assertCommonA11yInvariants(page, "/forgot-password");
    await page.getByRole("button", { name: "Send recovery link" }).click();
    await assertDescribedByErrors(page, ["forgot-password-email"], "/forgot-password");

    // View 4: /reset-password (invalid/missing link view)
    await page.goto("/reset-password");
    await expect(page.getByRole("heading", { name: "Recovery link unavailable" })).toBeVisible();
    await assertCommonA11yInvariants(page, "/reset-password (invalid)");

    // Mobile viewport (390x844) touch targets for guest-accessible views.
    await page.setViewportSize({ width: 390, height: 844 });
    for (const route of ["/login", "/register", "/forgot-password", "/reset-password"]) {
      await page.goto(route);
      await assertMobileTouchTargets(page, `${route} (mobile)`);
    }
    await page.setViewportSize({ width: 1280, height: 720 });

    // Create account + sign in for Views 5, 6, 7.
    const account = await createAccountAndSignIn(page, request);

    // View 5: / (minimal authenticated landing view)
    await assertCommonA11yInvariants(page, "/");

    // View 6: /settings
    await page.getByRole("link", { name: "Account settings" }).click();
    await expect(page).toHaveURL(/\/settings$/);
    await assertCommonA11yInvariants(page, "/settings");
    await page.getByLabel("Display name").fill("   ");
    await page.getByRole("button", { name: "Save changes" }).click();
    await assertDescribedByErrors(page, ["settings-display-name"], "/settings");

    // View 7: /reset-password?token=... (valid token form view)
    const resetPath = await requestFreshResetPath(request, account.email);
    const view7Refresh = page.waitForResponse(
      (res) => res.url().includes("/api/v1/auth/refresh") && res.request().method() === "POST",
    );
    await page.goto(resetPath);
    await view7Refresh;
    await expect(page.getByRole("heading", { name: "Choose a new password" })).toBeVisible();
    await assertCommonA11yInvariants(page, "/reset-password (valid)");
    await page.getByLabel("New password", { exact: true }).fill("weak");
    await page.getByLabel("Confirm new password").fill("different");
    await page.getByRole("button", { name: "Update password" }).click();
    await assertDescribedByErrors(
      page,
      ["reset-new-password", "reset-confirm-password"],
      "/reset-password (valid)",
    );

    // Mobile viewport (390x844) touch targets for authenticated + valid-reset views.
    await page.setViewportSize({ width: 390, height: 844 });

    const mobileResetPath = await requestFreshResetPath(request, account.email);
    const mobileResetRefresh = page.waitForResponse(
      (res) => res.url().includes("/api/v1/auth/refresh") && res.request().method() === "POST",
    );
    await page.goto(mobileResetPath);
    await mobileResetRefresh;
    await expect(page.getByRole("heading", { name: "Choose a new password" })).toBeVisible();
    await assertMobileTouchTargets(page, "/reset-password (valid, mobile)");

    await page.goto("/");
    await expect(page.getByRole("heading", { name: "No conversations yet" })).toBeVisible();
    await assertMobileTouchTargets(page, "/ (mobile)");

    await page.goto("/settings");
    await expect(page.getByRole("heading", { name: "Account settings" })).toBeVisible();
    await assertMobileTouchTargets(page, "/settings (mobile)");
  });
});
