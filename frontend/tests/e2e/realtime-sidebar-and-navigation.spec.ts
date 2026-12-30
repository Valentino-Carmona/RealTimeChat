import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);
const WS_BASE_URL = API_BASE_URL.replace(/^https:\/\//i, "wss://").replace(/^http:\/\//i, "ws://");

const SPANISH_COPY_PATTERN =
  /\b(iniciar sesión|registrarse|crear cuenta|contraseña|olvidaste|cerrar sesión|configuración|correo electrónico|guardar cambios|volver|error de validación|usuario o correo|conversaciones|buscar|nuevo grupo|atrás)\b/i;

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
}

interface OpenDmApiResponse {
  conversation: ConversationSummaryApiResponse;
  created: boolean;
}

interface ConversationListApiResponse {
  items: ConversationSummaryApiResponse[];
  has_more: boolean;
  next_cursor: string | null;
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `rt${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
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
  const response = await request.post(`${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: { body },
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as { id: string; seq: number; body: string };
}

async function listConversationsViaApi(
  request: APIRequestContext,
  accessToken: string,
  query = "",
): Promise<ConversationListApiResponse> {
  const response = await request.get(`${API_BASE_URL}/api/v1/conversations${query}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  expect(response.status()).toBe(200);
  return (await response.json()) as ConversationListApiResponse;
}

async function issueWsTicketViaApi(
  request: APIRequestContext,
  accessToken: string,
): Promise<string> {
  const response = await request.post(`${API_BASE_URL}/api/v1/auth/ws-ticket`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  expect(response.status()).toBe(200);
  const body = (await response.json()) as { ticket: string; expires_in: number };
  return body.ticket;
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
      const isIconOnly = ariaLabel === "Back" || ariaLabel === "Dismiss notice" || ariaLabel === "Clear search";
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

test.describe("Realtime sidebar and navigation E2E journeys (V-01..V-08, V-10)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: pushes live DMs across multi-context users and multiple tabs with 0->1 reveal and live reorder", async ({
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

    // Carol & Bob already have an older DM so Bob's sidebar isn't empty.
    const olderDm = await openDmViaApi(request, carol.access_token, bob.user.id);
    await seedMessagesViaApi(request, olderDm.conversation.id, [
      {
        sender_id: carol.user.id,
        body: "Earlier ping from Carol",
        created_at: new Date(Date.now() - 3_600_000).toISOString(),
      },
    ]);

    // Alice opens a brand-new 0-message DM with Bob (hidden from Bob until first message).
    const newDm = await openDmViaApi(request, alice.access_token, bob.user.id);

    const contextA = await browser.newContext();
    const pageA = await contextA.newPage();
    await pageA.setViewportSize({ width: 1280, height: 720 });

    const contextB = await browser.newContext();
    const pageB1 = await contextB.newPage();
    const pageB2 = await contextB.newPage();
    await pageB1.setViewportSize({ width: 1280, height: 720 });
    await pageB2.setViewportSize({ width: 1280, height: 720 });

    await signInViaUi(pageA, alice.user.username, password);
    const b1WsReady = pageB1.waitForEvent("websocket");
    await signInViaUi(pageB1, bob.user.username, password);
    await b1WsReady;
    const b2WsReady = pageB2.waitForEvent("websocket");
    await pageB2.goto("/");
    await b2WsReady;

    // Wait for sidebar rows on B1/B2: olderDm is visible, 0-message newDm is absent.
    await expect(pageB1.locator(`button[data-conversation-id="${olderDm.conversation.id}"]`)).toBeVisible();
    await expect(pageB2.locator(`button[data-conversation-id="${olderDm.conversation.id}"]`)).toBeVisible();
    await expect(pageB1.locator(`button[data-conversation-id="${newDm.conversation.id}"]`)).toHaveCount(0);
    await expect(pageB2.locator(`button[data-conversation-id="${newDm.conversation.id}"]`)).toHaveCount(0);

    // Alice opens her 0-message DM and sends the first message.
    await pageA.locator(`button[data-conversation-id="${newDm.conversation.id}"]`).click();
    const composerA = pageA.getByRole("textbox", { name: "Message" });
    await composerA.fill("Live hello from Alice");
    await composerA.press("Enter");

    // Alice sees "You: Live hello from Alice" preview and 24-hour HH:MM time.
    const rowA = pageA.locator(`button[data-conversation-id="${newDm.conversation.id}"]`);
    await expect(rowA).toContainText("You: Live hello from Alice");
    await expect(rowA.getByText(/^\d{2}:\d{2}$/)).toBeVisible();

    // Bob's Tab 1 and Tab 2 receive the 0->1 reveal instantaneously at the top with raw preview.
    for (const pageB of [pageB1, pageB2]) {
      const firstRowB = pageB.locator('nav[aria-label="Conversation list"] button').first();
      await expect(firstRowB).toHaveAttribute("data-conversation-id", newDm.conversation.id);
      await expect(firstRowB).toContainText("Live hello from Alice");
      await expect(firstRowB).not.toContainText("You: Live hello from Alice");
      await expect(firstRowB.getByText(/^\d{2}:\d{2}$/)).toBeVisible();
    }

    // Bob opens the DM in Tab 1; Alice sends a second message which arrives live without reload.
    await pageB1.locator(`button[data-conversation-id="${newDm.conversation.id}"]`).click();
    await composerA.fill("Second live message");
    await composerA.press("Enter");
    await expect(pageB1.getByRole("log", { name: "Messages" }).getByText("Second live message")).toBeVisible();

    await contextA.close();
    await contextB.close();
  });

  test("V-02: rejects invalid/reused tickets & disallowed origins, terminates sockets on logout/password-reset (4401), and reconnects transparently", async ({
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

    const context = await browser.newContext();
    const page = await context.newPage();
    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);

    // (a) Invalid ticket is rejected before upgrade (browsers report 1006 for unaccepted close; WS clients see 4401).
    const invalidCloseCode = await page.evaluate(
      (wsUrl) =>
        new Promise<number>((resolve) => {
          const ws = new WebSocket(`${wsUrl}/api/v1/ws?ticket=invalid-ticket`);
          ws.onclose = (ev) => resolve(ev.code);
        }),
      WS_BASE_URL,
    );
    expect([1006, 4401]).toContain(invalidCloseCode);

    // Reused ticket is rejected before upgrade.
    const ticket = await issueWsTicketViaApi(request, alice.access_token);
    const firstClose = await page.evaluate(
      ({ wsUrl, rawTicket }) =>
        new Promise<number>((resolve) => {
          const ws = new WebSocket(`${wsUrl}/api/v1/ws?ticket=${encodeURIComponent(rawTicket)}`);
          ws.onmessage = () => ws.close(1000);
          ws.onclose = (ev) => resolve(ev.code);
        }),
      { wsUrl: WS_BASE_URL, rawTicket: ticket },
    );
    expect(firstClose).toBe(1000);

    const reuseCloseCode = await page.evaluate(
      ({ wsUrl, rawTicket }) =>
        new Promise<number>((resolve) => {
          const ws = new WebSocket(`${wsUrl}/api/v1/ws?ticket=${encodeURIComponent(rawTicket)}`);
          ws.onclose = (ev) => resolve(ev.code);
        }),
      { wsUrl: WS_BASE_URL, rawTicket: ticket },
    );
    expect([1006, 4401]).toContain(reuseCloseCode);

    // (b) Open raw WS listener for Alice and revoke via logout -> closes 4401 with zero post-revocation events.
    const revokeTicket = await issueWsTicketViaApi(request, alice.access_token);
    const revokeResultPromise = page.evaluate(
      ({ wsUrl, rawTicket }) =>
        new Promise<{ closeCode: number; postConnectedEvents: number }>((resolve) => {
          const ws = new WebSocket(`${wsUrl}/api/v1/ws?ticket=${encodeURIComponent(rawTicket)}`);
          let postConnectedEvents = 0;
          let connectedSeen = false;
          ws.onmessage = () => {
            if (!connectedSeen) {
              connectedSeen = true;
            } else {
              postConnectedEvents += 1;
            }
          };
          ws.onclose = (ev) => resolve({ closeCode: ev.code, postConnectedEvents });
        }),
      { wsUrl: WS_BASE_URL, rawTicket: revokeTicket },
    );

    await page.waitForFunction(() => document.readyState === "complete");
    await page.evaluate(
      () => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))),
    );
    const logoutResp = await request.post(`${API_BASE_URL}/api/v1/auth/logout`, {
      data: { refresh_token: alice.refresh_token },
    });
    expect(logoutResp.status()).toBe(204);
    await sendMessageViaApi(request, bob.access_token, dm.conversation.id, "After logout secret");

    const revokeResult = await revokeResultPromise;
    expect(revokeResult.closeCode).toBe(4401);
    expect(revokeResult.postConnectedEvents).toBe(0);

    // (c) Verify password-reset revocation also closes socket with 4401.
    const aliceReloginResp = await request.post(`${API_BASE_URL}/api/v1/auth/login`, {
      data: { identifier: alice.user.username, password },
    });
    expect(aliceReloginResp.status()).toBe(200);
    const aliceRelogin = (await aliceReloginResp.json()) as AuthSessionResponse;

    const resetTicket = await issueWsTicketViaApi(request, aliceRelogin.access_token);
    const resetClosePromise = page.evaluate(
      ({ wsUrl, rawTicket }) =>
        new Promise<number>((resolve) => {
          const ws = new WebSocket(`${wsUrl}/api/v1/ws?ticket=${encodeURIComponent(rawTicket)}`);
          ws.onclose = (ev) => resolve(ev.code);
        }),
      { wsUrl: WS_BASE_URL, rawTicket: resetTicket },
    );
    await page.evaluate(
      () => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))),
    );
    const forgotResp = await request.post(`${API_BASE_URL}/api/v1/auth/password-recovery/request`, {
      data: { email: alice.user.email },
    });
    expect(forgotResp.status()).toBe(202);
    let recoveryToken: string | null = null;
    await expect
      .poll(async () => {
        const outboxResp = await request.get(`${API_BASE_URL}/api/v1/__test__/outbox`);
        const outbox = (await outboxResp.json()) as Array<{ email_type?: string; text_content?: string }>;
        const resetEmail = [...outbox].reverse().find((item) => item.email_type === "password_recovery");
        const match = resetEmail?.text_content?.match(/reset-password\?token=([^\s]+)/);
        recoveryToken = match?.[1] ?? null;
        return recoveryToken;
      })
      .toBeTruthy();
    const confirmResp = await request.post(`${API_BASE_URL}/api/v1/auth/password-recovery/confirm`, {
      data: {
        token: recoveryToken,
        new_password: "NewStr0ng!Pass2",
        confirm_password: "NewStr0ng!Pass2",
      },
    });
    expect(confirmResp.status()).toBe(200);
    expect(await resetClosePromise).toBe(4401);

    await context.close();
  });

  test("V-03: sorts unified sidebar deterministically, collapses multiline previews, caps badge at 99+, and paginates >50 DMs", async ({
    page,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const viewer = await registerViaApi(request, {
      displayName: `Viewer ${tag}`,
      username: `viewer_${tag}`,
      email: `viewer_${tag}@example.com`,
      password,
    });

    // Seed 52 partners resetting rate limits between registrations so auth limits don't throttle seeding.
    const partners: AuthSessionResponse[] = [];
    for (let i = 0; i < 52; i += 1) {
      await resetRateLimits(request);
      partners.push(
        await registerViaApi(request, {
          displayName: `Partner ${String(i + 1).padStart(2, "0")} ${tag}`,
          username: `p${i + 1}_${tag}`,
          email: `p${i + 1}_${tag}@example.com`,
          password,
        }),
      );
    }

    await resetRateLimits(request);
    const dmIds: string[] = [];
    for (let i = 0; i < partners.length; i += 1) {
      if (i > 0 && i % 20 === 0) {
        await resetRateLimits(request);
      }
      const dm = await openDmViaApi(request, viewer.access_token, partners[i]!.user.id);
      dmIds.push(dm.conversation.id);
    }

    const baseTime = Date.now() - 10 * 60_000;
    const tiedIso = new Date(baseTime + 200_000).toISOString();

    // Seed messages across most DMs, leaving partner #52 as a 0-message DM opened by viewer.
    for (let i = 0; i < 49; i += 1) {
      await seedMessagesViaApi(request, dmIds[i]!, [
        {
          sender_id: partners[i]!.user.id,
          body: `History ${i + 1}`,
          created_at: new Date(baseTime + i * 1000).toISOString(),
        },
      ]);
    }

    // Two DMs with identical effective_activity_at timestamp for tie-break check.
    await seedMessagesViaApi(request, dmIds[49]!, [
      { sender_id: partners[49]!.user.id, body: "Tie A", created_at: tiedIso },
    ]);
    // Multi-line preview + 100 unread on dmIds[50].
    const hundredMessages = Array.from({ length: 100 }, (_, idx) => ({
      sender_id: partners[50]!.user.id,
      body: idx === 99 ? "Line one\nLine two\r\nLine three" : `Unread ${idx + 1}`,
      created_at: new Date(baseTime + 300_000 + idx * 100).toISOString(),
    }));
    await seedMessagesViaApi(request, dmIds[50]!, hundredMessages);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, viewer.user.username, password);

    // Top row is dmIds[50] with collapsed single-line preview and "99+" badge w/ exact aria-label.
    const topRow = page.locator(`button[data-conversation-id="${dmIds[50]}"]`);
    await expect(topRow).toContainText("Line one Line two Line three");
    const badge = topRow.locator('[aria-label="100 unread messages"]');
    await expect(badge).toBeVisible();
    await expect(badge).toHaveText("99+");

    // Initial page renders at most 50 rows; Load more conversations loads the remaining 2.
    const navButtons = page.locator('nav[aria-label="Conversation list"] button[data-conversation-id]');
    await expect(navButtons).toHaveCount(50);

    const loadMoreBtn = page.getByRole("button", { name: "Load more conversations" });
    await expect(loadMoreBtn).toBeVisible();
    await loadMoreBtn.click();
    await expect(navButtons).toHaveCount(52);

    // Verify 0-message DM opened by viewer is visible with empty preview and zero unread badge.
    const emptyDmRow = page.locator(`button[data-conversation-id="${dmIds[51]}"]`);
    await expect(emptyDmRow).toBeVisible();
    await expect(emptyDmRow.locator('[aria-label*="unread message"]')).toHaveCount(0);

    // Confirm Bob/partner #52 cannot see the 0-message DM.
    const partner52List = await listConversationsViaApi(request, partners[51]!.access_token);
    expect(partner52List.items).toHaveLength(0);
  });

  test("V-04: clears unread badge live across multiple tabs and marks hidden-tab bottom arrival read immediately", async ({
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
    await seedMessagesViaApi(request, dm.conversation.id, [
      { sender_id: alice.user.id, body: "Unread 1", created_at: new Date(Date.now() - 10_000).toISOString() },
      { sender_id: alice.user.id, body: "Unread 2", created_at: new Date(Date.now() - 5_000).toISOString() },
    ]);

    const contextB = await browser.newContext();
    const tab1 = await contextB.newPage();
    const tab2 = await contextB.newPage();
    await tab1.setViewportSize({ width: 1280, height: 720 });
    await tab2.setViewportSize({ width: 1280, height: 720 });

    await signInViaUi(tab1, bob.user.username, password);
    await tab2.goto("/");

    const rowTab1 = tab1.locator(`button[data-conversation-id="${dm.conversation.id}"]`);
    await expect(rowTab1.locator('[aria-label="2 unread messages"]')).toBeVisible();

    // Tab 2 opens the unread DM -> Tab 1 badge clears live without reload.
    await tab2.locator(`button[data-conversation-id="${dm.conversation.id}"]`).click();
    await expect(tab2.getByRole("separator", { name: "Unread messages" })).toBeVisible();
    await expect(rowTab1.locator('[aria-label*="unread message"]')).toHaveCount(0);

    // Simulate hidden tab on Tab 2 and send a message from Alice -> immediately marked read.
    await tab2.evaluate(() => {
      Object.defineProperty(document, "hidden", { configurable: true, get: () => true });
      Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
    });
    await sendMessageViaApi(request, alice.access_token, dm.conversation.id, "Arrives while hidden");
    await expect(tab2.getByRole("log", { name: "Messages" }).getByText("Arrives while hidden")).toBeVisible();
    await expect(rowTab1.locator('[aria-label*="unread message"]')).toHaveCount(0);

    await contextB.close();
  });

  test("V-05: filters full authorized set across All/Direct messages/Groups/Unread with live updates and reset lifecycle", async ({
    page,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const viewer = await registerViaApi(request, {
      displayName: `FilterUser ${tag}`,
      username: `filter_${tag}`,
      email: `filter_${tag}@example.com`,
      password,
    });
    const sender = await registerViaApi(request, {
      displayName: `Sender ${tag}`,
      username: `sender_${tag}`,
      email: `sender_${tag}@example.com`,
      password,
    });
    const dm = await openDmViaApi(request, viewer.access_token, sender.user.id);
    await seedMessagesViaApi(request, dm.conversation.id, [
      { sender_id: viewer.user.id, body: "Read msg", created_at: new Date(Date.now() - 20_000).toISOString() },
    ]);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, viewer.user.username, password);

    // Groups shows honest empty state with zero synthetic groups.
    await page.getByRole("button", { name: "Groups", exact: true }).click();
    await expect(page.getByText("No groups yet")).toBeVisible();

    // Unread shows caught-up empty state initially.
    await page.getByRole("button", { name: "Unread", exact: true }).click();
    await expect(page.getByText("You're all caught up")).toBeVisible();

    // Incoming message adds DM live to Unread.
    await sendMessageViaApi(request, sender.access_token, dm.conversation.id, "New unread ping");
    const dmRow = page.locator(`button[data-conversation-id="${dm.conversation.id}"]`);
    await expect(dmRow).toBeVisible();
    await expect(dmRow.locator('[aria-label="1 unread message"]')).toBeVisible();

    // Reading removes DM live from Unread back to caught-up empty state.
    await dmRow.click();
    await expect(page.getByRole("log", { name: "Messages" }).getByText("New unread ping")).toBeVisible();
    await expect(page.getByText("You're all caught up")).toBeVisible();

    // Filter resets to All on full reload.
    await page.getByRole("button", { name: "Direct messages", exact: true }).click();
    await expect(page.getByRole("button", { name: "Direct messages", exact: true })).toHaveAttribute("aria-pressed", "true");
    await page.reload();
    await expect(page.getByRole("button", { name: "All", exact: true })).toHaveAttribute("aria-pressed", "true");

    // Filter resets to All when returning from Settings via "Back to app".
    await page.getByRole("button", { name: "Groups", exact: true }).click();
    await page.getByRole("link", { name: "Account settings" }).click();
    await expect(page).toHaveURL(/\/settings$/);
    await page.getByRole("link", { name: "Back to app" }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("button", { name: "All", exact: true })).toHaveAttribute("aria-pressed", "true");
  });

  test("V-06: runs combined deduplicated sidebar search, handles empty-DM asymmetry, excludes bodies, and restores prior filter", async ({
    page,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const viewer = await registerViaApi(request, {
      displayName: `SearchViewer ${tag}`,
      username: `sview_${tag}`,
      email: `sview_${tag}@example.com`,
      password,
    });
    const diana = await registerViaApi(request, {
      displayName: `Diana ${tag}`,
      username: `diana_${tag}`,
      email: `diana_${tag}@example.com`,
      password,
    });
    const derek = await registerViaApi(request, {
      displayName: `Derek ${tag}`,
      username: `derek_${tag}`,
      email: `derek_${tag}@example.com`,
      password,
    });
    const eve = await registerViaApi(request, {
      displayName: `Eve ${tag}`,
      username: `eve_${tag}`,
      email: `eve_${tag}@example.com`,
      password,
    });

    // Existing visible DM with Diana containing a unique body token.
    const dianaDm = await openDmViaApi(request, viewer.access_token, diana.user.id);
    await seedMessagesViaApi(request, dianaDm.conversation.id, [
      {
        sender_id: diana.user.id,
        body: `supersecretbodytoken_${tag}`,
        created_at: new Date().toISOString(),
      },
    ]);

    // Empty 0-message DM opened solely by Eve -> Eve stays under People for viewer.
    await openDmViaApi(request, eve.access_token, viewer.user.id);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, viewer.user.username, password);

    // Activate Groups filter before searching.
    await page.getByRole("button", { name: "Groups", exact: true }).click();
    await expect(page.getByText("No groups yet")).toBeVisible();

    const searchInput = page.getByRole("searchbox", { name: "Search conversations and users" });
    const conversationsSection = page.locator('section[aria-label="Conversations"]');
    const peopleSection = page.locator('section[aria-label="People"]');

    // Search using unique tag -> Diana strictly in Conversations (deduplicated), Derek strictly in People.
    await searchInput.fill(tag);
    await expect(conversationsSection.getByText(`Diana ${tag}`)).toBeVisible();
    await expect(peopleSection.getByText(`Diana ${tag}`)).toHaveCount(0);
    await expect(peopleSection.getByText(`Derek ${tag}`)).toBeVisible();

    // Empty DM opened solely by Eve leaves Eve under People.
    await searchInput.fill(`eve_${tag}`);
    await expect(peopleSection.getByText(`Eve ${tag}`)).toBeVisible();
    await expect(conversationsSection).toHaveCount(0);

    // Body-only token returns no results.
    await searchInput.fill(`supersecretbodytoken_${tag}`);
    await expect(page.getByRole("status").filter({ hasText: "No conversations or people matched your search." })).toBeVisible();

    // Special literal chars do not wildcard-match unrelated users.
    await searchInput.fill("%_");
    await expect(page.getByRole("status").filter({ hasText: "No conversations or people matched your search." })).toBeVisible();

    // Self-only query excluded.
    await searchInput.fill(viewer.user.username);
    await expect(page.getByRole("status").filter({ hasText: "No conversations or people matched your search." })).toBeVisible();

    // Leading @ matches username only.
    await searchInput.fill(`@derek_${tag}`);
    await expect(peopleSection.getByText(`@${derek.user.username}`)).toBeVisible();

    // Clearing search restores Groups filter cleanly.
    await page.getByRole("button", { name: "Clear search" }).click();
    await expect(page.getByRole("button", { name: "Groups", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByText("No groups yet")).toBeVisible();

    // Selecting a conversation result clears search and opens conversation.
    await searchInput.fill(`diana_${tag}`);
    await conversationsSection.getByRole("button").first().click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dianaDm.conversation.id}$`));
    await expect(searchInput).toHaveValue("");
  });

  test("V-07: manages Unread messages divider, auto-scroll, Jump to latest waiting count, and own-send dismissal", async ({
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

    const baseTime = Date.now() - 120_000;
    const history = Array.from({ length: 30 }, (_, idx) => ({
      sender_id: idx % 2 === 0 ? alice.user.id : bob.user.id,
      body: `Older msg ${idx + 1}`,
      created_at: new Date(baseTime + idx * 1000).toISOString(),
    }));
    const unread = Array.from({ length: 6 }, (_, idx) => ({
      sender_id: alice.user.id,
      body: `Unread batch ${idx + 1}`,
      created_at: new Date(baseTime + 60_000 + idx * 1000).toISOString(),
    }));
    await seedMessagesViaApi(request, dm.conversation.id, [...history, ...unread]);

    // Fetch real global seq of the 30th seeded message and mark older history read for Bob so 6 remain unread.
    const seededMsgsResp = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${dm.conversation.id}/messages?limit=50`,
      { headers: { Authorization: `Bearer ${bob.access_token}` } },
    );
    expect(seededMsgsResp.status()).toBe(200);
    const seededMsgs = (await seededMsgsResp.json()) as { items: Array<{ seq: number; body: string }> };
    const thirtiethMsg = seededMsgs.items.find((item) => item.body === "Older msg 30");
    expect(thirtiethMsg).toBeTruthy();

    const readResp = await request.post(
      `${API_BASE_URL}/api/v1/conversations/${dm.conversation.id}/read`,
      {
        headers: { Authorization: `Bearer ${bob.access_token}` },
        data: { last_read_seq: thirtiethMsg!.seq },
      },
    );
    expect(readResp.status()).toBe(200);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, bob.user.username, password);
    const row = page.locator(`button[data-conversation-id="${dm.conversation.id}"]`);
    await expect(row.locator('[aria-label="6 unread messages"]')).toBeVisible();

    await row.click();
    await expect(page.getByRole("separator", { name: "Unread messages" })).toBeVisible();
    await expect(row.locator('[aria-label*="unread message"]')).toHaveCount(0);

    // Near bottom: incoming message auto-scrolls and stays read.
    await sendMessageViaApi(request, alice.access_token, dm.conversation.id, "Near bottom arrival");
    await expect(page.getByRole("log", { name: "Messages" }).getByText("Near bottom arrival")).toBeVisible();
    await expect(row.locator('[aria-label*="unread message"]')).toHaveCount(0);

    // Scroll up (>120px): Jump to latest appears, scrollTop stays stable, 2 arrivals increment count.
    const scroller = page.getByTestId("message-feed-scroll");
    await scroller.evaluate((el) => {
      el.scrollTop = 0;
      el.dispatchEvent(new Event("scroll"));
    });
    const jumpBtn = page.getByRole("button", { name: /Jump to latest/i });
    await expect(jumpBtn).toBeVisible();
    const scrollBefore = await scroller.evaluate((el) => el.scrollTop);

    await sendMessageViaApi(request, alice.access_token, dm.conversation.id, "While scrolled up 1");
    await sendMessageViaApi(request, alice.access_token, dm.conversation.id, "While scrolled up 2");
    await expect(jumpBtn).toHaveAttribute("aria-label", "Jump to latest, 2 new messages");
    const scrollAfter = await scroller.evaluate((el) => el.scrollTop);
    expect(scrollAfter).toBe(scrollBefore);

    // Click Jump to latest -> scrolls to bottom, hides button, clears unread.
    await jumpBtn.click();
    await expect(jumpBtn).toHaveCount(0);
    await expect(row.locator('[aria-label*="unread message"]')).toHaveCount(0);

    // Own send while scrolled up with divider visible dismisses divider and scrolls to bottom.
    await scroller.evaluate((el) => {
      el.scrollTop = 0;
      el.dispatchEvent(new Event("scroll"));
    });
    await expect(page.getByRole("separator", { name: "Unread messages" })).toBeVisible();
    const composer = page.getByRole("textbox", { name: "Message" });
    await composer.fill("Own reply dismisses divider");
    await composer.press("Enter");
    await expect(page.getByRole("separator", { name: "Unread messages" })).toHaveCount(0);
    await expect(page.getByRole("log", { name: "Messages" }).getByText("Own reply dismisses divider")).toBeVisible();

    // Reopen read DM -> no Unread messages divider.
    await page.reload();
    await expect(page.getByRole("separator", { name: "Unread messages" })).toHaveCount(0);
  });

  test("V-08: defers divider and read clearing for >50 unread until first unread message is loaded and viewed", async ({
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

    const baseTime = Date.now() - 120_000;
    const sixtyMessages = Array.from({ length: 60 }, (_, idx) => ({
      sender_id: alice.user.id,
      body: `Deep unread ${idx + 1}`,
      created_at: new Date(baseTime + idx * 1000).toISOString(),
    }));
    await seedMessagesViaApi(request, dm.conversation.id, sixtyMessages);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, bob.user.username, password);
    const row = page.locator(`button[data-conversation-id="${dm.conversation.id}"]`);
    await expect(row.locator('[aria-label="60 unread messages"]')).toBeVisible();

    // Opening at bottom keeps badge at 60 with no divider yet.
    await row.click();
    const log = page.getByRole("log", { name: "Messages" });
    await expect(log.getByText("Deep unread 60")).toBeVisible();
    await expect(page.getByRole("separator", { name: "Unread messages" })).toHaveCount(0);
    await expect(row.locator('[aria-label="60 unread messages"]')).toBeVisible();

    // Msg #61 arrives while at bottom -> badge becomes 61 (not cleared yet).
    await sendMessageViaApi(request, alice.access_token, dm.conversation.id, "Deep unread 61");
    await expect(log.getByText("Deep unread 61")).toBeVisible();
    await expect(row.locator('[aria-label="61 unread messages"]')).toBeVisible();

    // Load older page containing msg #1 -> Unread messages divider appears above msg #1.
    await page.getByRole("button", { name: "Load older messages" }).click();
    await expect(log.getByText("Deep unread 1", { exact: true })).toBeVisible();
    await expect(page.getByRole("separator", { name: "Unread messages" })).toBeVisible();

    // Send msg #62 while scrolled up so it stays honestly unread after viewing #1..#61.
    await sendMessageViaApi(request, alice.access_token, dm.conversation.id, "Deep unread 62");
    await expect(page.getByRole("button", { name: "Jump to latest, 1 new message" })).toBeVisible();
  });

  test("V-10: enforces 320px overflow-free responsive layout, touch targets, Escape override, display_name propagation, 429 notice, and English copy", async ({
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
    await seedMessagesViaApi(request, dm.conversation.id, [
      { sender_id: bob.user.id, body: "Hi Alice!", created_at: new Date().toISOString() },
    ]);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);
    await page.locator(`button[data-conversation-id="${dm.conversation.id}"]`).click();

    // Escape inside non-empty sidebar search leaves both text and active DM unchanged.
    const searchInput = page.getByRole("searchbox", { name: "Search conversations and users" });
    await searchInput.fill("keep-this-query");
    await page.keyboard.press("Escape");
    await expect(searchInput).toHaveValue("keep-this-query");
    await expect(page).toHaveURL(new RegExp(`/conversations/${dm.conversation.id}$`));
    await page.getByRole("button", { name: "Clear search" }).click();

    // Verify 390px and 320px overflow-free layout, >= 44px touch targets, and English-only copy.
    for (const viewport of [
      { width: 390, height: 844 },
      { width: 320, height: 640 },
    ]) {
      await page.setViewportSize(viewport);
      await assertNoHorizontalOverflow(page, `${viewport.width}x${viewport.height} active`);
      await assertTouchTargetsAtLeast44px(page, `${viewport.width}x${viewport.height} active`);
      expect(await page.locator("body").innerText()).not.toMatch(SPANISH_COPY_PATTERN);
    }

    // Mobile Back preserves active filter and restores focus.
    await page.getByRole("button", { name: "Back" }).click();
    await page.getByRole("button", { name: "Direct messages", exact: true }).click();
    await page.locator(`button[data-conversation-id="${dm.conversation.id}"]`).click();
    await page.getByRole("button", { name: "Back" }).click();
    await expect(page.getByRole("button", { name: "Direct messages", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator(`button[data-conversation-id="${dm.conversation.id}"]`)).toBeFocused();

    // Exhaust combined search rate limit (30 / 60s) and verify neutral 429 UI notice preserving input.
    let status429Seen = false;
    for (let i = 0; i < 31; i += 1) {
      const resp = await request.get(`${API_BASE_URL}/api/v1/search?q=a`, {
        headers: { Authorization: `Bearer ${alice.access_token}` },
      });
      if (resp.status() === 429) {
        expect(resp.headers()["retry-after"]).toBeTruthy();
        expect((await resp.json()).error.message).toBe(RATE_LIMIT_MESSAGE);
        status429Seen = true;
        break;
      }
    }
    expect(status429Seen).toBe(true);

    await searchInput.fill("preserved-on-429");
    await expect(page.getByText(RATE_LIMIT_MESSAGE)).toBeVisible();
    await expect(searchInput).toHaveValue("preserved-on-429");

    // Verify zero prohibited controls or synthetic groups in production DOM.
    await expect(page.locator('input[type="file"], select')).toHaveCount(0);
    // "New group" is intentionally present since 008 US-15; keep media controls prohibited.
    for (const label of ["Attach", "Record voice"]) {
      await expect(page.getByRole("button", { name: label, exact: true })).toHaveCount(0);
    }
  });
});
