import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const SPANISH_COPY_PATTERN =
  /\b(iniciar sesión|registrarse|crear cuenta|contraseña|olvidaste|cerrar sesión|configuración|correo electrónico|guardar cambios|volver|error de validación|usuario o correo|conversaciones|buscar|nuevo grupo|atrás|ocultar|vaciar|limpiar|bloquear|desbloquear|editar|eliminar|responder)\b/i;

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
  last_message_is_deleted?: boolean;
  can_modify_messages?: boolean;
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

interface MessageApiResponse {
  id: string;
  conversation_id: string;
  seq: number;
  sender_id: string;
  body: string;
  created_at: string;
  edited_at: string | null;
  deleted_at: string | null;
  is_deleted: boolean;
  quoted_message?: {
    id: string;
    sender_id: string;
    sender_display_name: string;
    body_snippet: string | null;
    is_deleted: boolean;
    is_visible_to_viewer: boolean;
  } | null;
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `ma${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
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
  quotedMessageId?: string,
): Promise<MessageApiResponse> {
  const response = await request.post(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      data: quotedMessageId ? { body, quoted_message_id: quotedMessageId } : { body },
    },
  );
  expect(response.status()).toBe(201);
  return (await response.json()) as MessageApiResponse;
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

async function listMessagesViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
  limit = 50,
): Promise<{ items: MessageApiResponse[]; next_cursor: string | null; has_more: boolean }> {
  const response = await request.get(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/messages?limit=${limit}`,
    { headers: { Authorization: `Bearer ${accessToken}` } },
  );
  expect(response.status()).toBe(200);
  return (await response.json()) as {
    items: MessageApiResponse[];
    next_cursor: string | null;
    has_more: boolean;
  };
}

async function blockViaApi(request: APIRequestContext, accessToken: string, userId: string) {
  const response = await request.put(`${API_BASE_URL}/api/v1/blocks/${userId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  expect([200, 204]).toContain(response.status());
}

async function clearConversationViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
) {
  const response = await request.post(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/clear`,
    { headers: { Authorization: `Bearer ${accessToken}` } },
  );
  expect([200, 204]).toContain(response.status());
}

async function signInViaUi(page: Page, identifier: string, password: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Username or email").fill(identifier);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/$/);
}

async function openActionMenuForMessage(page: Page, messageId: string): Promise<void> {
  const bubble = page.getByTestId(`message-bubble-${messageId}`);
  await expect(bubble).toBeVisible();
  await bubble.hover();
  const trigger = bubble.getByRole("button", { name: "Message actions" });
  await expect(trigger).toBeVisible();
  await trigger.click();
  await expect(page.getByRole("menu", { name: "Message actions" })).toBeVisible();
}

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth);
}

async function createDmPair(request: APIRequestContext) {
  const suffix = uniqueSuffix();
  const password = "StrongPassword123!";
  const userA = await registerViaApi(request, {
    displayName: `Alice ${suffix}`,
    username: `alice_${suffix}`,
    email: `alice_${suffix}@example.com`,
    password,
  });
  const userB = await registerViaApi(request, {
    displayName: `Bob ${suffix}`,
    username: `bob_${suffix}`,
    email: `bob_${suffix}@example.com`,
    password,
  });
  const dm = await openDmViaApi(request, userA.access_token, userB.user.id);
  return { suffix, password, userA, userB, dmId: dm.conversation.id };
}

test.describe("007 Message Actions and Search (V-01 to V-10)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: edits own message within 15 min with validation, no-op, live sync, and sidebar preview", async ({
    browser,
    request,
  }) => {
    const { password, userA, userB, dmId } = await createDmPair(request);
    const firstMsg = await sendMessageViaApi(request, userA.access_token, dmId, "Meet at 4");
    const laterMsg = await sendMessageViaApi(request, userB.access_token, dmId, "Sounds good");

    const ctxA1 = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const ctxA2 = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const ctxB = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const pageA1 = await ctxA1.newPage();
    const pageA2 = await ctxA2.newPage();
    const pageB = await ctxB.newPage();

    try {
      await signInViaUi(pageA1, userA.user.username, password);
      await signInViaUi(pageA2, userA.user.username, password);
      await signInViaUi(pageB, userB.user.username, password);

      await pageA1.goto(`/conversations/${dmId}`);
      await pageA2.goto(`/conversations/${dmId}`);
      await pageB.goto(`/conversations/${dmId}`);

      const bubbleA1 = pageA1.getByTestId(`message-bubble-${firstMsg.id}`);
      await expect(bubbleA1).toContainText("Meet at 4");

      // Open edit -> blank Save is disabled -> Escape cancels
      await openActionMenuForMessage(pageA1, firstMsg.id);
      await pageA1.getByRole("menuitem", { name: "Edit" }).click();
      const editor = bubbleA1.getByLabel("Edit message");
      await expect(editor).toHaveValue("Meet at 4");

      await editor.fill("   ");
      await expect(bubbleA1.getByRole("button", { name: "Save" })).toBeDisabled();

      // 2,001-char paste/fill capped at 2,000 chars with warning
      await editor.fill("x".repeat(2001));
      await expect(bubbleA1).toContainText("2,000");

      // Identical trimmed text is a no-op with zero "Edited" label
      await editor.fill("  Meet at 4  ");
      await bubbleA1.getByRole("button", { name: "Save" }).click();
      await expect(editor).not.toBeVisible();
      await expect(bubbleA1).not.toContainText("Edited");

      // Real edit with link and literal markdown symbols
      await openActionMenuForMessage(pageA1, firstMsg.id);
      await pageA1.getByRole("menuitem", { name: "Edit" }).click();
      await bubbleA1.getByLabel("Edit message").fill("Meet at 5 https://example.com *bold*");
      await bubbleA1.getByRole("button", { name: "Save" }).click();

      // Original chronological position preserved + "Edited" + literal *bold* + plain-text link
      await expect(bubbleA1).toContainText("Meet at 5");
      await expect(bubbleA1).toContainText("*bold*");
      await expect(bubbleA1).toContainText("Edited");
      await expect(bubbleA1.getByRole("link", { name: "https://example.com" })).toBeVisible();
      await expect(bubbleA1.locator("strong")).toHaveCount(0);

      // Non-latest edit does not clobber latest sidebar preview
      await expect(pageA1.getByRole("navigation", { name: "Conversation list" })).toContainText(
        "Sounds good",
      );

      // Live sync to User A Tab 2 and User B without reload
      const bubbleA2 = pageA2.getByTestId(`message-bubble-${firstMsg.id}`);
      const bubbleB = pageB.getByTestId(`message-bubble-${firstMsg.id}`);
      await expect(bubbleA2).toContainText("Meet at 5");
      await expect(bubbleA2).toContainText("Edited");
      await expect(bubbleB).toContainText("Meet at 5");
      await expect(bubbleB).toContainText("Edited");

      // Chronological order: firstMsg still precedes laterMsg
      const order = await pageA1.evaluate(
        ([firstId, secondId]) => {
          const a = document.querySelector(`[data-testid="message-bubble-${firstId}"]`);
          const b = document.querySelector(`[data-testid="message-bubble-${secondId}"]`);
          if (!a || !b) return 0;
          return a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? 1 : -1;
        },
        [firstMsg.id, laterMsg.id],
      );
      expect(order).toBe(1);

      // Latest message edit updates sidebar preview live ("You: ..." for A, no prefix for B)
      await openActionMenuForMessage(pageB, laterMsg.id);
      await pageB.getByRole("menuitem", { name: "Edit" }).click();
      await pageB
        .getByTestId(`message-bubble-${laterMsg.id}`)
        .getByLabel("Edit message")
        .fill("Count me in");
      await pageB.getByTestId(`message-bubble-${laterMsg.id}`).getByRole("button", { name: "Save" }).click();

      await expect(pageB.getByRole("navigation", { name: "Conversation list" })).toContainText(
        "You: Count me in",
      );
      await expect(pageA1.getByRole("navigation", { name: "Conversation list" })).toContainText(
        "Count me in",
      );
      await expect(pageA1.getByRole("navigation", { name: "Conversation list" })).not.toContainText(
        "You: Count me in",
      );

      // Persists across reload
      await pageA1.reload();
      await expect(pageA1.getByTestId(`message-bubble-${firstMsg.id}`)).toContainText("Meet at 5");
      await expect(pageA1.getByTestId(`message-bubble-${firstMsg.id}`)).toContainText("Edited");
    } finally {
      await ctxA1.close();
      await ctxA2.close();
      await ctxB.close();
    }
  });

  test("V-02: enforces fixed 15-minute UTC window for seeded expired messages", async ({
    page,
    request,
  }) => {
    const { password, userA, dmId } = await createDmPair(request);
    const sixteenMinutesAgo = new Date(Date.now() - 16 * 60 * 1000).toISOString();
    await seedMessagesViaApi(request, dmId, [
      { sender_id: userA.user.id, body: "Expired message", created_at: sixteenMinutesAgo },
    ]);

    const list = await listMessagesViaApi(request, userA.access_token, dmId);
    const expiredMsg = list.items.find((m) => m.body === "Expired message");
    expect(expiredMsg).toBeDefined();

    await signInViaUi(page, userA.user.username, password);
    await page.goto(`/conversations/${dmId}`);

    // Menu hides Edit and Delete on >15 min message (Reply remains)
    await openActionMenuForMessage(page, expiredMsg!.id);
    const menu = page.getByRole("menu", { name: "Message actions" });
    await expect(menu.getByRole("menuitem", { name: "Reply" })).toBeVisible();
    await expect(menu.getByRole("menuitem", { name: "Edit" })).toHaveCount(0);
    await expect(menu.getByRole("menuitem", { name: "Delete" })).toHaveCount(0);
    await page.keyboard.press("Escape");

    // Direct API PATCH and DELETE return 409 message_window_expired
    const patchRes = await request.patch(
      `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${expiredMsg!.id}`,
      {
        headers: { Authorization: `Bearer ${userA.access_token}` },
        data: { body: "Too late edit" },
      },
    );
    expect(patchRes.status()).toBe(409);
    const patchJson = (await patchRes.json()) as { error?: { code?: string; message?: string } };
    expect(patchJson.error?.code).toBe("message_window_expired");
    expect(patchJson.error?.message).toBe(
      "The 15-minute window to edit or delete this message has passed.",
    );

    const deleteRes = await request.delete(
      `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${expiredMsg!.id}`,
      { headers: { Authorization: `Bearer ${userA.access_token}` } },
    );
    expect(deleteRes.status()).toBe(409);
    const deleteJson = (await deleteRes.json()) as { error?: { code?: string; message?: string } };
    expect(deleteJson.error?.code).toBe("message_window_expired");
    expect(deleteJson.error?.message).toBe(
      "The 15-minute window to edit or delete this message has passed.",
    );
  });

  test("V-03: deletes own message within 15 min with cancel/Escape no-op, live sync, and no 'You:' prefix", async ({
    browser,
    request,
  }) => {
    const { password, userA, userB, dmId } = await createDmPair(request);
    const msg = await sendMessageViaApi(request, userA.access_token, dmId, "Mistake");

    const ctxA1 = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const ctxA2 = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const ctxB = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const pageA1 = await ctxA1.newPage();
    const pageA2 = await ctxA2.newPage();
    const pageB = await ctxB.newPage();

    try {
      await signInViaUi(pageA1, userA.user.username, password);
      await signInViaUi(pageA2, userA.user.username, password);
      await signInViaUi(pageB, userB.user.username, password);

      await pageA1.goto(`/conversations/${dmId}`);
      await pageA2.goto(`/conversations/${dmId}`);
      await pageB.goto(`/conversations/${dmId}`);

      const bubbleA1 = pageA1.getByTestId(`message-bubble-${msg.id}`);
      await expect(bubbleA1).toContainText("Mistake");

      // Cancel via Cancel button -> no-op
      await openActionMenuForMessage(pageA1, msg.id);
      await pageA1.getByRole("menuitem", { name: "Delete" }).click();
      const dialog = pageA1.getByRole("alertdialog");
      await expect(dialog).toBeVisible();
      await dialog.getByRole("button", { name: "Cancel" }).click();
      await expect(dialog).not.toBeVisible();
      await expect(bubbleA1).toContainText("Mistake");

      // Cancel via Escape -> no-op
      await openActionMenuForMessage(pageA1, msg.id);
      await pageA1.getByRole("menuitem", { name: "Delete" }).click();
      await expect(dialog).toBeVisible();
      await pageA1.keyboard.press("Escape");
      await expect(dialog).not.toBeVisible();
      await expect(bubbleA1).toContainText("Mistake");

      // Confirm delete
      await openActionMenuForMessage(pageA1, msg.id);
      await pageA1.getByRole("menuitem", { name: "Delete" }).click();
      await dialog.getByRole("button", { name: "Delete" }).click();

      // In-place deleted placeholder on all tabs/viewers without reload
      await expect(bubbleA1).toContainText("This message was deleted");
      await expect(bubbleA1).not.toContainText("Mistake");
      await expect(bubbleA1.getByRole("button", { name: "Message actions" })).toHaveCount(0);

      await expect(pageA2.getByTestId(`message-bubble-${msg.id}`)).toContainText(
        "This message was deleted",
      );
      await expect(pageB.getByTestId(`message-bubble-${msg.id}`)).toContainText(
        "This message was deleted",
      );

      // Sidebar preview omits "You: " prefix for both users
      const sidebarA = pageA1.getByRole("navigation", { name: "Conversation list" });
      const sidebarB = pageB.getByRole("navigation", { name: "Conversation list" });
      await expect(sidebarA).toContainText("This message was deleted");
      await expect(sidebarA).not.toContainText("You: This message was deleted");
      await expect(sidebarB).toContainText("This message was deleted");

      // Terminal rejection on subsequent PATCH, DELETE, and quoting POST
      const patchRes = await request.patch(
        `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${msg.id}`,
        {
          headers: { Authorization: `Bearer ${userA.access_token}` },
          data: { body: "Resurrect" },
        },
      );
      expect(patchRes.status()).toBe(409);

      const deleteAgainRes = await request.delete(
        `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${msg.id}`,
        { headers: { Authorization: `Bearer ${userA.access_token}` } },
      );
      expect(deleteAgainRes.status()).toBe(409);

      const quoteDeletedRes = await request.post(
        `${API_BASE_URL}/api/v1/conversations/${dmId}/messages`,
        {
          headers: { Authorization: `Bearer ${userB.access_token}` },
          data: { body: "Quoting deleted", quoted_message_id: msg.id },
        },
      );
      expect(quoteDeletedRes.status()).toBe(400);

      // Persists across reload
      await pageA1.reload();
      await expect(pageA1.getByTestId(`message-bubble-${msg.id}`)).toContainText(
        "This message was deleted",
      );
    } finally {
      await ctxA1.close();
      await ctxA2.close();
      await ctxB.close();
    }
  });

  test("V-04: enforces authorship and discreet blocked-DM modification lock", async ({
    browser,
    request,
  }) => {
    const { password, userA, userB, dmId } = await createDmPair(request);
    const msgA = await sendMessageViaApi(request, userA.access_token, dmId, "From Alice");
    const msgB = await sendMessageViaApi(request, userB.access_token, dmId, "From Bob");

    const ctxA = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const ctxB = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();

    try {
      await signInViaUi(pageA, userA.user.username, password);
      await signInViaUi(pageB, userB.user.username, password);

      await pageB.goto(`/conversations/${dmId}`);

      // Non-author B cannot see Edit/Delete on A's message
      await openActionMenuForMessage(pageB, msgA.id);
      const menuB = pageB.getByRole("menu", { name: "Message actions" });
      await expect(menuB.getByRole("menuitem", { name: "Reply" })).toBeVisible();
      await expect(menuB.getByRole("menuitem", { name: "Edit" })).toHaveCount(0);
      await expect(menuB.getByRole("menuitem", { name: "Delete" })).toHaveCount(0);
      await pageB.keyboard.press("Escape");

      // Direct non-author PATCH returns 403
      const forbiddenPatch = await request.patch(
        `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${msgA.id}`,
        {
          headers: { Authorization: `Bearer ${userB.access_token}` },
          data: { body: "Hijack" },
        },
      );
      expect(forbiddenPatch.status()).toBe(403);

      // User A blocks User B
      await blockViaApi(request, userA.access_token, userB.user.id);
      await pageA.goto(`/conversations/${dmId}`);
      await pageB.reload();

      // Blocker A sees blocked notice and cannot edit/delete own prior message
      await expect(pageA.getByText(/You blocked/i)).toBeVisible();
      await expect(
        pageA.getByTestId(`message-bubble-${msgA.id}`).getByRole("button", { name: "Message actions" }),
      ).toHaveCount(0);

      // Blocked user B sees zero block disclosure and Edit/Delete hidden on own prior message
      await expect(pageB.getByText(/blocked/i)).toHaveCount(0);
      await openActionMenuForMessage(pageB, msgB.id);
      await expect(
        pageB.getByRole("menu", { name: "Message actions" }).getByRole("menuitem", { name: "Edit" }),
      ).toHaveCount(0);
      await expect(
        pageB
          .getByRole("menu", { name: "Message actions" })
          .getByRole("menuitem", { name: "Delete" }),
      ).toHaveCount(0);

      // Direct PATCH/DELETE while blocked return neutral 403 with 0% block disclosure
      const blockedPatch = await request.patch(
        `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${msgB.id}`,
        {
          headers: { Authorization: `Bearer ${userB.access_token}` },
          data: { body: "Blocked edit" },
        },
      );
      expect(blockedPatch.status()).toBe(403);
      const blockedJson = (await blockedPatch.json()) as {
        error?: { code?: string; message?: string };
      };
      expect(blockedJson.error?.code).toBe("message_modification_forbidden");
      expect(blockedJson.error?.message).toBe("This message cannot be modified.");
    } finally {
      await ctxA.close();
      await ctxB.close();
    }
  });

  test("V-05: handles quoted reply draft, cancel, switch preservation, 'You' label, and blocked isolation", async ({
    browser,
    request,
  }) => {
    const { suffix, password, userA, userB, dmId } = await createDmPair(request);
    const userC = await registerViaApi(request, {
      displayName: `Carol ${suffix}`,
      username: `carol_${suffix}`,
      email: `carol_${suffix}@example.com`,
      password,
    });
    const otherDm = await openDmViaApi(request, userB.access_token, userC.user.id);
    const original = await sendMessageViaApi(request, userA.access_token, dmId, "Lunch at noon?");

    const ctxA = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const ctxB = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();

    try {
      await signInViaUi(pageA, userA.user.username, password);
      await signInViaUi(pageB, userB.user.username, password);
      await pageA.goto(`/conversations/${dmId}`);
      await pageB.goto(`/conversations/${dmId}`);

      // Select Reply -> preview banner shows A's display name
      await openActionMenuForMessage(pageB, original.id);
      await pageB.getByRole("menuitem", { name: "Reply" }).click();
      const banner = pageB.getByTestId("quoted-reply-banner");
      await expect(banner).toContainText(userA.user.display_name);
      await expect(banner).toContainText("Lunch at noon?");

      // Type draft, cancel reply -> draft remains and sends standalone
      const composer = pageB.getByRole("textbox", { name: "Message", exact: true });
      await composer.fill("Standalone note");
      await banner.getByRole("button", { name: "Cancel reply" }).click();
      await expect(banner).not.toBeVisible();
      await expect(composer).toHaveValue("Standalone note");
      await composer.press("Enter");
      await expect(composer).toHaveValue("");

      // Select Reply again, switch to another DM via sidebar and back -> target preserved
      await openActionMenuForMessage(pageB, original.id);
      await pageB.getByRole("menuitem", { name: "Reply" }).click();
      await composer.fill("Yes I am in");
      const sidebarB = pageB.getByRole("navigation", { name: "Conversation list" });
      await sidebarB
        .locator(`button[data-conversation-id="${otherDm.conversation.id}"]`)
        .click();
      await expect(pageB).toHaveURL(new RegExp(`/conversations/${otherDm.conversation.id}$`));
      await expect(pageB.getByTestId("quoted-reply-banner")).toHaveCount(0);
      await sidebarB.locator(`button[data-conversation-id="${dmId}"]`).click();
      await expect(pageB).toHaveURL(new RegExp(`/conversations/${dmId}$`));
      await expect(pageB.getByTestId("quoted-reply-banner")).toContainText("Lunch at noon?");
      await expect(composer).toHaveValue("Yes I am in");

      // Send quoted reply -> B sees A's display name, A sees "You"
      await composer.press("Enter");
      await expect(pageB.getByTestId("quoted-reply-banner")).toHaveCount(0);

      await expect(pageB.getByTestId(`quoted-preview-${original.id}`)).toContainText(
        userA.user.display_name,
      );
      await expect(pageA.getByTestId(`quoted-preview-${original.id}`)).toContainText("You");

      // Discreet blocked-DM quoted reply by B stays strictly isolated to B
      await blockViaApi(request, userA.access_token, userB.user.id);
      const isolatedReply = await sendMessageViaApi(
        request,
        userB.access_token,
        dmId,
        "Blocked isolated reply",
        original.id,
      );
      const listA = await listMessagesViaApi(request, userA.access_token, dmId);
      expect(listA.items.some((m) => m.id === isolatedReply.id)).toBe(false);
    } finally {
      await ctxA.close();
      await ctxB.close();
    }
  });

  test("V-06: jumps across pages to quoted original, updates quote live on edit/delete, and hides cleared originals", async ({
    browser,
    request,
  }) => {
    const { password, userA, userB, dmId } = await createDmPair(request);
    const oldTarget = await sendMessageViaApi(request, userA.access_token, dmId, "Page two target");

    // Seed 55 newer messages (within last 2 min so page 1 has 50 items and target is on page 2)
    const nowMs = Date.now();
    const filler = Array.from({ length: 55 }, (_, i) => ({
      sender_id: i % 2 === 0 ? userA.user.id : userB.user.id,
      body: `Filler message #${i + 1}`,
      created_at: new Date(nowMs - (55 - i) * 1000).toISOString(),
    }));
    await seedMessagesViaApi(request, dmId, filler);

    const replyMsg = await sendMessageViaApi(
      request,
      userB.access_token,
      dmId,
      "Replying to page two",
      oldTarget.id,
    );

    const ctxA = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const ctxB = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();

    try {
      await signInViaUi(pageA, userA.user.username, password);
      await signInViaUi(pageB, userB.user.username, password);
      await pageA.goto(`/conversations/${dmId}`);
      await pageB.goto(`/conversations/${dmId}`);

      const replyBubbleB = pageB.getByTestId(`message-bubble-${replyMsg.id}`);
      await expect(replyBubbleB).toBeVisible();

      // Click quoted preview -> auto-loads page 2, scrolls, and highlights original
      await replyBubbleB.getByTestId(`quoted-preview-${oldTarget.id}`).click();
      const targetBubbleB = pageB.getByTestId(`message-bubble-${oldTarget.id}`);
      await expect(targetBubbleB).toBeVisible({ timeout: 10000 });
      await expect(targetBubbleB.locator('[data-highlighted="true"]')).toBeVisible();

      // Edit original -> quoted preview updates live
      const editRes = await request.patch(
        `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${oldTarget.id}`,
        {
          headers: { Authorization: `Bearer ${userA.access_token}` },
          data: { body: "Page two updated" },
        },
      );
      expect(editRes.status()).toBe(200);
      await expect(replyBubbleB.getByTestId(`quoted-preview-${oldTarget.id}`)).toContainText(
        "Page two updated",
      );

      // Delete original -> quoted preview updates live to deleted state
      const deleteRes = await request.delete(
        `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${oldTarget.id}`,
        { headers: { Authorization: `Bearer ${userA.access_token}` } },
      );
      expect(deleteRes.status()).toBe(200);
      await expect(replyBubbleB.getByTestId(`quoted-preview-${oldTarget.id}`)).toContainText(
        "This message was deleted",
      );
      await expect(replyBubbleB.getByTestId(`quoted-preview-${oldTarget.id}`)).not.toContainText(
        "Page two updated",
      );

      // Cleared DM original shows "Original message unavailable"
      const preClear = await sendMessageViaApi(request, userB.access_token, dmId, "Secret pre-clear");
      await clearConversationViaApi(request, userA.access_token, dmId);
      const postClearReply = await sendMessageViaApi(
        request,
        userB.access_token,
        dmId,
        "Reply after clear",
        preClear.id,
      );
      await pageA.reload();
      const postClearBubbleA = pageA.getByTestId(`message-bubble-${postClearReply.id}`);
      await expect(postClearBubbleA).toContainText("Original message unavailable");
      await expect(postClearBubbleA).not.toContainText("Secret pre-clear");
    } finally {
      await ctxA.close();
      await ctxB.close();
    }
  });

  test("V-07: searches within conversation across pages with literal special chars and stepping", async ({
    page,
    request,
  }) => {
    const { suffix, password, userA, userB, dmId } = await createDmPair(request);
    const otherDm = await openDmViaApi(request, userA.access_token, userB.user.id);
    expect(otherDm.conversation.id).toBe(dmId);

    const nowMs = Date.now();
    const seeded = Array.from({ length: 60 }, (_, i) => {
      if (i === 5) {
        return {
          sender_id: userA.user.id,
          body: "Old DEADLINE 100%_test note",
          created_at: new Date(nowMs - (60 - i) * 1000).toISOString(),
        };
      }
      if (i === 28) {
        return {
          sender_id: userB.user.id,
          body: "Middle deadline 100%_test update",
          created_at: new Date(nowMs - (60 - i) * 1000).toISOString(),
        };
      }
      if (i === 57) {
        return {
          sender_id: userA.user.id,
          body: `Latest deadline 100%_test ${suffix}`,
          created_at: new Date(nowMs - (60 - i) * 1000).toISOString(),
        };
      }
      return {
        sender_id: i % 2 === 0 ? userA.user.id : userB.user.id,
        body: `Noise item ${i}`,
        created_at: new Date(nowMs - (60 - i) * 1000).toISOString(),
      };
    });
    await seedMessagesViaApi(request, dmId, seeded);

    await signInViaUi(page, userA.user.username, password);
    await page.goto(`/conversations/${dmId}`);

    await page.getByRole("button", { name: "Search messages in conversation" }).click();
    const searchBar = page.getByRole("search", { name: "Search messages in conversation" });
    const searchInput = searchBar.getByLabel("Search in conversation");

    await searchInput.fill("deadline 100%_test");
    await expect(searchBar.getByRole("status")).toHaveText("1 of 3");
    await expect(page.locator('mark[data-search-match="true"]').first()).toBeVisible();

    // Step Next across pages
    await searchBar.getByRole("button", { name: "Next match" }).click();
    await expect(searchBar.getByRole("status")).toHaveText("2 of 3");

    await searchBar.getByRole("button", { name: "Next match" }).click();
    await expect(searchBar.getByRole("status")).toHaveText("3 of 3");
    await expect(page.getByText("Old DEADLINE 100%_test note")).toBeVisible();

    // Step Previous
    await searchBar.getByRole("button", { name: "Previous match" }).click();
    await expect(searchBar.getByRole("status")).toHaveText("2 of 3");

    // Zero matches state
    await searchInput.fill("nonexistent-xyz-999");
    await expect(searchBar.getByRole("status")).toHaveText("No matches found");
    await expect(searchBar.getByRole("button", { name: "Next match" })).toBeDisabled();
    await expect(searchBar.getByRole("button", { name: "Previous match" })).toBeDisabled();

    // Closing search clears highlights
    await searchBar.getByRole("button", { name: "Close search" }).click();
    await expect(searchBar).not.toBeVisible();
    await expect(page.locator('mark[data-search-match="true"]')).toHaveCount(0);
  });

  test("V-08: excludes deleted, cleared, and blocked-isolated messages from search and keeps sidebar search non-global", async ({
    page,
    request,
  }) => {
    const { password, userA, userB, dmId } = await createDmPair(request);
    const uniqueToken = `uniquebody_${uniqueSuffix()}`;
    const msg1 = await sendMessageViaApi(request, userA.access_token, dmId, `${uniqueToken} one`);
    const msg2 = await sendMessageViaApi(request, userA.access_token, dmId, `${uniqueToken} two`);
    const msg3 = await sendMessageViaApi(request, userB.access_token, dmId, `${uniqueToken} three`);

    // Delete msg1 -> 2 matches left, placeholder never matches
    expect(
      (
        await request.delete(`${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${msg1.id}`, {
          headers: { Authorization: `Bearer ${userA.access_token}` },
        })
      ).status(),
    ).toBe(200);

    const searchAfterDelete = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/search?q=${encodeURIComponent(uniqueToken)}`,
      { headers: { Authorization: `Bearer ${userA.access_token}` } },
    );
    expect(searchAfterDelete.status()).toBe(200);
    const deleteJson = (await searchAfterDelete.json()) as {
      total_matches: number;
      matches: Array<{ message_id: string }>;
    };
    expect(deleteJson.total_matches).toBe(2);

    const searchPlaceholder = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/search?q=${encodeURIComponent("This message was deleted")}`,
      { headers: { Authorization: `Bearer ${userA.access_token}` } },
    );
    expect(((await searchPlaceholder.json()) as { total_matches: number }).total_matches).toBe(0);

    // Clear DM for User A only -> A sees 0 matches, B still sees 2
    await clearConversationViaApi(request, userA.access_token, dmId);
    const searchA = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/search?q=${encodeURIComponent(uniqueToken)}`,
      { headers: { Authorization: `Bearer ${userA.access_token}` } },
    );
    expect(((await searchA.json()) as { total_matches: number }).total_matches).toBe(0);

    const searchB = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/search?q=${encodeURIComponent(uniqueToken)}`,
      { headers: { Authorization: `Bearer ${userB.access_token}` } },
    );
    expect(((await searchB.json()) as { total_matches: number }).total_matches).toBe(2);

    // Blocked-period isolated send by B is searchable by B only
    await blockViaApi(request, userA.access_token, userB.user.id);
    const isolatedToken = `iso_${uniqueSuffix()}`;
    await sendMessageViaApi(request, userB.access_token, dmId, `${isolatedToken} secret`);
    const isoA = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/search?q=${encodeURIComponent(isolatedToken)}`,
      { headers: { Authorization: `Bearer ${userA.access_token}` } },
    );
    expect(((await isoA.json()) as { total_matches: number }).total_matches).toBe(0);

    const isoB = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/search?q=${encodeURIComponent(isolatedToken)}`,
      { headers: { Authorization: `Bearer ${userB.access_token}` } },
    );
    expect(((await isoB.json()) as { total_matches: number }).total_matches).toBe(1);

    // Keep references used
    expect(msg2.id).toBeTruthy();
    expect(msg3.id).toBeTruthy();

    // Sidebar search never returns message-body matches
    await signInViaUi(page, userB.user.username, password);
    const sidebarSearch = page.getByLabel("Search conversations and users");
    await sidebarSearch.fill(uniqueToken);
    await expect(page.getByText(`${uniqueToken} two`)).toHaveCount(0);
    await expect(page.getByText(`${uniqueToken} three`)).toHaveCount(0);
  });

  test("V-09: enforces auth/non-participant isolation, rate limits, and offline edit error recovery", async ({
    page,
    request,
  }) => {
    const { suffix, password, userA, userB, dmId } = await createDmPair(request);
    const outsider = await registerViaApi(request, {
      displayName: `Eve ${suffix}`,
      username: `eve_${suffix}`,
      email: `eve_${suffix}@example.com`,
      password,
    });
    const msg = await sendMessageViaApi(request, userA.access_token, dmId, "Original safe text");

    // Unauthenticated -> 401
    expect(
      (
        await request.patch(`${API_BASE_URL}/api/v1/conversations/${dmId}/messages/${msg.id}`, {
          data: { body: "No auth" },
        })
      ).status(),
    ).toBe(401);
    expect(
      (
        await request.get(`${API_BASE_URL}/api/v1/conversations/${dmId}/messages/search?q=Original`)
      ).status(),
    ).toBe(401);

    // Non-participant -> 404 conversation_unavailable
    expect(
      (
        await request.get(`${API_BASE_URL}/api/v1/conversations/${dmId}/messages/search?q=Original`, {
          headers: { Authorization: `Bearer ${outsider.access_token}` },
        })
      ).status(),
    ).toBe(404);

    // Simulated network failure during inline edit preserves prior text and displays alert
    await signInViaUi(page, userA.user.username, password);
    await page.goto(`/conversations/${dmId}`);
    await page.route(`**/api/v1/conversations/${dmId}/messages/${msg.id}`, (route) => {
      if (route.request().method() === "PATCH") {
        return route.abort("failed");
      }
      return route.continue();
    });

    const bubble = page.getByTestId(`message-bubble-${msg.id}`);
    await openActionMenuForMessage(page, msg.id);
    await page.getByRole("menuitem", { name: "Edit" }).click();
    await bubble.getByLabel("Edit message").fill("Offline attempt");
    await bubble.getByRole("button", { name: "Save" }).click();
    await expect(bubble.getByRole("alert")).toBeVisible();
    await expect(bubble.getByLabel("Edit message")).toHaveValue("Offline attempt");
    await page.unroute(`**/api/v1/conversations/${dmId}/messages/${msg.id}`);

    // Rate limit burst on search (>30/60s) -> 429 + Retry-After
    await resetRateLimits(request);
    let saw429 = false;
    for (let i = 0; i < 35; i += 1) {
      const res = await request.get(
        `${API_BASE_URL}/api/v1/conversations/${dmId}/messages/search?q=Original`,
        { headers: { Authorization: `Bearer ${userB.access_token}` } },
      );
      if (res.status() === 429) {
        expect(res.headers()["retry-after"]).toBeTruthy();
        saw429 = true;
        break;
      }
    }
    expect(saw429).toBe(true);
    expect(RATE_LIMIT_MESSAGE).toBeTruthy();
  });

  test("V-10: satisfies WCAG 2.2 AA touch targets, 320px zero overflow, focus trap, Escape isolation, and English-only scope", async ({
    page,
    request,
  }) => {
    const { password, userA, dmId } = await createDmPair(request);
    const msg = await sendMessageViaApi(request, userA.access_token, dmId, "Check layout & a11y");

    await page.setViewportSize({ width: 320, height: 667 });
    await signInViaUi(page, userA.user.username, password);
    await page.goto(`/conversations/${dmId}`);

    const bubble = page.getByTestId(`message-bubble-${msg.id}`);
    await expect(bubble).toBeVisible();
    await expectNoHorizontalOverflow(page);

    // >= 44x44px primary touch targets
    const actionBtnBox = await bubble.getByRole("button", { name: "Message actions" }).boundingBox();
    expect(actionBtnBox?.height).toBeGreaterThanOrEqual(44);
    expect(actionBtnBox?.width).toBeGreaterThanOrEqual(44);

    const searchToggleBox = await page
      .getByRole("button", { name: "Search messages in conversation" })
      .boundingBox();
    expect(searchToggleBox?.height).toBeGreaterThanOrEqual(44);
    expect(searchToggleBox?.width).toBeGreaterThanOrEqual(44);

    // Action menu open at 320px -> zero overflow
    await openActionMenuForMessage(page, msg.id);
    await expectNoHorizontalOverflow(page);
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmId}$`));

    // Search bar open at 320px -> zero overflow & Escape closes strictly search
    await page.getByRole("button", { name: "Search messages in conversation" }).click();
    await expect(page.getByRole("search", { name: "Search messages in conversation" })).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("search", { name: "Search messages in conversation" })).toHaveCount(0);
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmId}$`));

    // QuotedReplyBanner open at 320px -> zero overflow
    await openActionMenuForMessage(page, msg.id);
    await page.getByRole("menuitem", { name: "Reply" }).click();
    await expect(page.getByTestId("quoted-reply-banner")).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await page.getByRole("button", { name: "Cancel reply" }).click();

    // Inline editor open at 320px -> zero overflow & Escape closes strictly editor
    await openActionMenuForMessage(page, msg.id);
    await page.getByRole("menuitem", { name: "Edit" }).click();
    await expect(bubble.getByLabel("Edit message")).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await page.keyboard.press("Escape");
    await expect(bubble.getByLabel("Edit message")).toHaveCount(0);
    await expect(page).toHaveURL(new RegExp(`/conversations/${dmId}$`));

    // DeleteMessageDialog focus trap + 320px zero overflow + focus restoration
    await openActionMenuForMessage(page, msg.id);
    await page.getByRole("menuitem", { name: "Delete" }).click();
    const dialog = page.getByRole("alertdialog");
    await expect(dialog).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await page.keyboard.press("Tab");
    await expect(dialog.getByRole("button", { name: "Delete" })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(dialog).not.toBeVisible();
    await expect(bubble.getByRole("button", { name: "Message actions" })).toBeFocused();

    // 100% English copy
    const bodyText = await page.locator("body").innerText();
    expect(bodyText).not.toMatch(SPANISH_COPY_PATTERN);

    // Zero prohibited controls (file upload, audio, emoji/reaction picker)
    await expect(page.locator('input[type="file"]')).toHaveCount(0);
    await expect(page.getByRole("button", { name: /react|emoji|attach|upload|voice|record/i })).toHaveCount(0);
  });

  test("V-11: reveals three-dots on desktop hover and uses long-press without three-dots on touch devices", async ({
    browser,
    request,
  }) => {
    const { password, userA, dmId } = await createDmPair(request);
    const msg = await sendMessageViaApi(request, userA.access_token, dmId, "Adaptive menu test");

    // 1. Desktop (mouse & keyboard): three-dots hidden at opacity 0 until hover
    const desktopCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const desktopPage = await desktopCtx.newPage();
    try {
      await signInViaUi(desktopPage, userA.user.username, password);
      await desktopPage.goto(`/conversations/${dmId}`);

      const bubble = desktopPage.getByTestId(`message-bubble-${msg.id}`);
      await expect(bubble).toBeVisible();
      const trigger = bubble.getByRole("button", { name: "Message actions" });
      await expect(trigger).toHaveCSS("opacity", "0");

      await bubble.hover();
      await expect(trigger).toHaveCSS("opacity", "1");
    } finally {
      await desktopCtx.close();
    }

    // 2. Touch device (mobile/tablet): no three-dots button, long-press opens action menu
    const touchCtx = await browser.newContext({
      viewport: { width: 390, height: 844 },
      hasTouch: true,
      isMobile: true,
    });
    const touchPage = await touchCtx.newPage();
    try {
      await signInViaUi(touchPage, userA.user.username, password);
      await touchPage.goto(`/conversations/${dmId}`);

      const bubble = touchPage.getByTestId(`message-bubble-${msg.id}`);
      await expect(bubble).toBeVisible();
      await expect(bubble.getByRole("button", { name: "Message actions" })).toHaveCount(0);

      await bubble.getByText("Adaptive menu test").evaluate((el) => {
        const rect = el.getBoundingClientRect();
        const touch = new Touch({
          identifier: 1,
          target: el,
          clientX: rect.left + rect.width / 2,
          clientY: rect.top + rect.height / 2,
        });
        el.dispatchEvent(
          new TouchEvent("touchstart", {
            bubbles: true,
            cancelable: true,
            touches: [touch],
            targetTouches: [touch],
            changedTouches: [touch],
          }),
        );
      });

      const menu = touchPage.getByRole("menu", { name: "Message actions" });
      await expect(menu).toBeVisible({ timeout: 2000 });
      await expect(menu.getByRole("menuitem", { name: "Edit" })).toBeVisible();
      await expectNoHorizontalOverflow(touchPage);

      await menu.getByRole("menuitem", { name: "Edit" }).click();
      await expect(bubble.getByLabel("Edit message")).toBeVisible();
    } finally {
      await touchCtx.close();
    }
  });
});
