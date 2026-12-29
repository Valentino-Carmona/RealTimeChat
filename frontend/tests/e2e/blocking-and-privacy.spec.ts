import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const SPANISH_COPY_PATTERN =
  /\b(iniciar sesión|registrarse|crear cuenta|contraseña|olvidaste|cerrar sesión|configuración|correo electrónico|guardar cambios|volver|error de validación|usuario o correo|conversaciones|buscar|nuevo grupo|atrás|ocultar|vaciar|limpiar|bloquear|desbloquear|usuarios bloqueados)\b/i;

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
  is_blocked_by_me?: boolean;
}

interface OpenDmApiResponse {
  conversation: ConversationSummaryApiResponse;
  created: boolean;
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `bp${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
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

async function sendMessageViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
  body: string,
) {
  return request.post(`${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: { body },
  });
}

async function blockViaApi(request: APIRequestContext, accessToken: string, userId: string) {
  return request.put(`${API_BASE_URL}/api/v1/blocks/${userId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}

async function unblockViaApi(request: APIRequestContext, accessToken: string, userId: string) {
  return request.delete(`${API_BASE_URL}/api/v1/blocks/${userId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}

async function listBlocksViaApi(request: APIRequestContext, accessToken: string) {
  return request.get(`${API_BASE_URL}/api/v1/blocks`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}

async function updateDisplayNameViaApi(
  request: APIRequestContext,
  accessToken: string,
  displayName: string,
) {
  const response = await request.patch(`${API_BASE_URL}/api/v1/users/me`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: { display_name: displayName },
  });
  expect(response.status()).toBe(200);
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

function captureWsFrames(page: Page): string[] {
  const frames: string[] = [];
  page.on("websocket", (ws) => {
    ws.on("framereceived", (frame) => {
      if (typeof frame.payload === "string") {
        frames.push(frame.payload);
      }
    });
  });
  return frames;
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
        ariaLabel === "Close" ||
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
        return /\b(attach|upload|emoji|gif|sticker|voice|record audio|video call|audio call|pin message|react|report user|bio|phone number)\b/.test(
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

test.describe("Blocking and privacy E2E journeys (V-01..V-09)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: Entry points, modal cancel no-op, and confirmed discreet block", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `Alice_${tag}`,
      email: `alice_${tag}@example.com`,
      password,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `Bob_${tag}`,
      email: `bob_${tag}@example.com`,
      password,
    });

    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);
    const dmId = dm.conversation.id;

    expect((await sendMessageViaApi(request, alice.access_token, dmId, "Hi Bob pre-block")).status()).toBe(201);
    expect((await sendMessageViaApi(request, bob.access_token, dmId, "Unread from Bob")).status()).toBe(201);

    const aliceCtx = await browser.newContext();
    const bobCtx = await browser.newContext();
    const alicePage = await aliceCtx.newPage();
    const bobPage = await bobCtx.newPage();

    try {
      const bobFrames = captureWsFrames(bobPage);
      await signInViaUi(alicePage, alice.user.email, password);
      await signInViaUi(bobPage, bob.user.email, password);

      await selectConversationRow(bobPage, dmId);
      await expect(bobPage.getByRole("main").getByText("Unread from Bob")).toBeVisible();

      const aliceRow = alicePage.locator(`button[data-conversation-id="${dmId}"]`);
      await expect(aliceRow).toContainText("1");
      await expect(aliceRow).not.toContainText(/blocked/i);

      await selectConversationRow(alicePage, dmId);
      await expect(alicePage.getByRole("main").getByText("Hi Bob pre-block")).toBeVisible();
      await expect(alicePage.getByRole("main").getByText("Unread from Bob")).toBeVisible();

      // Partner identity trigger inside <h1> opens PartnerProfilePopover
      const headerIdentityButton = alicePage
        .locator("header h1")
        .getByRole("button", { name: `View profile for ${bob.user.display_name}` });
      await expect(headerIdentityButton).toBeVisible();
      await headerIdentityButton.click();

      const popover = alicePage.getByRole("dialog", {
        name: `${bob.user.display_name} profile`,
      });
      await expect(popover).toBeVisible();
      await expect(popover).toContainText(`@${bob.user.username}`);
      await expect(popover.getByRole("button", { name: "Block" })).toBeVisible();
      await alicePage.keyboard.press("Escape");
      await expect(popover).toBeHidden();
      await expect(alicePage).toHaveURL(new RegExp(`/conversations/${dmId}$`));

      // Verify DM header menu has View profile and Block
      await openHeaderMenu(alicePage);
      await expect(alicePage.getByRole("menuitem", { name: "View profile" })).toBeVisible();
      await expect(alicePage.getByRole("menuitem", { name: "Block" })).toBeVisible();
      await alicePage.keyboard.press("Escape");
      await expect(alicePage.getByRole("menu")).toBeHidden();

      // Type unsent draft before opening Block confirmation modal
      const composer = alicePage.getByRole("textbox", { name: "Message" });
      await composer.fill("Draft before cancel");

      // Cancel via Cancel button -> no-op
      await openHeaderMenu(alicePage);
      await alicePage.getByRole("menuitem", { name: "Block" }).click();
      const dialog = alicePage.getByRole("alertdialog");
      await expect(dialog).toBeVisible();
      await expect(dialog).toContainText(`Block ${bob.user.display_name}?`);
      await expect(dialog).toContainText(
        "You will no longer receive direct messages from this person. They will not be notified.",
      );
      await dialog.getByRole("button", { name: "Cancel" }).click();
      await expect(dialog).toBeHidden();
      await expect(composer).toHaveValue("Draft before cancel");

      // Cancel via Escape -> no-op
      await openHeaderMenu(alicePage);
      await alicePage.getByRole("menuitem", { name: "Block" }).click();
      await expect(dialog).toBeVisible();
      await alicePage.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await expect(alicePage).toHaveURL(new RegExp(`/conversations/${dmId}$`));
      await expect(composer).toHaveValue("Draft before cancel");

      // Cancel via backdrop -> no-op
      await openHeaderMenu(alicePage);
      await alicePage.getByRole("menuitem", { name: "Block" }).click();
      await expect(dialog).toBeVisible();
      await alicePage.getByTestId("block-dialog-backdrop").click({ position: { x: 5, y: 5 } });
      await expect(dialog).toBeHidden();
      await expect(composer).toHaveValue("Draft before cancel");

      const blocksBefore = await listBlocksViaApi(request, alice.access_token);
      expect(blocksBefore.status()).toBe(200);
      expect(((await blocksBefore.json()) as { items: unknown[] }).items).toHaveLength(0);

      // Confirm block
      const bobFramesBeforeBlock = bobFrames.length;
      await openHeaderMenu(alicePage);
      await alicePage.getByRole("menuitem", { name: "Block" }).click();
      await dialog.getByRole("button", { name: "Block" }).click();
      await expect(dialog).toBeHidden();

      // Composer completely replaced with BlockedComposerNotice (no textarea or Send button)
      const notice = alicePage.getByRole("region", { name: "Blocked contact notice" });
      await expect(notice).toBeVisible();
      await expect(notice).toContainText(
        `You blocked ${bob.user.display_name}. Unblock to send messages.`,
      );
      await expect(notice.getByRole("button", { name: "Unblock" })).toBeVisible();
      await expect(alicePage.locator("textarea")).toHaveCount(0);
      await expect(alicePage.getByRole("button", { name: "Send" })).toHaveCount(0);

      // Sidebar row stays visually unchanged with no "Blocked" badge
      await expect(aliceRow).not.toContainText(/blocked/i);
      await expect(alicePage.getByText("Hi Bob pre-block")).toBeVisible();

      // Direct POST .../messages by blocker returns 403 conversation_blocked
      const blockerSend = await sendMessageViaApi(request, alice.access_token, dmId, "Should fail");
      expect(blockerSend.status()).toBe(403);
      const blockerSendBody = (await blockerSend.json()) as { error?: { code?: string } };
      expect(blockerSendBody.error?.code).toBe("conversation_blocked");

      // Partner receives zero WS events and zero error UI
      await bobPage.evaluate(
        () => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))),
      );
      const newBobFrames = bobFrames.slice(bobFramesBeforeBlock);
      expect(newBobFrames.some((f) => f.includes("user_blocked") || f.includes("block"))).toBe(
        false,
      );
      await expect(bobPage.getByRole("alert")).toHaveCount(0);
    } finally {
      await aliceCtx.close();
      await bobCtx.close();
    }
  });

  test("V-02: Isolated blocked-period sends and zero retroactive delivery after unblock", async ({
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
    const dmId = dm.conversation.id;
    expect((await sendMessageViaApi(request, alice.access_token, dmId, "Pre-block hello")).status()).toBe(201);
    expect((await blockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);

    const aliceCtx = await browser.newContext();
    const bobCtx = await browser.newContext();
    const alicePage = await aliceCtx.newPage();
    const bobPage = await bobCtx.newPage();

    try {
      const aliceFrames = captureWsFrames(alicePage);
      await signInViaUi(alicePage, alice.user.email, password);
      await signInViaUi(bobPage, bob.user.email, password);

      await selectConversationRow(alicePage, dmId);
      await selectConversationRow(bobPage, dmId);

      const aliceFramesBefore = aliceFrames.length;

      // Bob sends two messages while blocked
      const bobComposer = bobPage.getByRole("textbox", { name: "Message" });
      await bobComposer.fill("Blocked send one");
      await bobPage.getByRole("button", { name: "Send", exact: true }).click();
      await expect(bobPage.getByRole("main").getByText("Blocked send one")).toBeVisible();

      await bobComposer.fill("Blocked send two");
      await bobPage.getByRole("button", { name: "Send", exact: true }).click();
      await expect(bobPage.getByRole("main").getByText("Blocked send two")).toBeVisible();

      await expect(bobPage.getByRole("alert")).toHaveCount(0);

      // Bob's messages survive reload
      await bobPage.reload();
      await expect(bobPage.getByRole("main").getByText("Blocked send one")).toBeVisible();
      await expect(bobPage.getByRole("main").getByText("Blocked send two")).toBeVisible();

      // Alice receives zero updates in feed, sidebar, and WS stream
      await alicePage.evaluate(
        () => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))),
      );
      expect(aliceFrames.slice(aliceFramesBefore).some((f) => f.includes("Blocked send"))).toBe(
        false,
      );
      await expect(alicePage.getByText("Blocked send one")).toHaveCount(0);
      await expect(alicePage.getByText("Blocked send two")).toHaveCount(0);
      const aliceRow = alicePage.locator(`button[data-conversation-id="${dmId}"]`);
      await expect(aliceRow).toContainText("Pre-block hello");

      // Alice unblocks directly from BlockedComposerNotice
      await alicePage
        .getByRole("region", { name: "Blocked contact notice" })
        .getByRole("button", { name: "Unblock" })
        .click();
      await expect(alicePage.getByRole("textbox", { name: "Message" })).toBeVisible();

      // Zero retroactive delivery even after reload
      await alicePage.reload();
      await expect(alicePage.getByRole("main").getByText("Pre-block hello")).toBeVisible();
      await expect(alicePage.getByText("Blocked send one")).toHaveCount(0);
      await expect(alicePage.getByText("Blocked send two")).toHaveCount(0);

      // Bob still sees his blocked-period sends permanently
      await expect(bobPage.getByRole("main").getByText("Blocked send one")).toBeVisible();
      await expect(bobPage.getByRole("main").getByText("Blocked send two")).toBeVisible();

      // Post-unblock messages exchange normally
      await bobPage.getByRole("textbox", { name: "Message" }).fill("Post-unblock from Bob");
      await bobPage.getByRole("button", { name: "Send", exact: true }).click();
      await expect(alicePage.getByRole("main").getByText("Post-unblock from Bob")).toBeVisible();

      await alicePage.getByRole("textbox", { name: "Message" }).fill("Post-unblock from Alice");
      await alicePage.getByRole("button", { name: "Send", exact: true }).click();
      await expect(bobPage.getByRole("main").getByText("Post-unblock from Alice")).toBeVisible();
    } finally {
      await aliceCtx.close();
      await bobCtx.close();
    }
  });

  test("V-03: Direct unblock across all three DM entry points without confirmation modal", async ({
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
    const dmId = dm.conversation.id;

    await signInViaUi(page, alice.user.email, password);
    await selectConversationRow(page, dmId);

    // (a) Unblock from BlockedComposerNotice
    expect((await blockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);
    await page.reload();
    await page
      .getByRole("region", { name: "Blocked contact notice" })
      .getByRole("button", { name: "Unblock" })
      .click();
    await expect(page.getByRole("alertdialog")).toHaveCount(0);
    await expect(page.getByRole("textbox", { name: "Message", exact: true })).toBeVisible();

    // (b) Unblock from DM header menu
    expect((await blockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);
    await page.reload();
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Unblock" }).click();
    await expect(page.getByRole("alertdialog")).toHaveCount(0);
    await expect(page.getByRole("textbox", { name: "Message", exact: true })).toBeVisible();

    // (c) Unblock from PartnerProfilePopover
    expect((await blockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);
    await page.reload();
    await page
      .locator("header h1")
      .getByRole("button", { name: `View profile for ${bob.user.display_name}` })
      .click();
    const popover = page.getByRole("dialog", { name: `${bob.user.display_name} profile` });
    await popover.getByRole("button", { name: "Unblock" }).click();
    await expect(page.getByRole("alertdialog")).toHaveCount(0);
    await expect(popover).toBeHidden();
    await expect(page.getByRole("textbox", { name: "Message", exact: true })).toBeVisible();
  });

  test("V-04: Account Settings Blocked users list, empty state, and live US-04 display-name update", async ({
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
    const sam = await registerViaApi(request, {
      displayName: "Sam",
      username: `SamOriginal_${tag}`,
      email: `sam_${tag}@example.com`,
      password,
    });
    const carol = await registerViaApi(request, {
      displayName: `Carol ${tag}`,
      username: `carol_${tag}`,
      email: `carol_${tag}@example.com`,
      password,
    });

    await signInViaUi(page, alice.user.email, password);
    await page.goto("/settings");

    // Empty state
    await expect(page.getByRole("heading", { level: 2, name: "Blocked users" })).toBeVisible();
    await expect(page.getByText("No blocked users")).toBeVisible();
    await expect(page.getByText("You have not blocked anyone.")).toBeVisible();

    // Block Sam and Carol, then update Sam's display name (US-04) with consecutive spaces
    expect((await blockViaApi(request, alice.access_token, sam.user.id)).status()).toBe(200);
    expect((await blockViaApi(request, alice.access_token, carol.user.id)).status()).toBe(200);
    await updateDisplayNameViaApi(request, sam.access_token, "Samantha  Updated");

    await page.reload();
    const list = page.getByRole("list", { name: "Blocked users list" });
    await expect(list).toBeVisible();
    await expect(list).toContainText("Samantha  Updated");
    await expect(list).toContainText(`@${sam.user.username}`);
    await expect(list).toContainText(carol.user.display_name);

    // Unblock both directly and confirm empty state returns
    await list.getByRole("button", { name: "Unblock Samantha  Updated" }).click();
    await expect(list).not.toContainText("Samantha  Updated");

    await list.getByRole("button", { name: `Unblock ${carol.user.display_name}` }).click();
    await expect(page.getByText("No blocked users")).toBeVisible();
  });

  test("V-05: Mutual blocking and asymmetric unblock without leakage", async ({ request }) => {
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
    const dmId = dm.conversation.id;

    expect((await blockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);
    expect((await blockViaApi(request, bob.access_token, alice.user.id)).status()).toBe(200);

    // Neither can send
    expect((await sendMessageViaApi(request, alice.access_token, dmId, "A1")).status()).toBe(403);
    expect((await sendMessageViaApi(request, bob.access_token, dmId, "B1")).status()).toBe(403);

    // A unblocks B while B still blocks A
    expect((await unblockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);

    const aConv = await request.get(`${API_BASE_URL}/api/v1/conversations/${dmId}`, {
      headers: { Authorization: `Bearer ${alice.access_token}` },
    });
    const aConvBody = (await aConv.json()) as ConversationSummaryApiResponse;
    expect(aConvBody.is_blocked_by_me).toBe(false);

    // A sends a message — isolated strictly to A, never leaks to B even after B unblocks A
    expect((await sendMessageViaApi(request, alice.access_token, dmId, "Isolated from A")).status()).toBe(201);
    expect((await unblockViaApi(request, bob.access_token, alice.user.id)).status()).toBe(200);

    const bobMessagesRes = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${dmId}/messages`,
      { headers: { Authorization: `Bearer ${bob.access_token}` } },
    );
    const bobMessages = (await bobMessagesRes.json()) as { items: Array<{ body: string }> };
    expect(bobMessages.items.some((m) => m.body === "Isolated from A")).toBe(false);
  });

  test("V-06: Hide and Clear interoperability while blocked", async ({ page, request }) => {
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
    const dmId = dm.conversation.id;
    expect((await sendMessageViaApi(request, alice.access_token, dmId, "Old pre-block")).status()).toBe(201);
    expect((await blockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);

    // Hide DM as Alice while blocking Bob
    expect(
      (
        await request.post(`${API_BASE_URL}/api/v1/conversations/${dmId}/hide`, {
          headers: { Authorization: `Bearer ${alice.access_token}` },
        })
      ).status(),
    ).toBe(200);

    // Bob sends a message while hidden & blocked — DM must NOT resurface
    expect((await sendMessageViaApi(request, bob.access_token, dmId, "Hidden blocked send")).status()).toBe(201);

    await signInViaUi(page, alice.user.email, password);
    await expect(page.locator(`button[data-conversation-id="${dmId}"]`)).toHaveCount(0);

    // Search Bob in sidebar People and reopen DM
    await page.getByRole("searchbox", { name: /search/i }).fill(bob.user.username);
    await page.getByRole("button", { name: new RegExp(bob.user.display_name) }).click();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmId}$`));
    await expect(page.getByRole("region", { name: "Blocked contact notice" })).toBeVisible();
    await expect(page.getByRole("main").getByText("Old pre-block")).toBeVisible();
    await expect(page.getByText("Hidden blocked send")).toHaveCount(0);

    // Clear DM while blocked — pre-block history cleared, block stays active
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Clear chat" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Clear chat" }).click();
    await expect(page.getByText("Old pre-block")).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Blocked contact notice" })).toBeVisible();

    const bobMsgsRes = await request.get(`${API_BASE_URL}/api/v1/conversations/${dmId}/messages`, {
      headers: { Authorization: `Bearer ${bob.access_token}` },
    });
    const bobMsgs = (await bobMsgsRes.json()) as { items: Array<{ body: string }> };
    expect(bobMsgs.items.some((m) => m.body === "Old pre-block")).toBe(true);
  });

  test("V-07: Two-tab acting-user convergence and durability with zero partner WS events", async ({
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
    const dmId = dm.conversation.id;

    const aliceCtx = await browser.newContext();
    const bobCtx = await browser.newContext();
    const tab1 = await aliceCtx.newPage();
    const tab2 = await aliceCtx.newPage();
    const bobPage = await bobCtx.newPage();

    try {
      const bobFrames = captureWsFrames(bobPage);
      await signInViaUi(tab1, alice.user.email, password);
      await tab2.goto("/settings");
      await signInViaUi(bobPage, bob.user.email, password);

      await selectConversationRow(tab1, dmId);
      await expect(tab2.getByText("No blocked users")).toBeVisible();

      const bobFramesBefore = bobFrames.length;

      // Block in Tab 1 -> Tab 2 updates live
      await openHeaderMenu(tab1);
      await tab1.getByRole("menuitem", { name: "Block" }).click();
      await tab1.getByRole("alertdialog").getByRole("button", { name: "Block" }).click();
      await expect(tab1.getByRole("region", { name: "Blocked contact notice" })).toBeVisible();
      await expect(tab2.getByRole("list", { name: "Blocked users list" })).toContainText(
        bob.user.display_name,
      );

      // Unblock in Tab 2 -> Tab 1 restores composer live
      await tab2
        .getByRole("button", { name: `Unblock ${bob.user.display_name}` })
        .click();
      await expect(tab2.getByText("No blocked users")).toBeVisible();
      await expect(tab1.getByRole("textbox", { name: "Message", exact: true })).toBeVisible();

      await bobPage.evaluate(
        () => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))),
      );
      expect(
        bobFrames
          .slice(bobFramesBefore)
          .some((f) => f.includes("user_blocked") || f.includes("user_unblocked")),
      ).toBe(false);
    } finally {
      await aliceCtx.close();
      await bobCtx.close();
    }
  });

  test("V-08: Backend auth, self-block, invalid UUID, idempotency, and rate-limit 429", async ({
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

    // Unauth 401
    expect((await request.get(`${API_BASE_URL}/api/v1/blocks`)).status()).toBe(401);
    expect((await request.put(`${API_BASE_URL}/api/v1/blocks/${bob.user.id}`)).status()).toBe(401);
    expect((await request.delete(`${API_BASE_URL}/api/v1/blocks/${bob.user.id}`)).status()).toBe(
      401,
    );

    // Self-block 400
    const selfRes = await blockViaApi(request, alice.access_token, alice.user.id);
    expect(selfRes.status()).toBe(400);
    expect(((await selfRes.json()) as { error?: { code?: string } }).error?.code).toBe(
      "self_block_not_allowed",
    );

    // Malformed UUID 404
    const badRes = await blockViaApi(request, alice.access_token, "not-a-uuid");
    expect(badRes.status()).toBe(404);
    expect(((await badRes.json()) as { error?: { code?: string } }).error?.code).toBe(
      "user_unavailable",
    );

    // Idempotent PUT/DELETE
    expect((await blockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);
    expect((await blockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);
    expect((await unblockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);
    expect((await unblockViaApi(request, alice.access_token, bob.user.id)).status()).toBe(200);

    // Rate limit 20/60s -> 429 on 21st request
    await resetRateLimits(request);
    let saw429 = false;
    for (let i = 0; i < 21; i += 1) {
      const res = await blockViaApi(request, alice.access_token, bob.user.id);
      if (res.status() === 429) {
        saw429 = true;
        expect(res.headers()["retry-after"]).toBeTruthy();
        break;
      }
      expect(res.status()).toBe(200);
    }
    expect(saw429).toBe(true);
  });

  test("V-09: Offline error honesty, 320px/390px/1280px overflow, touch targets, focus, and English copy", async ({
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
    const dmId = dm.conversation.id;

    // Desktop 1280x720
    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.email, password);
    await selectConversationRow(page, dmId);

    // Simulate network failure on block
    await page.route(`**/api/v1/blocks/${bob.user.id}`, (route) => route.abort("failed"));
    await page.getByRole("textbox", { name: "Message", exact: true }).fill("Keep this draft");
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Block" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Block" }).click();
    await expect(page.getByRole("alert")).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Message", exact: true })).toHaveValue("Keep this draft");
    await page.unroute(`**/api/v1/blocks/${bob.user.id}`);

    // Simulate 429 rate-limit message honesty
    await page.route(`**/api/v1/blocks/${bob.user.id}`, (route) =>
      route.fulfill({
        status: 429,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "rate_limited",
            message: RATE_LIMIT_MESSAGE,
          },
        }),
      }),
    );
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Block" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Block" }).click();
    await expect(page.getByRole("alert")).toContainText(RATE_LIMIT_MESSAGE);
    await page.unroute(`**/api/v1/blocks/${bob.user.id}`);

    await assertNoHorizontalOverflow(page, "desktop 1280x720 DM");
    await assertNoProhibitedControls(page, "desktop 1280x720 DM");
    expect(await page.evaluate(() => document.body.innerText)).not.toMatch(SPANISH_COPY_PATTERN);

    // Mobile 390x844 and 320x640 checks
    for (const vp of [
      { width: 390, height: 844, label: "mobile 390x844" },
      { width: 320, height: 640, label: "mobile 320x640" },
    ]) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.goto(`/conversations/${dmId}`);
      await expect(page.locator("header h1")).toBeVisible();
      await assertNoHorizontalOverflow(page, `${vp.label} DM`);
      await assertTouchTargetsAtLeast44px(page, `${vp.label} DM`);

      await page.goto("/settings");
      await expect(page.getByRole("heading", { level: 2, name: "Blocked users" })).toBeVisible();
      await assertNoHorizontalOverflow(page, `${vp.label} Settings`);
      await assertTouchTargetsAtLeast44px(page, `${vp.label} Settings`);
      await assertNoProhibitedControls(page, `${vp.label} Settings`);
      expect(await page.evaluate(() => document.body.innerText)).not.toMatch(SPANISH_COPY_PATTERN);
    }

    // Focus trap and Escape restoration in BlockUserDialog
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/conversations/${dmId}`);
    await openHeaderMenu(page);
    await page.getByRole("menuitem", { name: "Block" }).click();
    const dialog = page.getByRole("alertdialog");
    await expect(dialog).toBeVisible();
    const cancelBtn = dialog.getByRole("button", { name: "Cancel" });
    const blockBtn = dialog.getByRole("button", { name: "Block" });
    await expect(cancelBtn).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(blockBtn).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(cancelBtn).toBeFocused();
    await page.keyboard.press("Shift+Tab");
    await expect(blockBtn).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmId}$`));
  });
});
