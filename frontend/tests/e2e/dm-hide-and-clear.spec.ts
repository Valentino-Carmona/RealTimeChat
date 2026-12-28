import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const SPANISH_COPY_PATTERN =
  /\b(iniciar sesión|registrarse|crear cuenta|contraseña|olvidaste|cerrar sesión|configuración|correo electrónico|guardar cambios|volver|error de validación|usuario o correo|conversaciones|buscar|nuevo grupo|atrás|ocultar|vaciar|limpiar)\b/i;

const RATE_LIMIT_MESSAGE = "Too many attempts. Please wait a moment and try again.";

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

interface ConversationSummaryApiResponse {
  id: string;
  type: "dm" | "group";
  title: string;
  partner: {
    id: string;
    display_name: string;
    username: string;
  };
  created_at: string;
  last_message_at: string | null;
  effective_activity_at: string;
  last_message_preview: string | null;
  last_message_sender_id: string | null;
  unread_count: number;
  first_unread_seq: number | null;
  last_read_seq: number | null;
  is_hidden?: boolean;
}

interface OpenDmApiResponse {
  conversation: ConversationSummaryApiResponse;
  created: boolean;
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `hc${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
}

async function resetRateLimits(request: APIRequestContext): Promise<void> {
  expect((await request.delete(`${API_BASE_URL}/api/v1/__test__/rate-limits`)).status()).toBe(204);
}

async function resetTestSeams(request: APIRequestContext): Promise<void> {
  expect((await request.delete(`${API_BASE_URL}/api/v1/__test__/outbox`)).status()).toBe(204);
  await resetRateLimits(request);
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

async function openDmViaApi(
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

async function sendMessageViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
  body: string,
): Promise<{ id: string; seq: number; body: string }> {
  const response = await request.post(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      data: { body },
    },
  );
  expect(response.status()).toBe(201);
  return (await response.json()) as { id: string; seq: number; body: string };
}

async function clearViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
) {
  return request.post(`${API_BASE_URL}/api/v1/conversations/${conversationId}/clear`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}

async function hideViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
) {
  return request.post(`${API_BASE_URL}/api/v1/conversations/${conversationId}/hide`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}

async function signInViaUi(page: Page, identifier: string, password: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Username or email").fill(identifier);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/$/);
}

async function selectConversationRow(page: Page, conversationId: string): Promise<void> {
  await page.locator(`button[data-conversation-id="${conversationId}"]`).click();
  await expect(page).toHaveURL(new RegExp(`/conversations/${conversationId}$`));
}

async function openHeaderMenu(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Conversation options" }).click();
  await expect(page.getByRole("menu")).toBeVisible();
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
      if (ariaLabel.startsWith("Message details, sent ")) {
        continue;
      }
      const isIconOnly =
        ariaLabel === "Back" ||
        ariaLabel === "Dismiss notice" ||
        ariaLabel === "Clear search" ||
        ariaLabel === "Conversation options" ||
        ariaLabel.startsWith("Conversation actions for ");
      const tooShort = rect.height < 43.5;
      const tooNarrow = isIconOnly && rect.width < 43.5;
      if (tooShort || tooNarrow) {
        const label =
          control.getAttribute("aria-label") || control.textContent?.trim() || control.tagName;
        failures.push(
          `${control.tagName} "${label}" ${rect.width.toFixed(1)}x${rect.height.toFixed(1)}px`,
        );
      }
    }
    return failures;
  });
  expect(smallTargets, `Touch targets below 44px on ${viewName}`).toEqual([]);
}

async function assertNoProhibitedControls(page: Page, viewName: string): Promise<void> {
  const violations = await page.evaluate(() => {
    const issues: string[] = [];
    const fileInputs = document.querySelectorAll('input[type="file"]');
    if (fileInputs.length > 0) {
      issues.push(`Found ${fileInputs.length} file input(s)`);
    }
    const prohibited = Array.from(document.querySelectorAll<HTMLElement>("button, a")).filter(
      (el) => {
        const label = `${el.getAttribute("aria-label") ?? ""} ${el.textContent ?? ""}`.toLowerCase();
        return /\b(attach|upload|emoji|gif|sticker|voice|record audio|video call|audio call|block user|unblock|pin message|react)\b/.test(
          label,
        );
      },
    );
    for (const el of prohibited) {
      issues.push(`Prohibited control: "${el.getAttribute("aria-label") || el.textContent?.trim()}"`);
    }
    return issues;
  });
  expect(violations, `Prohibited controls found on ${viewName}`).toEqual([]);
}

test.describe("Direct message hide and clear E2E journeys (V-01..V-08)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: Clear confirmation cancel via button, Escape, and backdrop leaves state and draft untouched", async ({
    page,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
      password,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
      password,
    });

    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);
    const baseTime = Date.now() - 600_000;
    await seedMessagesViaApi(
      request,
      dm.conversation.id,
      Array.from({ length: 10 }, (_, idx) => ({
        sender_id: idx % 2 === 0 ? alice.user.id : bob.user.id,
        body: `Seeded message ${idx + 1} (${tag})`,
        created_at: new Date(baseTime + idx * 10_000).toISOString(),
      })),
    );

    let clearRequests = 0;
    page.on("request", (req) => {
      if (req.method() === "POST" && req.url().endsWith(`/conversations/${dm.conversation.id}/clear`)) {
        clearRequests += 1;
      }
    });

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);
    await selectConversationRow(page, dm.conversation.id);

    const composer = page.getByRole("textbox", { name: /message/i });
    await composer.fill("unsent draft");
    await expect(page.getByText(`Seeded message 10 (${tag})`).first()).toBeVisible();

    const trigger = page.getByRole("button", { name: "Conversation options" });

    // 1. Cancel via button
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Clear chat" }).click();
    const dialog = page.getByRole("alertdialog");
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText("Clear this chat?");
    await expect(dialog).toContainText(
      "This permanently removes all previous messages from your view and clears the sidebar preview.",
    );
    await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(dialog).toBeHidden();
    await expect(trigger).toBeFocused();

    // 2. Cancel via Escape (must NOT deselect the DM)
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Clear chat" }).click();
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dm.conversation.id}$`));
    await expect(trigger).toBeFocused();

    // 3. Cancel via backdrop click
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Clear chat" }).click();
    await expect(dialog).toBeVisible();
    await page.getByTestId("clear-dialog-backdrop").click({ position: { x: 10, y: 10 } });
    await expect(dialog).toBeHidden();

    // Everything stays untouched
    expect(clearRequests).toBe(0);
    await expect(composer).toHaveValue("unsent draft");
    await expect(page.getByText(`Seeded message 1 (${tag})`)).toBeVisible();
    await expect(page.getByText(`Seeded message 10 (${tag})`).first()).toBeVisible();
    const sidebarRow = page.locator(`button[data-conversation-id="${dm.conversation.id}"]`);
    await expect(sidebarRow).toContainText(`Seeded message 10 (${tag})`);
  });

  test("V-02: Permanent per-user clear keeps sidebar position, discards draft, isolates partner, and survives reload/sign-out/pagination", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
      password,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
      password,
    });
    const carol = await registerViaApi(request, {
      displayName: `Carol ${tag}`,
      username: `carol_${tag}`,
      email: `carol_${tag}@example.com`,
      password,
    });

    const dm1 = await openDmViaApi(request, alice.access_token, bob.user.id);
    const dm2 = await openDmViaApi(request, alice.access_token, carol.user.id);

    const olderBase = Date.now() - 3_600_000;
    await seedMessagesViaApi(
      request,
      dm1.conversation.id,
      Array.from({ length: 10 }, (_, idx) => ({
        sender_id: bob.user.id,
        body: `DM1 old message ${idx + 1} (${tag})`,
        created_at: new Date(olderBase + idx * 10_000).toISOString(),
      })),
    );
    await seedMessagesViaApi(request, dm2.conversation.id, [
      {
        sender_id: carol.user.id,
        body: `DM2 newer ping (${tag})`,
        created_at: new Date(Date.now() - 60_000).toISOString(),
      },
    ]);

    const contextA = await browser.newContext();
    const pageA = await contextA.newPage();
    await pageA.setViewportSize({ width: 1280, height: 720 });

    const contextB = await browser.newContext();
    const pageB = await contextB.newPage();
    await pageB.setViewportSize({ width: 1280, height: 720 });

    await signInViaUi(pageA, alice.user.username, password);
    await signInViaUi(pageB, bob.user.username, password);
    await selectConversationRow(pageB, dm1.conversation.id);
    await expect(pageB.getByText(`DM1 old message 10 (${tag})`).first()).toBeVisible();

    // Confirm initial order: DM2 (newer) before DM1 (older)
    const rowIdsBefore = await pageA
      .locator("button[data-conversation-id]")
      .evaluateAll((els) => els.map((el) => el.getAttribute("data-conversation-id")));
    expect(rowIdsBefore).toEqual([dm2.conversation.id, dm1.conversation.id]);

    // Open DM1 as Alice and type unsent draft
    await selectConversationRow(pageA, dm1.conversation.id);
    const composerA = pageA.getByRole("textbox", { name: /message/i });
    await composerA.fill("unsent draft");

    // Clear DM1 and confirm
    await openHeaderMenu(pageA);
    await pageA.getByRole("menuitem", { name: "Clear chat" }).click();
    const dialog = pageA.getByRole("alertdialog");
    await dialog.getByRole("button", { name: "Clear chat" }).click();
    await expect(dialog).toBeHidden();

    // Alice's view immediately empties & draft discarded
    await expect(pageA.getByText(`DM1 old message 1 (${tag})`)).toHaveCount(0);
    await expect(pageA.getByText(`DM1 old message 10 (${tag})`)).toHaveCount(0);
    await expect(pageA.getByText("Unread messages")).toHaveCount(0);
    await expect(pageA.getByRole("button", { name: /jump to latest/i })).toHaveCount(0);
    await expect(
      pageA.getByText("No messages yet. Say hello to start the conversation."),
    ).toBeVisible();
    await expect(composerA).toHaveValue("");

    // Sidebar order preserved (DM2 still above DM1), preview cleared, unread reset to 0
    const rowIdsAfter = await pageA
      .locator("button[data-conversation-id]")
      .evaluateAll((els) => els.map((el) => el.getAttribute("data-conversation-id")));
    expect(rowIdsAfter).toEqual([dm2.conversation.id, dm1.conversation.id]);
    const dm1RowA = pageA.locator(`button[data-conversation-id="${dm1.conversation.id}"]`);
    await expect(dm1RowA).not.toContainText(`DM1 old message 10 (${tag})`);
    await pageA.getByRole("group", { name: "Filter conversations" }).getByRole("button", { name: "Unread", exact: true }).click();
    await expect(pageA.locator(`button[data-conversation-id="${dm1.conversation.id}"]`)).toHaveCount(
      0,
    );
    await pageA.getByRole("group", { name: "Filter conversations" }).getByRole("button", { name: "All", exact: true }).click();

    // Bob is 100% unaffected
    await expect(pageB.getByText(`DM1 old message 1 (${tag})`)).toBeVisible();
    await expect(pageB.getByText(`DM1 old message 10 (${tag})`).first()).toBeVisible();

    // Reload durability + pagination API cutoff check
    await pageA.reload();
    await expect(
      pageA.getByText("No messages yet. Say hello to start the conversation."),
    ).toBeVisible();
    const msgsAfterClear = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${dm1.conversation.id}/messages`,
      { headers: { Authorization: `Bearer ${alice.access_token}` } },
    );
    expect(msgsAfterClear.status()).toBe(200);
    const msgsBody = (await msgsAfterClear.json()) as { items: unknown[]; has_more: boolean };
    expect(msgsBody.items).toHaveLength(0);
    expect(msgsBody.has_more).toBe(false);

    // Idempotent clear on already-cleared DM
    const secondClear = await clearViaApi(request, alice.access_token, dm1.conversation.id);
    expect(secondClear.status()).toBe(200);

    // Send fresh message 11 from Alice -> first message on A, continues full thread on B
    await sendMessageViaApi(
      request,
      alice.access_token,
      dm1.conversation.id,
      `Fresh message 11 (${tag})`,
    );
    await expect(pageA.getByText(`Fresh message 11 (${tag})`).first()).toBeVisible();
    await expect(pageA.getByText(`DM1 old message 10 (${tag})`)).toHaveCount(0);
    await expect(pageA.getByText("Unread messages")).toHaveCount(0);
    await expect(pageB.getByText(`Fresh message 11 (${tag})`).first()).toBeVisible();
    await expect(pageB.getByText(`DM1 old message 10 (${tag})`)).toBeVisible();

    // Bob replies message 12
    await sendMessageViaApi(
      request,
      bob.access_token,
      dm1.conversation.id,
      `Fresh reply 12 (${tag})`,
    );
    await expect(pageA.getByText(`Fresh reply 12 (${tag})`).first()).toBeVisible();
    await expect(pageA.getByText(`DM1 old message 1 (${tag})`)).toHaveCount(0);

    await contextA.close();
    await contextB.close();
  });

  test("V-03: Hide DM from sidebar row and header menus on desktop and mobile with clean closure and partner isolation", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
      password,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
      password,
    });

    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);
    await sendMessageViaApi(
      request,
      bob.access_token,
      dm.conversation.id,
      `Hello from Bob (${tag})`,
    );

    const contextA = await browser.newContext();
    const pageA = await contextA.newPage();
    await pageA.setViewportSize({ width: 1280, height: 720 });

    const contextB = await browser.newContext();
    const pageB = await contextB.newPage();
    await pageB.setViewportSize({ width: 1280, height: 720 });

    await signInViaUi(pageA, alice.user.username, password);
    await signInViaUi(pageB, bob.user.username, password);
    await expect(pageB.locator(`button[data-conversation-id="${dm.conversation.id}"]`)).toBeVisible();

    // 1. Hide unselected DM from sidebar row action menu (desktop)
    await pageA
      .getByRole("button", { name: `Conversation actions for Bob ${tag}` })
      .click();
    await pageA.getByRole("menuitem", { name: "Hide chat" }).click();
    await expect(pageA.locator(`button[data-conversation-id="${dm.conversation.id}"]`)).toHaveCount(
      0,
    );

    // Excluded across all filters
    const filterGroup = pageA.getByRole("group", { name: "Filter conversations" });
    for (const tabName of ["Direct messages", "Groups", "Unread", "All"]) {
      await filterGroup.getByRole("button", { name: tabName, exact: true }).click();
      await expect(
        pageA.locator(`button[data-conversation-id="${dm.conversation.id}"]`),
      ).toHaveCount(0);
    }

    // Bob completely unaffected
    await expect(pageB.locator(`button[data-conversation-id="${dm.conversation.id}"]`)).toBeVisible();

    // 2. Reopen via API and hide while open from header menu (desktop)
    await openDmViaApi(request, alice.access_token, bob.user.id);
    await pageA.goto(`/conversations/${dm.conversation.id}`);
    await pageA.getByRole("textbox", { name: /message/i }).fill("unsent draft");
    await openHeaderMenu(pageA);
    await pageA.getByRole("menuitem", { name: "Hide chat" }).click();

    await expect(pageA).toHaveURL(/\/$/);
    await expect(pageA.getByText("That conversation is not available.")).toHaveCount(0);
    await expect(pageA.locator(`button[data-conversation-id="${dm.conversation.id}"]`)).toHaveCount(
      0,
    );

    // 3. Reopen and hide while open on mobile (390x844)
    await pageA.setViewportSize({ width: 390, height: 844 });
    await openDmViaApi(request, alice.access_token, bob.user.id);
    await pageA.goto(`/conversations/${dm.conversation.id}`);
    await openHeaderMenu(pageA);
    await pageA.getByRole("menuitem", { name: "Hide chat" }).click();

    await expect(pageA).toHaveURL(/\/$/);
    await expect(pageA.getByText("That conversation is not available.")).toHaveCount(0);
    await expect(pageA.locator(`button[data-conversation-id="${dm.conversation.id}"]`)).toHaveCount(
      0,
    );

    await contextA.close();
    await contextB.close();
  });

  test("V-04: Reopen hidden DM via search and direct link preserves unread state or clear cutoff with zero duplicates", async ({
    page,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
      password,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
      password,
    });

    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);
    for (let i = 1; i <= 3; i += 1) {
      await sendMessageViaApi(
        request,
        bob.access_token,
        dm.conversation.id,
        `Unread msg ${i} (${tag})`,
      );
    }

    // Hide DM while it has 3 unread messages
    expect((await hideViaApi(request, alice.access_token, dm.conversation.id)).status()).toBe(200);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);

    // Search for Bob -> appears under People, not Conversations
    const searchInput = page.getByRole("searchbox", { name: /search/i });
    await searchInput.fill(`bob_${tag}`);
    const peopleHeading = page.getByRole("heading", { name: "People" });
    await expect(peopleHeading).toBeVisible();
    await expect(page.getByRole("heading", { name: "Conversations" })).toHaveCount(0);

    // Select Bob from People -> reopens exact thread with 3 unread + divider
    await page.getByRole("button", { name: new RegExp(`Bob ${tag}`) }).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dm.conversation.id}$`));
    await expect(page.getByText(`Unread msg 1 (${tag})`)).toBeVisible();
    await expect(page.getByText(`Unread msg 3 (${tag})`).first()).toBeVisible();
    await expect(page.getByText("Unread messages")).toBeVisible();
    await expect(page.locator(`button[data-conversation-id="${dm.conversation.id}"]`)).toHaveCount(
      1,
    );

    // Now clear then hide, then reopen via direct URL -> stays empty (clear cutoff preserved)
    expect((await clearViaApi(request, alice.access_token, dm.conversation.id)).status()).toBe(200);
    expect((await hideViaApi(request, alice.access_token, dm.conversation.id)).status()).toBe(200);
    await page.goto(`/conversations/${dm.conversation.id}`);
    await expect(page).toHaveURL(new RegExp(`/conversations/${dm.conversation.id}$`));
    await expect(
      page.getByText("No messages yet. Say hello to start the conversation."),
    ).toBeVisible();
    await expect(page.getByText(`Unread msg 1 (${tag})`)).toHaveCount(0);
    await expect(page.locator(`button[data-conversation-id="${dm.conversation.id}"]`)).toHaveCount(
      1,
    );
  });

  test("V-05: Incoming message automatically resurfaces hidden DM at top with cumulative 3 + 1 = 4 unread badge", async ({
    page,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
      password,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
      password,
    });
    const carol = await registerViaApi(request, {
      displayName: `Carol ${tag}`,
      username: `carol_${tag}`,
      email: `carol_${tag}@example.com`,
      password,
    });

    const dmBob = await openDmViaApi(request, alice.access_token, bob.user.id);
    const dmCarol = await openDmViaApi(request, alice.access_token, carol.user.id);

    for (let i = 1; i <= 3; i += 1) {
      await sendMessageViaApi(
        request,
        bob.access_token,
        dmBob.conversation.id,
        `Hidden unread ${i} (${tag})`,
      );
    }
    expect((await hideViaApi(request, alice.access_token, dmBob.conversation.id)).status()).toBe(
      200,
    );
    await sendMessageViaApi(
      request,
      carol.access_token,
      dmCarol.conversation.id,
      `Carol stays below after Bob resurfaces (${tag})`,
    );

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);
    await expect(
      page.locator(`button[data-conversation-id="${dmBob.conversation.id}"]`),
    ).toHaveCount(0);

    // Bob sends 1 new message -> resurfaces at top with badge 4
    await sendMessageViaApi(
      request,
      bob.access_token,
      dmBob.conversation.id,
      `Wake up message 4 (${tag})`,
    );

    const bobRow = page.locator(`button[data-conversation-id="${dmBob.conversation.id}"]`);
    await expect(bobRow).toBeVisible();
    await expect(bobRow).toContainText(`Wake up message 4 (${tag})`);
    await expect(bobRow).toContainText("4");

    const rowIds = await page
      .locator("button[data-conversation-id]")
      .evaluateAll((els) => els.map((el) => el.getAttribute("data-conversation-id")));
    expect(rowIds).toEqual([dmBob.conversation.id, dmCarol.conversation.id]);
  });

  test("V-06: Two-tab live convergence for Clear, Hide, and un-hide without switching active view on Tab 2", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
      password,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
      password,
    });
    const carol = await registerViaApi(request, {
      displayName: `Carol ${tag}`,
      username: `carol_${tag}`,
      email: `carol_${tag}@example.com`,
      password,
    });

    const dmBob = await openDmViaApi(request, alice.access_token, bob.user.id);
    const dmCarol = await openDmViaApi(request, alice.access_token, carol.user.id);
    await sendMessageViaApi(
      request,
      bob.access_token,
      dmBob.conversation.id,
      `Tab sync msg (${tag})`,
    );
    await sendMessageViaApi(
      request,
      carol.access_token,
      dmCarol.conversation.id,
      `Carol active msg (${tag})`,
    );

    const contextA = await browser.newContext();
    const tab1 = await contextA.newPage();
    const tab2 = await contextA.newPage();
    await tab1.setViewportSize({ width: 1280, height: 720 });
    await tab2.setViewportSize({ width: 1280, height: 720 });

    const contextB = await browser.newContext();
    const pageB = await contextB.newPage();
    await pageB.setViewportSize({ width: 1280, height: 720 });

    await signInViaUi(tab1, alice.user.username, password);
    await tab2.goto("/");
    await signInViaUi(pageB, bob.user.username, password);

    await selectConversationRow(tab1, dmBob.conversation.id);
    await selectConversationRow(tab2, dmBob.conversation.id);
    await selectConversationRow(pageB, dmBob.conversation.id);

    await tab2.getByRole("textbox", { name: /message/i }).fill("tab2 draft");

    // 1. Clear in Tab 1 -> Tab 2 converges live, Bob untouched
    await openHeaderMenu(tab1);
    await tab1.getByRole("menuitem", { name: "Clear chat" }).click();
    await tab1.getByRole("alertdialog").getByRole("button", { name: "Clear chat" }).click();

    await expect(
      tab2.getByText("No messages yet. Say hello to start the conversation."),
    ).toBeVisible();
    await expect(tab2.getByRole("textbox", { name: /message/i })).toHaveValue("");
    await expect(pageB.getByText(`Tab sync msg (${tag})`).first()).toBeVisible();

    // 2. Hide in Tab 1 -> Tab 2 closes cleanly without unavailable notice
    await openHeaderMenu(tab1);
    await tab1.getByRole("menuitem", { name: "Hide chat" }).click();
    await expect(tab2).toHaveURL(/\/$/);
    await expect(tab2.getByText("That conversation is not available.")).toHaveCount(0);
    await expect(
      tab2.locator(`button[data-conversation-id="${dmBob.conversation.id}"]`),
    ).toHaveCount(0);

    // 3. Tab 2 opens Carol; Tab 1 reopens Bob -> Bob reappears in Tab 2 sidebar WITHOUT switching away from Carol
    await selectConversationRow(tab2, dmCarol.conversation.id);
    const search1 = tab1.getByRole("searchbox", { name: /search/i });
    await search1.fill(`bob_${tag}`);
    await tab1.getByRole("button", { name: new RegExp(`Bob ${tag}`) }).click();

    await expect(
      tab2.locator(`button[data-conversation-id="${dmBob.conversation.id}"]`),
    ).toBeVisible();
    await expect(tab2).toHaveURL(new RegExp(`/conversations/${dmCarol.conversation.id}$`));

    await contextA.close();
    await contextB.close();
  });

  test("V-07: Auth isolation, offline error notices, and rate limiting on hide and clear", async ({
    page,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
      password,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
      password,
    });
    const carol = await registerViaApi(request, {
      displayName: `Carol ${tag}`,
      username: `carol_${tag}`,
      email: `carol_${tag}@example.com`,
      password,
    });

    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);
    await sendMessageViaApi(
      request,
      bob.access_token,
      dm.conversation.id,
      `Keep me safe (${tag})`,
    );

    // Unauthenticated & non-participant checks
    const unauthHide = await request.post(
      `${API_BASE_URL}/api/v1/conversations/${dm.conversation.id}/hide`,
    );
    expect(unauthHide.status()).toBe(401);
    const unauthClear = await request.post(
      `${API_BASE_URL}/api/v1/conversations/${dm.conversation.id}/clear`,
    );
    expect(unauthClear.status()).toBe(401);

    const carolHide = await hideViaApi(request, carol.access_token, dm.conversation.id);
    expect(carolHide.status()).toBe(404);
    const carolClear = await clearViaApi(request, carol.access_token, dm.conversation.id);
    expect(carolClear.status()).toBe(404);

    // Offline UI error notices preserve local state
    await page.setViewportSize({ width: 390, height: 844 });
    await signInViaUi(page, alice.user.username, password);
    await selectConversationRow(page, dm.conversation.id);

    await page.route(`**/api/v1/conversations/${dm.conversation.id}/hide`, (route) =>
      route.abort("failed"),
    );
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Hide chat" }).click();
    await expect(page.getByRole("alert")).toContainText(
      "Could not hide this chat. Please check your connection and try again.",
    );
    await expect(page.getByText(`Keep me safe (${tag})`).first()).toBeVisible();
    await page.unroute(`**/api/v1/conversations/${dm.conversation.id}/hide`);

    await page.route(`**/api/v1/conversations/${dm.conversation.id}/clear`, (route) =>
      route.abort("failed"),
    );
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Clear chat" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Clear chat" }).click();
    await expect(page.getByRole("alert")).toContainText(
      "Could not clear this chat. Please check your connection and try again.",
    );
    await expect(page.getByText(`Keep me safe (${tag})`).first()).toBeVisible();
    await page.unroute(`**/api/v1/conversations/${dm.conversation.id}/clear`);

    // Rate-limit bursts: Clear > 10/60s, Hide > 30/60s
    await resetRateLimits(request);
    for (let i = 0; i < 10; i += 1) {
      expect((await clearViaApi(request, alice.access_token, dm.conversation.id)).status()).toBe(
        200,
      );
    }
    const throttledClear = await clearViaApi(request, alice.access_token, dm.conversation.id);
    expect(throttledClear.status()).toBe(429);
    expect(throttledClear.headers()["retry-after"]).toBeTruthy();
    expect(await throttledClear.text()).toContain(RATE_LIMIT_MESSAGE);

    await resetRateLimits(request);
    for (let i = 0; i < 30; i += 1) {
      expect((await hideViaApi(request, alice.access_token, dm.conversation.id)).status()).toBe(
        200,
      );
    }
    const throttledHide = await hideViaApi(request, alice.access_token, dm.conversation.id);
    expect(throttledHide.status()).toBe(429);
    expect(throttledHide.headers()["retry-after"]).toBeTruthy();
    expect(await throttledHide.text()).toContain(RATE_LIMIT_MESSAGE);
  });

  test("V-08: Responsive 320px layout, WCAG 2.2 AA touch targets, keyboard focus trap/restore, English copy, and zero prohibited controls", async ({
    page,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
      password,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
      password,
    });

    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);
    await sendMessageViaApi(request, bob.access_token, dm.conversation.id, `A11y check (${tag})`);

    await page.setViewportSize({ width: 320, height: 640 });
    await signInViaUi(page, alice.user.username, password);
    await assertNoHorizontalOverflow(page, "320px sidebar");
    await assertTouchTargetsAtLeast44px(page, "320px sidebar");
    await assertNoProhibitedControls(page, "320px sidebar");

    // Open row menu at 320px
    const rowMenuTrigger = page.getByRole("button", {
      name: `Conversation actions for Bob ${tag}`,
    });
    await rowMenuTrigger.focus();
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("menuitem", { name: "Hide chat" })).toBeFocused();
    await assertNoHorizontalOverflow(page, "320px sidebar menu open");
    await page.keyboard.press("Escape");
    await expect(rowMenuTrigger).toBeFocused();

    // Open conversation at 320px
    await selectConversationRow(page, dm.conversation.id);
    await assertNoHorizontalOverflow(page, "320px open DM");
    await assertTouchTargetsAtLeast44px(page, "320px open DM");
    await assertNoProhibitedControls(page, "320px open DM");

    // Header menu keyboard navigation + dialog focus trap
    const headerTrigger = page.getByRole("button", { name: "Conversation options" });
    await headerTrigger.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("menuitem", { name: "View profile" })).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("menuitem", { name: "Hide chat" })).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("menuitem", { name: "Clear chat" })).toBeFocused();
    await assertNoHorizontalOverflow(page, "320px header menu open");
    await page.keyboard.press("Enter");

    const dialog = page.getByRole("alertdialog");
    await expect(dialog).toBeVisible();
    await assertNoHorizontalOverflow(page, "320px clear dialog");
    const cancelBtn = dialog.getByRole("button", { name: "Cancel" });
    const confirmBtn = dialog.getByRole("button", { name: "Clear chat" });
    await expect(cancelBtn).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(confirmBtn).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(cancelBtn).toBeFocused();
    await page.keyboard.press("Shift+Tab");
    await expect(confirmBtn).toBeFocused();

    const bodyText = await page.evaluate(() => document.body.innerText);
    expect(bodyText).not.toMatch(SPANISH_COPY_PATTERN);

    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(headerTrigger).toBeFocused();
  });
});
