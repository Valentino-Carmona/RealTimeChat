import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const SPANISH_COPY_PATTERN =
  /\b(iniciar sesión|registrarse|crear cuenta|contraseña|olvidaste|cerrar sesión|configuración|correo electrónico|guardar cambios|volver|error de validación|usuario o correo|conversaciones|buscar|nuevo grupo|atrás)\b/i;

const UNAVAILABLE_NOTICE_TEXT = "That conversation is not available.";

const LONG_PARTNER_DISPLAY_NAME = `${"L".repeat(49)}👋`;

interface ConversationPartnerFixture {
  readonly id: string;
  readonly displayName: string;
  readonly username: string;
  readonly email: string;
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

interface OpenDmApiResponse {
  conversation: {
    id: string;
    type: "dm";
    partner: {
      id: string;
      display_name: string;
      username: string;
    };
    created_at: string;
    last_message_at: string | null;
  };
  created: boolean;
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `sh${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
}

async function resetTestSeams(request: APIRequestContext): Promise<void> {
  expect((await request.delete(`${API_BASE_URL}/api/v1/__test__/outbox`)).status()).toBe(204);
  expect((await request.delete(`${API_BASE_URL}/api/v1/__test__/rate-limits`)).status()).toBe(204);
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

async function createDmViaApi(
  request: APIRequestContext,
  accessToken: string,
  recipientId: string,
): Promise<OpenDmApiResponse> {
  const response = await request.post(`${API_BASE_URL}/api/v1/conversations/dm`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: { recipient_id: recipientId },
  });
  expect([200, 201]).toContain(response.status());
  return (await response.json()) as OpenDmApiResponse;
}

async function seedMessagesViaApi(
  request: APIRequestContext,
  conversationId: string,
  messages: ReadonlyArray<{ sender_id: string; body: string; created_at: string }>,
): Promise<void> {
  const response = await request.post(`${API_BASE_URL}/api/v1/__test__/seed-messages`, {
    data: { conversation_id: conversationId, messages },
  });
  expect(response.status()).toBe(201);
}

async function createPartnerDmFixture(
  request: APIRequestContext,
  owner: AuthSessionResponse,
  options?: {
    readonly partnerADisplayName?: string;
    readonly partnerBDisplayName?: string;
    readonly seedInitialMessages?: boolean;
  },
): Promise<{
  readonly dmAId: string;
  readonly dmBId: string;
  readonly partnerA: ConversationPartnerFixture;
  readonly partnerB: ConversationPartnerFixture;
}> {
  const idA = uniqueSuffix();
  const idB = uniqueSuffix();
  const partnerADisplayName = options?.partnerADisplayName ?? "Conversation Alpha";
  const partnerBDisplayName = options?.partnerBDisplayName ?? "Conversation Beta";

  const authA = await registerViaApi(request, {
    displayName: partnerADisplayName,
    username: `Alpha_${idA}`,
    email: `alpha_${idA}@example.com`,
    password: "Str0ng!Pass1",
  });
  const authB = await registerViaApi(request, {
    displayName: partnerBDisplayName,
    username: `Beta_${idB}`,
    email: `beta_${idB}@example.com`,
    password: "Str0ng!Pass1",
  });

  const dmA = await createDmViaApi(request, owner.access_token, authA.user.id);
  const dmB = await createDmViaApi(request, owner.access_token, authB.user.id);

  if (options?.seedInitialMessages) {
    const now = new Date().toISOString();
    await seedMessagesViaApi(request, dmA.conversation.id, [
      { sender_id: authA.user.id, body: "Hello from Alpha", created_at: now },
    ]);
    await seedMessagesViaApi(request, dmB.conversation.id, [
      { sender_id: authB.user.id, body: "Hello from Beta", created_at: now },
    ]);
  }

  return {
    dmAId: dmA.conversation.id,
    dmBId: dmB.conversation.id,
    partnerA: {
      id: authA.user.id,
      displayName: partnerADisplayName,
      username: authA.user.username,
      email: authA.user.email,
    },
    partnerB: {
      id: authB.user.id,
      displayName: partnerBDisplayName,
      username: authB.user.username,
      email: authB.user.email,
    },
  };
}

async function signInViaUi(page: Page, identifier: string, password: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Username or email").fill(identifier);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/$/);
}

async function assertNoHorizontalOverflow(page: Page, contextLabel: string): Promise<void> {
  const metrics = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  expect(
    metrics.scrollWidth,
    `Horizontal overflow detected (${contextLabel}): scrollWidth=${metrics.scrollWidth} > clientWidth=${metrics.clientWidth}`,
  ).toBeLessThanOrEqual(metrics.clientWidth);
}

async function assertNoProhibitedControls(page: Page, contextLabel: string): Promise<void> {
  // Only directory search (<input type="search">) and active-DM composer (<textarea>) are allowed.
  await expect(page.locator('input[type="file"], select'), `Unexpected file/select inputs in ${contextLabel}`).toHaveCount(0);
  const nonSearchInputs = page.locator('input:not([type="search"])');
  await expect(nonSearchInputs, `Unexpected non-search inputs in ${contextLabel}`).toHaveCount(0);

  // Zero duplicate settings shortcuts inside empty states ("New group" is allowed since 008 US-15).
  for (const label of ["Manage display name"]) {
    await expect(
      page.getByRole("button", { name: label, exact: true }),
      `Unexpected button "${label}" in ${contextLabel}`,
    ).toHaveCount(0);
    await expect(
      page.getByRole("link", { name: label, exact: true }),
      `Unexpected link "${label}" in ${contextLabel}`,
    ).toHaveCount(0);
  }

  // Strictly one Account settings link (in header, never duplicated in empty states).
  await expect(page.getByRole("link", { name: "Account settings" })).toHaveCount(1);
}

async function assertTouchTargetsAtLeast44px(page: Page, viewName: string): Promise<void> {
  const smallTargets = await page.evaluate(() => {
    const controls = Array.from(document.querySelectorAll<HTMLElement>("a, button"));
    const failures: string[] = [];
    for (const control of controls) {
      const rect = control.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) {
        continue;
      }
      const ariaLabel = control.getAttribute("aria-label") ?? "";
      // Inline bubble timestamp metadata stays compact per contracts/ui-routes.md §6.
      if (ariaLabel.startsWith("Message details, sent ")) {
        continue;
      }
      const isIconOnly = ariaLabel === "Back" || ariaLabel === "Dismiss notice";
      const tooShort = rect.height < 43.5;
      const tooNarrow = isIconOnly && rect.width < 43.5;
      if (tooShort || tooNarrow) {
        const label = control.getAttribute("aria-label") || control.textContent?.trim() || control.tagName;
        failures.push(`${control.tagName} "${label}" ${rect.width.toFixed(1)}x${rect.height.toFixed(1)}px`);
      }
    }
    return failures;
  });
  expect(smallTargets, `Touch targets below 44px on ${viewName}`).toEqual([]);
}

async function assertShellA11yInvariants(
  page: Page,
  viewName: string,
  options?: { readonly focusKey?: "Tab" | "Shift+Tab" },
): Promise<void> {
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("main"), `Expected exactly 1 <main> on ${viewName}`).toHaveCount(1);
  await expect(page.locator("h1"), `Expected exactly 1 <h1> on ${viewName}`).toHaveCount(1);
  await expect(page.locator("h1")).toBeVisible();

  // Check visible keyboard focus indicator.
  const focusKey = options?.focusKey ?? "Tab";
  if (focusKey === "Tab") {
    await page.evaluate(() => {
      (document.activeElement as HTMLElement | null)?.blur?.();
    });
  }
  await page.keyboard.press(focusKey);
  const focusCheck = await page.evaluate(() => {
    const active = document.activeElement as HTMLElement | null;
    if (!active || active === document.body) {
      return { focused: false, hasVisibleFocus: false };
    }
    const style = window.getComputedStyle(active);
    const hasOutline = style.outlineStyle !== "none" && Number.parseFloat(style.outlineWidth) >= 1;
    const hasBoxShadow = style.boxShadow !== "none" && style.boxShadow.length > 0;
    return { focused: true, hasVisibleFocus: hasOutline || hasBoxShadow };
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

    function contrastRatio(fg: [number, number, number], bg: [number, number, number]): number {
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

  const bodyText = await page.locator("body").innerText();
  expect(bodyText, `Unexpected non-English copy on ${viewName}`).not.toMatch(SPANISH_COPY_PATTERN);
}

test.describe("Responsive app shell end-to-end journeys (V-01..V-07)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: renders calm zero-conversation empty states on desktop and mobile with zero fake controls or overflow", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Zero_${id}`;
    const email = `zero_${id}@example.com`;
    const password = "Str0ng!Pass1";

    await registerViaApi(request, {
      displayName: "Zero User",
      username,
      email,
      password,
    });

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, username, password);

    const aside = page.locator('aside[aria-label="Conversations"]');
    const main = page.locator("main");
    await expect(aside).toBeVisible();
    await expect(main).toBeVisible();
    await expect(aside.locator("h2", { hasText: "No conversations yet" })).toBeVisible();
    await expect(aside.locator("p", { hasText: /search the directory/i })).toHaveCount(0);
    await expect(main.locator("h1", { hasText: "Start a conversation" })).toBeVisible();
    await expect(main.getByText(/search for a person by name or @username/i)).toBeVisible();
    await expect(main.getByText(/create a new group/i)).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Back" })).toHaveCount(0);
    await expect(page.locator('nav[aria-label="Conversation list"]')).toHaveCount(0);
    await assertNoProhibitedControls(page, "desktop zero-chat");
    await assertNoHorizontalOverflow(page, "desktop 1280x720 zero-chat");

    for (const viewport of [
      { width: 390, height: 844 },
      { width: 320, height: 640 },
    ]) {
      await page.setViewportSize(viewport);
      await expect(page.locator('aside[aria-label="Conversations"]')).toHaveCount(0);
      await expect(page.locator('main[aria-label="Conversations"]')).toBeVisible();
      await expect(page.locator("h1", { hasText: "No conversations yet" })).toBeVisible();
      await expect(page.getByText(/search for a person above/i)).toBeVisible();
      await expect(page.getByText(/create a new group/i)).toHaveCount(0);
      await expect(page.getByRole("button", { name: "Back" })).toHaveCount(0);
      await assertNoProhibitedControls(page, `mobile ${viewport.width}x${viewport.height} zero-chat`);
      await assertNoHorizontalOverflow(page, `mobile ${viewport.width}x${viewport.height} zero-chat`);
      await assertTouchTargetsAtLeast44px(page, `mobile ${viewport.width}x${viewport.height} zero-chat`);
    }
  });

  test("V-02: handles desktop split selection, zero-stack switching, idempotency, Back, and Escape", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Desk_${id}`;
    const email = `desk_${id}@example.com`;
    const password = "Str0ng!Pass1";

    const owner = await registerViaApi(request, {
      displayName: "Desktop User",
      username,
      email,
      password,
    });
    const { dmAId, dmBId } = await createPartnerDmFixture(request, owner);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, username, password);

    const aside = page.locator('aside[aria-label="Conversations"]');
    const main = page.locator("main");
    await expect(aside).toBeVisible();
    await expect(main.locator("h1", { hasText: "Select a conversation" })).toBeVisible();
    await assertNoHorizontalOverflow(page, "desktop unselected");

    // Pressing Escape when unselected is a safe no-op.
    const urlBeforeEscape = page.url();
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL(urlBeforeEscape);
    await expect(main.locator("h1", { hasText: "Select a conversation" })).toBeVisible();

    const historyBeforeSelect = await page.evaluate(() => window.history.length);

    // Select Conversation A.
    const btnA = page.locator(`button[data-conversation-id="${dmAId}"]`);
    const btnB = page.locator(`button[data-conversation-id="${dmBId}"]`);
    await btnA.click();

    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
    await expect(aside).toBeVisible();
    await expect(main.locator("h1", { hasText: "Conversation Alpha" })).toBeVisible();
    await expect(btnA).toHaveAttribute("aria-current", "page");
    await expect(btnB).not.toHaveAttribute("aria-current");
    await expect(page.getByRole("button", { name: "Back" })).toHaveCount(0);

    // Confirm zero overlap between sidebar and active panel.
    const asideBox = await aside.boundingBox();
    const mainBox = await main.boundingBox();
    expect(asideBox).not.toBeNull();
    expect(mainBox).not.toBeNull();
    expect(asideBox!.x + asideBox!.width).toBeLessThanOrEqual(mainBox!.x + 1);

    const historyAfterSelectA = await page.evaluate(() => window.history.length);
    expect(historyAfterSelectA).toBe(historyBeforeSelect + 1);

    // Switch A -> B replaces history entry (no chat-to-chat stack).
    await btnB.click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmBId}$`));
    await expect(main.locator("h1", { hasText: "Conversation Beta" })).toBeVisible();
    await expect(btnB).toHaveAttribute("aria-current", "page");
    await expect(btnA).not.toHaveAttribute("aria-current");
    expect(await page.evaluate(() => window.history.length)).toBe(historyAfterSelectA);

    // Re-selecting already-active B is idempotent.
    await btnB.click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmBId}$`));
    await expect(main.locator("h1", { hasText: "Conversation Beta" })).toBeVisible();
    expect(await page.evaluate(() => window.history.length)).toBe(historyAfterSelectA);

    // Single browser Back returns directly to /.
    await page.goBack();
    await expect(page).toHaveURL(/\/$/);
    await expect(main.locator("h1", { hasText: "Select a conversation" })).toBeVisible();

    // Open A again and press Escape outside text inputs to deselect cleanly.
    await btnA.click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
    await expect(main.locator("h1", { hasText: "Conversation Alpha" })).toBeVisible();
    await expect(btnA).toHaveAttribute("aria-current", "page");
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL(/\/$/);
    await expect(main.locator("h1", { hasText: "Select a conversation" })).toBeVisible();
    await assertNoHorizontalOverflow(page, "desktop after Escape");
  });

  test("V-03: handles mobile single-pane switching, focus placement/restoration, browser Back, and cold direct link", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Mob_${id}`;
    const email = `mob_${id}@example.com`;
    const password = "Str0ng!Pass1";

    const owner = await registerViaApi(request, {
      displayName: "Mobile User",
      username,
      email,
      password,
    });
    const { dmAId, dmBId } = await createPartnerDmFixture(request, owner);

    for (const viewport of [
      { width: 390, height: 844 },
      { width: 320, height: 640 },
    ]) {
      await page.setViewportSize(viewport);
      if (viewport.width === 390) {
        await signInViaUi(page, username, password);
      } else {
        await page.goto("/");
      }

      const listMain = page.locator('main[aria-label="Conversations"]');
      await expect(listMain).toBeVisible();
      await expect(page.locator('main[aria-label="Active conversation"]')).toHaveCount(0);
      await expect(page.locator("h1", { hasText: "Conversations" })).toBeVisible();
      await assertNoHorizontalOverflow(page, `mobile ${viewport.width}x${viewport.height} list`);

      // Open Conversation A.
      const btnA = page.locator(`button[data-conversation-id="${dmAId}"]`);
      await btnA.click();

      await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
      await expect(page.locator('main[aria-label="Conversations"]')).toHaveCount(0);
      const activeMain = page.locator('main[aria-label="Active conversation"]');
      await expect(activeMain).toBeVisible();

      const backButton = activeMain.getByRole("button", { name: "Back" });
      const titleHeading = activeMain.locator("h1");
      await expect(backButton).toBeVisible();
      await expect(titleHeading).toHaveText("Conversation Alpha");
      await expect(titleHeading).toBeFocused();

      // Never invoke browser fullscreen API.
      expect(await page.evaluate(() => document.fullscreenElement)).toBeNull();

      // Back button immediately precedes h1 in DOM order.
      const precedesHeading = await page.evaluate(() => {
        const back = document.querySelector('main[aria-label="Active conversation"] button[aria-label="Back"]');
        const heading = document.querySelector('main[aria-label="Active conversation"] h1');
        if (!back || !heading) {
          return false;
        }
        return Boolean(back.compareDocumentPosition(heading) & Node.DOCUMENT_POSITION_FOLLOWING);
      });
      expect(precedesHeading).toBe(true);

      await assertTouchTargetsAtLeast44px(page, `mobile ${viewport.width}x${viewport.height} active`);
      await assertNoHorizontalOverflow(page, `mobile ${viewport.width}x${viewport.height} active`);

      // On-screen Back returns to / in one step and restores focus to A's button.
      await backButton.click();
      await expect(page).toHaveURL(/\/$/);
      await expect(page.locator('main[aria-label="Conversations"]')).toBeVisible();
      await expect(page.locator(`button[data-conversation-id="${dmAId}"]`)).toBeFocused();

      // Reopen A and verify browser Back returns to / in one step.
      await page.locator(`button[data-conversation-id="${dmAId}"]`).click();
      await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
      await page.goBack();
      await expect(page).toHaveURL(/\/$/);
      await expect(page.locator('main[aria-label="Conversations"]')).toBeVisible();
    }

    // Cold direct-link entry to /conversations/:dmBId returns to / via on-screen Back without exiting.
    const coldTab = await page.context().newPage();
    await coldTab.setViewportSize({ width: 390, height: 844 });
    await coldTab.goto(`/conversations/${dmBId}`);

    const coldMain = coldTab.locator('main[aria-label="Active conversation"]');
    await expect(coldMain.locator("h1", { hasText: "Conversation Beta" })).toBeVisible();
    await expect(coldMain.locator("h1")).toBeFocused();
    await coldMain.getByRole("button", { name: "Back" }).click();
    await expect(coldTab).toHaveURL(/\/$/);
    await expect(coldTab.locator('main[aria-label="Conversations"]')).toBeVisible();
    await coldTab.close();
  });

  test("V-04: preserves selected and unselected states across dynamic desktop <-> mobile resizes", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Resize_${id}`;
    const email = `resize_${id}@example.com`;
    const password = "Str0ng!Pass1";

    const owner = await registerViaApi(request, {
      displayName: "Resize User",
      username,
      email,
      password,
    });
    const { dmAId } = await createPartnerDmFixture(request, owner);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, username, password);

    // Unselected state preserved desktop -> mobile -> desktop.
    await expect(page.locator("h1", { hasText: "Select a conversation" })).toBeVisible();
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page).toHaveURL(/\/$/);
    await expect(page.locator('main[aria-label="Conversations"]')).toBeVisible();
    await expect(page.locator("h1", { hasText: "Conversations" })).toBeVisible();
    await assertNoHorizontalOverflow(page, "resize unselected mobile");

    await page.setViewportSize({ width: 1280, height: 720 });
    await expect(page).toHaveURL(/\/$/);
    await expect(page.locator('aside[aria-label="Conversations"]')).toBeVisible();
    await expect(page.locator("h1", { hasText: "Select a conversation" })).toBeVisible();
    await assertNoHorizontalOverflow(page, "resize unselected desktop");

    // Active conversation preserved desktop -> mobile -> desktop.
    await page.locator(`button[data-conversation-id="${dmAId}"]`).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
    await expect(page.locator("h1", { hasText: "Conversation Alpha" })).toBeVisible();

    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
    await expect(page.locator('main[aria-label="Conversations"]')).toHaveCount(0);
    await expect(page.locator('main[aria-label="Active conversation"]')).toBeVisible();
    await expect(page.getByRole("button", { name: "Back" })).toBeVisible();
    await expect(page.locator("h1", { hasText: "Conversation Alpha" })).toBeFocused();
    await assertNoHorizontalOverflow(page, "resize active mobile");

    await page.setViewportSize({ width: 1280, height: 720 });
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
    await expect(page.locator('aside[aria-label="Conversations"]')).toBeVisible();
    await expect(page.locator('main[aria-label="Active conversation"]')).toBeVisible();
    await expect(page.getByRole("button", { name: "Back" })).toHaveCount(0);
    await assertNoHorizontalOverflow(page, "resize active desktop");
  });

  test("V-05: redirects unknown, malformed, nested, and dynamically removed conversations with dismissible neutral notice", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `Unavail_${id}`;
    const email = `unavail_${id}@example.com`;
    const password = "Str0ng!Pass1";

    const owner = await registerViaApi(request, {
      displayName: "Notice User",
      username,
      email,
      password,
    });
    const { dmAId, dmBId } = await createPartnerDmFixture(request, owner);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, username, password);

    const noticeBanner = page.getByRole("status").filter({ hasText: UNAVAILABLE_NOTICE_TEXT });

    // Unknown ID redirects cleanly with neutral notice.
    await page.goto("/conversations/does-not-exist");
    await expect(page).toHaveURL(/\/$/);
    await expect(noticeBanner).toBeVisible();
    const noticeText = await noticeBanner.innerText();
    expect(noticeText.toLowerCase()).not.toContain("does-not-exist");
    expect(noticeText.toLowerCase()).not.toContain("404");
    expect(noticeText.toLowerCase()).not.toContain("forbidden");

    // Dismiss button (>= 44x44px) hides notice; reload does not resurrect it.
    const dismissButton = page.getByRole("button", { name: "Dismiss notice" });
    const dismissBox = await dismissButton.boundingBox();
    expect(dismissBox).not.toBeNull();
    expect(dismissBox!.width).toBeGreaterThanOrEqual(43.5);
    expect(dismissBox!.height).toBeGreaterThanOrEqual(43.5);
    await dismissButton.click();
    await expect(noticeBanner).toHaveCount(0);

    await page.reload();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("link", { name: "Account settings" })).toBeVisible();
    await expect(noticeBanner).toHaveCount(0);

    // Malformed / encoded ID triggers notice again after previous dismissal.
    await page.goto("/conversations/bad%20id");
    await expect(page).toHaveURL(/\/$/);
    await expect(noticeBanner).toBeVisible();
    await page.getByRole("button", { name: "Dismiss notice" }).click();
    await expect(noticeBanner).toHaveCount(0);

    // Nested malformed path /conversations/a/b redirects with neutral notice.
    await page.goto("/conversations/a/b");
    await expect(page).toHaveURL(/\/$/);
    await expect(noticeBanner).toBeVisible();
    await page.getByRole("button", { name: "Dismiss notice" }).click();

    // Removing the currently active conversation live redirects with notice.
    await page.locator(`button[data-conversation-id="${dmAId}"]`).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));

    await page.route("**/api/v1/conversations?*", async (route) => {
      if (route.request().method() !== "GET") {
        await route.continue();
        return;
      }
      const response = await route.fetch();
      const body = (await response.json()) as { items: Array<{ id: string }> };
      await route.fulfill({
        response,
        json: { ...body, items: body.items.filter((item) => item.id !== dmAId) },
      });
    });
    await page.route(`**/api/v1/conversations/${dmAId}`, async (route) => {
      await route.fulfill({
        status: 404,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "conversation_unavailable",
            message: UNAVAILABLE_NOTICE_TEXT,
            field_errors: {},
          },
        }),
      });
    });
    await page.goto(`/conversations/${dmAId}`);
    await expect(page).toHaveURL(/\/$/);
    await expect(noticeBanner).toBeVisible();
    await expect(page.locator(`button[data-conversation-id="${dmAId}"]`)).toHaveCount(0);
    await expect(page.locator(`button[data-conversation-id="${dmBId}"]`)).toBeVisible();

    // Selecting a valid conversation clears the notice immediately.
    await page.locator(`button[data-conversation-id="${dmBId}"]`).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmBId}$`));
    await expect(noticeBanner).toHaveCount(0);
  });

  test("V-06: protects unauthenticated/loading states, truncates long names at 320px, completes Settings round trip, and isolates sign-out", async ({
    browser,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `CaseUser_${id}`;
    const email = `case_${id}@example.com`;
    const password = "Str0ng!Pass1";
    const doubleSpaceName = "Alex  Rivera";
    const longEmojiName = `${"A".repeat(49)}👋`;

    const owner = await registerViaApi(request, {
      displayName: doubleSpaceName,
      username,
      email,
      password,
    });
    const { dmAId, dmBId } = await createPartnerDmFixture(request, owner, {
      partnerADisplayName: LONG_PARTNER_DISPLAY_NAME,
      partnerBDisplayName: "Conversation Beta",
      seedInitialMessages: true,
    });

    const context = await browser.newContext();
    const page = await context.newPage();

    // Unauthenticated direct access exposes zero shell/chat data and redirects to /login.
    await page.goto(`/conversations/${dmAId}`);
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByText(LONG_PARTNER_DISPLAY_NAME)).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Account settings" })).toHaveCount(0);

    await signInViaUi(page, username, password);

    // Loading state shows only "Checking your session..." with zero shell or conversation data.
    let releaseRefresh: (() => void) | null = null;
    const refreshHold = new Promise<void>((resolve) => {
      releaseRefresh = resolve;
    });
    let intercepted = false;
    await page.route("**/api/v1/auth/refresh", async (route) => {
      if (!intercepted) {
        intercepted = true;
        await refreshHold;
      }
      await route.continue();
    });

    const gotoPromise = page.goto(`/conversations/${dmAId}`, { waitUntil: "commit" });
    await expect(page.getByText("Checking your session...")).toBeVisible();
    await expect(page.getByRole("link", { name: "Account settings" })).toHaveCount(0);
    await expect(page.getByText(LONG_PARTNER_DISPLAY_NAME)).toHaveCount(0);
    releaseRefresh!();
    await gotoPromise;
    await page.unroute("**/api/v1/auth/refresh");
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));

    // Consecutive internal spaces preserved in header <p> and long title truncates cleanly at 320px.
    await page.setViewportSize({ width: 320, height: 640 });
    await assertNoHorizontalOverflow(page, "320px long conversation title active");
    await page.getByRole("button", { name: "Back" }).click();
    await expect(page).toHaveURL(/\/$/);
    expect(await page.locator("header p").first().textContent()).toBe(doubleSpaceName);
    await expect(page.getByText(`@${username}`)).toBeVisible();
    await assertNoHorizontalOverflow(page, "320px double-space display name & long title list");

    // SettingsPage round trip from an open conversation always returns to / (unselected) with updated display name.
    await page.setViewportSize({ width: 1280, height: 720 });
    await page.locator(`button[data-conversation-id="${dmAId}"]`).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
    await page.getByRole("link", { name: "Account settings" }).click();
    await expect(page).toHaveURL(/\/settings$/);

    await page.getByLabel("Display name").fill(longEmojiName);
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Display name updated." })).toBeVisible();
    await page.getByRole("link", { name: "Back to app" }).click();

    await expect(page).toHaveURL(/\/$/);
    expect(await page.locator("header p").first().textContent()).toBe(longEmojiName);
    await expect(page.getByText(`@${username}`)).toBeVisible();

    // 50-code-point unspaced + emoji display name truncates cleanly at 320px.
    await page.setViewportSize({ width: 320, height: 640 });
    await assertNoHorizontalOverflow(page, "320px 50-char emoji display name");
    await assertTouchTargetsAtLeast44px(page, "320px 50-char emoji display name");

    // Sign out from header while a conversation is active clears state and blocks Back.
    await page.setViewportSize({ width: 1280, height: 720 });
    await page.locator(`button[data-conversation-id="${dmBId}"]`).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmBId}$`));
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByText("Conversation Beta")).toHaveCount(0);

    await page.goBack();
    await expect(page).toHaveURL(/\/login$/);
    await page.goto(`/conversations/${dmBId}`);
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByText("Conversation Beta")).toHaveCount(0);

    // Multi-tab sign-out: signing out in Tab 2 immediately clears active conversation in Tab 1.
    await signInViaUi(page, username, password);
    await page.locator(`button[data-conversation-id="${dmBId}"]`).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmBId}$`));

    const siblingTab = await context.newPage();
    await siblingTab.goto("/");
    await expect(siblingTab.getByText(`@${username}`)).toBeVisible();
    await siblingTab.getByRole("button", { name: "Sign out" }).click();

    await expect(siblingTab).toHaveURL(/\/login$/);
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByText("Conversation Beta")).toHaveCount(0);
    await context.close();
  });

  test("V-07: verifies WCAG 2.2 AA landmarks, focus rings, contrast, touch targets, and English-only copy across shell states", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const username = `A11yShell_${id}`;
    const email = `a11yshell_${id}@example.com`;
    const password = "Str0ng!Pass1";

    const owner = await registerViaApi(request, {
      displayName: "Accessible User",
      username,
      email,
      password,
    });

    // Zero-conversation desktop & mobile states.
    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, username, password);
    await assertShellA11yInvariants(page, "desktop zero-chat");

    await page.setViewportSize({ width: 390, height: 844 });
    await assertShellA11yInvariants(page, "mobile zero-chat");
    await assertTouchTargetsAtLeast44px(page, "mobile zero-chat");

    // Populated desktop unselected, desktop active, and notice states.
    const { dmAId } = await createPartnerDmFixture(request, owner, { seedInitialMessages: true });
    await page.setViewportSize({ width: 1280, height: 720 });
    await page.goto("/");
    await assertShellA11yInvariants(page, "desktop unselected");

    await page.locator(`button[data-conversation-id="${dmAId}"]`).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
    await assertShellA11yInvariants(page, "desktop active");

    await page.goto("/conversations/missing-for-a11y");
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("status").filter({ hasText: UNAVAILABLE_NOTICE_TEXT })).toBeVisible();
    await assertShellA11yInvariants(page, "desktop unavailable notice");

    // Populated mobile list, notice, and active states.
    await page.setViewportSize({ width: 390, height: 844 });
    await assertShellA11yInvariants(page, "mobile list with notice");
    await assertTouchTargetsAtLeast44px(page, "mobile list with notice");

    await page.locator(`button[data-conversation-id="${dmAId}"]`).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmAId}$`));
    await expect(page.locator('main[aria-label="Active conversation"] h1')).toBeFocused();
    await assertShellA11yInvariants(page, "mobile active", { focusKey: "Shift+Tab" });
    await assertTouchTargetsAtLeast44px(page, "mobile active");
  });
});
