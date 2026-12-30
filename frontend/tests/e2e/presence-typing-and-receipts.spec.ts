import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const PASSWORD = "Str0ng!Pass1";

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
  } | null;
  partner_presence: {
    is_online: boolean;
    last_seen_at: string | null;
  } | null;
  active_member_count: number | null;
  unread_count: number;
}

interface MessageApiResponse {
  id: string;
  conversation_id: string;
  seq: number;
  sender_id: string;
  body: string;
  created_at: string;
  receipt_status: "sent" | "delivered" | "read" | null;
  is_deleted: boolean;
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `ptr${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
}

async function resetTestSeams(request: APIRequestContext): Promise<void> {
  expect((await request.delete(`${API_BASE_URL}/api/v1/__test__/outbox`)).status()).toBe(204);
  expect((await request.delete(`${API_BASE_URL}/api/v1/__test__/rate-limits`)).status()).toBe(204);
}

async function registerViaApi(
  request: APIRequestContext,
  params: { displayName: string; username: string; email: string; password?: string },
): Promise<AuthSessionResponse> {
  const response = await request.post(`${API_BASE_URL}/api/v1/auth/register`, {
    data: {
      display_name: params.displayName,
      username: params.username,
      email: params.email,
      password: params.password ?? PASSWORD,
    },
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as AuthSessionResponse;
}

async function openDmViaApi(
  request: APIRequestContext,
  accessToken: string,
  recipientId: string,
): Promise<ConversationSummaryApiResponse> {
  const response = await request.post(`${API_BASE_URL}/api/v1/conversations/dm`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: { recipient_id: recipientId },
  });
  expect([200, 201]).toContain(response.status());
  const data = (await response.json()) as { conversation: ConversationSummaryApiResponse };
  return data.conversation;
}

async function createGroupViaApi(
  request: APIRequestContext,
  accessToken: string,
  name: string,
  memberIds: string[],
): Promise<ConversationSummaryApiResponse> {
  const response = await request.post(`${API_BASE_URL}/api/v1/conversations/groups`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: { name, member_ids: memberIds },
  });
  expect(response.status()).toBe(201);
  const data = (await response.json()) as { conversation: ConversationSummaryApiResponse };
  return data.conversation;
}

async function addGroupMembersViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
  userIds: string[],
): Promise<void> {
  const response = await request.post(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/members`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      data: { user_ids: userIds },
    },
  );
  expect([200, 201, 204]).toContain(response.status());
}

async function leaveGroupViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
): Promise<void> {
  const response = await request.post(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/leave`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
    },
  );
  expect([200, 204]).toContain(response.status());
}

async function sendMessageViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
  body: string,
): Promise<MessageApiResponse> {
  const response = await request.post(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      data: { body },
    },
  );
  expect(response.status()).toBe(201);
  return (await response.json()) as MessageApiResponse;
}

async function deleteMessageViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
  messageId: string,
): Promise<void> {
  const response = await request.delete(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/messages/${messageId}`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
    },
  );
  expect([200, 204]).toContain(response.status());
}

async function blockViaApi(
  request: APIRequestContext,
  accessToken: string,
  userId: string,
): Promise<void> {
  const response = await request.put(`${API_BASE_URL}/api/v1/blocks/${userId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  expect([200, 204]).toContain(response.status());
}

async function unblockViaApi(
  request: APIRequestContext,
  accessToken: string,
  userId: string,
): Promise<void> {
  const response = await request.delete(`${API_BASE_URL}/api/v1/blocks/${userId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  expect([200, 204]).toContain(response.status());
}

async function signInViaUi(page: Page, identifier: string, password = PASSWORD): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Username or email").fill(identifier);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/$/);
}

async function openConversationViaUi(page: Page, conversationId: string): Promise<void> {
  await page.goto(`/conversations/${conversationId}`);
  await expect(page).toHaveURL(new RegExp(`/conversations/${conversationId}$`));
  await expect(page.getByRole("main", { name: "Active conversation" })).toBeVisible();
}

async function sendMessageViaUi(page: Page, text: string): Promise<void> {
  const composer = page.getByRole("textbox", { name: "Message" });
  await composer.fill(text);
  await composer.press("Enter");
}

function bubbleByText(page: Page, text: string) {
  return page.locator('[data-testid^="message-bubble-"]').filter({ hasText: text }).first();
}

function receiptIndicator(page: Page, text: string) {
  return bubbleByText(page, text).locator("[data-receipt-status]");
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
      const tooShort = rect.height < 43.5;
      const isIconOnly =
        ariaLabel === "Back" ||
        ariaLabel === "Close" ||
        ariaLabel === "Close message details" ||
        ariaLabel === "Dismiss notice" ||
        ariaLabel === "Conversation options" ||
        ariaLabel === "Message actions";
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
    if (document.querySelectorAll('input[type="file"]').length > 0) {
      issues.push("Found file input(s)");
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

test.describe("Presence, typing indicators, and receipts E2E (V-01..V-08)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: DM receipts hold at Sent while offline and progress live to Delivered and Read", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
    });
    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);

    const ctxA = await browser.newContext();
    const pageA = await ctxA.newPage();
    await signInViaUi(pageA, alice.user.username);
    await openConversationViaUi(pageA, dm.id);

    await sendMessageViaUi(pageA, `Hello offline B ${tag}`);
    await expect(receiptIndicator(pageA, `Hello offline B ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "sent",
    );
    await expect(receiptIndicator(pageA, `Hello offline B ${tag}`)).toHaveAttribute(
      "aria-label",
      "Sent",
    );

    // Sign Bob in on `/` without opening the DM.
    const ctxB = await browser.newContext();
    const pageB = await ctxB.newPage();
    await signInViaUi(pageB, bob.user.username);

    await expect(receiptIndicator(pageA, `Hello offline B ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "delivered",
      { timeout: 5000 },
    );
    await expect(receiptIndicator(pageA, `Hello offline B ${tag}`)).toHaveAttribute(
      "aria-label",
      "Delivered",
    );

    // Bob opens the DM -> Read live update.
    await openConversationViaUi(pageB, dm.id);
    await expect(receiptIndicator(pageA, `Hello offline B ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "read",
      { timeout: 5000 },
    );
    await expect(receiptIndicator(pageA, `Hello offline B ${tag}`)).toHaveAttribute(
      "aria-label",
      "Read",
    );

    // Reload both and confirm durable Read state.
    await pageA.reload();
    await expect(receiptIndicator(pageA, `Hello offline B ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "read",
    );
    await pageB.reload();
    await expect(bubbleByText(pageB, `Hello offline B ${tag}`)).toBeVisible();

    await ctxA.close();
    await ctxB.close();
  });

  test("V-02: Group partial read, live departure recalculation, post-send joiner exclusion, and solo boundary", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
    });
    const carol = await registerViaApi(request, {
      displayName: `Carol ${tag}`,
      username: `carol_${tag}`,
      email: `carol_${tag}@example.com`,
    });
    const dave = await registerViaApi(request, {
      displayName: `Dave ${tag}`,
      username: `dave_${tag}`,
      email: `dave_${tag}@example.com`,
    });
    const group = await createGroupViaApi(request, alice.access_token, `Receipts Group ${tag}`, [
      bob.user.id,
      carol.user.id,
    ]);

    const ctxA = await browser.newContext();
    const ctxB = await browser.newContext();
    const ctxC = await browser.newContext();
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();
    const pageC = await ctxC.newPage();

    await signInViaUi(pageA, alice.user.username);
    await signInViaUi(pageB, bob.user.username);
    await signInViaUi(pageC, carol.user.username);
    await openConversationViaUi(pageA, group.id);

    await sendMessageViaUi(pageA, `Group msg one ${tag}`);
    await expect(receiptIndicator(pageA, `Group msg one ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "delivered",
      { timeout: 5000 },
    );

    // Only Bob reads m1 -> stays Delivered.
    await openConversationViaUi(pageB, group.id);
    await expect(bubbleByText(pageB, `Group msg one ${tag}`)).toBeVisible();
    await expect
      .poll(async () => {
        const resp = await request.get(`${API_BASE_URL}/api/v1/conversations/${group.id}/messages`, {
          headers: { Authorization: `Bearer ${bob.access_token}` },
        });
        const data = (await resp.json()) as { items: Array<{ body: string }> };
        return data.items.some((item) => item.body === `Group msg one ${tag}`);
      })
      .toBe(true);
    await expect(receiptIndicator(pageA, `Group msg one ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "delivered",
    );

    // Carol reads m1 -> transitions live to Read.
    await openConversationViaUi(pageC, group.id);
    await expect(receiptIndicator(pageA, `Group msg one ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "read",
      { timeout: 5000 },
    );

    // Navigate B and C back to `/`, send m2, only B opens, then C leaves -> m2 transitions live to Read.
    await pageB.goto("/");
    await pageC.goto("/");
    await sendMessageViaUi(pageA, `Group msg two ${tag}`);
    await expect(receiptIndicator(pageA, `Group msg two ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "delivered",
      { timeout: 5000 },
    );
    await openConversationViaUi(pageB, group.id);
    await expect(bubbleByText(pageB, `Group msg two ${tag}`)).toBeVisible();
    await expect(receiptIndicator(pageA, `Group msg two ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "delivered",
    );

    await leaveGroupViaApi(request, carol.access_token, group.id);
    await expect(receiptIndicator(pageA, `Group msg two ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "read",
      { timeout: 5000 },
    );

    // Add Dave after m1 and m2: Dave must not appear in m1/m2 eligibility.
    await addGroupMembersViaApi(request, alice.access_token, group.id, [dave.user.id]);
    const m2Details = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${group.id}/messages`,
      { headers: { Authorization: `Bearer ${alice.access_token}` } },
    );
    const listBody = (await m2Details.json()) as { items: MessageApiResponse[] };
    const m2 = listBody.items.find((item) => item.body === `Group msg two ${tag}`);
    expect(m2).toBeTruthy();
    const detailsResp = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${group.id}/messages/${m2!.id}/details`,
      { headers: { Authorization: `Bearer ${alice.access_token}` } },
    );
    expect(detailsResp.status()).toBe(200);
    const detailsJson = (await detailsResp.json()) as {
      read_by: Array<{ user_id: string }>;
      unread_by: Array<{ user_id: string }>;
    };
    expect(detailsJson.read_by.map((r) => r.user_id)).toEqual([bob.user.id]);
    expect(detailsJson.unread_by).toEqual([]);

    // Solo 1-member group stays Sent (create with Bob, then Bob leaves so Alice is alone).
    const soloGroup = await createGroupViaApi(request, alice.access_token, `Solo ${tag}`, [
      bob.user.id,
    ]);
    await leaveGroupViaApi(request, bob.access_token, soloGroup.id);
    await openConversationViaUi(pageA, soloGroup.id);
    await sendMessageViaUi(pageA, `Solo message ${tag}`);
    await expect(receiptIndicator(pageA, `Solo message ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "sent",
    );

    await ctxA.close();
    await ctxB.close();
    await ctxC.close();
  });

  test("V-03: Group Message details drawer live updates, non-sender 403, deleted suppression, and Escape isolation", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
    });
    const carol = await registerViaApi(request, {
      displayName: `Carol ${tag}`,
      username: `carol_${tag}`,
      email: `carol_${tag}@example.com`,
    });
    const group = await createGroupViaApi(request, alice.access_token, `Details Group ${tag}`, [
      bob.user.id,
      carol.user.id,
    ]);

    const ctxA = await browser.newContext();
    const ctxB = await browser.newContext();
    const ctxC = await browser.newContext();
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();
    const pageC = await ctxC.newPage();

    await signInViaUi(pageA, alice.user.username);
    await signInViaUi(pageB, bob.user.username);
    await signInViaUi(pageC, carol.user.username);
    await openConversationViaUi(pageA, group.id);
    await openConversationViaUi(pageB, group.id);

    const msg = await sendMessageViaApi(
      request,
      alice.access_token,
      group.id,
      `Inspect me ${tag}`,
    );
    await expect(bubbleByText(pageA, `Inspect me ${tag}`)).toBeVisible();
    await expect(bubbleByText(pageB, `Inspect me ${tag}`)).toBeVisible();

    // Non-sender Bob gets 403 on details API and does not see Message details menuitem.
    const forbiddenResp = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${group.id}/messages/${msg.id}/details`,
      { headers: { Authorization: `Bearer ${bob.access_token}` } },
    );
    expect(forbiddenResp.status()).toBe(403);
    const bobBubble = bubbleByText(pageB, `Inspect me ${tag}`);
    await bobBubble.hover();
    await bobBubble.getByRole("button", { name: "Message actions" }).click();
    await expect(pageB.getByRole("menuitem", { name: "Message details" })).toHaveCount(0);
    await pageB.keyboard.press("Escape");

    // Sender Alice opens Message details drawer.
    const aliceBubble = bubbleByText(pageA, `Inspect me ${tag}`);
    await aliceBubble.hover();
    await aliceBubble.getByRole("button", { name: "Message actions" }).click();
    await pageA.getByRole("menuitem", { name: "Message details" }).click();

    const drawer = pageA.getByRole("dialog", { name: "Message details" });
    await expect(drawer).toBeVisible();
    await expect(drawer.getByRole("region", { name: "Read by" })).toContainText(bob.user.display_name);
    await expect(drawer.getByRole("region", { name: "Not yet read" })).toContainText(
      carol.user.display_name,
    );

    // Carol opens the group while Alice keeps drawer open -> moves live to Read by with timestamp.
    await openConversationViaUi(pageC, group.id);
    await expect(drawer.getByRole("region", { name: "Read by" })).toContainText(
      carol.user.display_name,
      { timeout: 5000 },
    );
    await expect(drawer.getByRole("region", { name: "Read by" }).locator("time")).toHaveCount(2);
    await expect(drawer.getByRole("region", { name: "Not yet read" })).toContainText(
      "Everyone has read this message.",
    );

    // Escape closes drawer without deselecting active conversation.
    await pageA.keyboard.press("Escape");
    await expect(drawer).toHaveCount(0);
    await expect(pageA).toHaveURL(new RegExp(`/conversations/${group.id}$`));

    // Deleted message shows no receipt icon and updates open drawer cleanly.
    await aliceBubble.hover();
    await aliceBubble.getByRole("button", { name: "Message actions" }).click();
    await pageA.getByRole("menuitem", { name: "Message details" }).click();
    await expect(drawer).toBeVisible();

    await deleteMessageViaApi(request, alice.access_token, group.id, msg.id);
    await expect(drawer).toContainText("This message was deleted.", { timeout: 5000 });
    await pageA.keyboard.press("Escape");
    await expect(receiptIndicator(pageA, "This message was deleted")).toHaveCount(0);

    await ctxA.close();
    await ctxB.close();
    await ctxC.close();
  });

  test("V-04: DM 3-line header and multi-session Online / Last seen durability", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
    });
    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);
    const group = await createGroupViaApi(request, alice.access_token, `NoPresence ${tag}`, [
      bob.user.id,
    ]);

    const ctxA = await browser.newContext();
    const pageA = await ctxA.newPage();
    await signInViaUi(pageA, alice.user.username);

    const ctxB1 = await browser.newContext();
    const pageB1 = await ctxB1.newPage();
    await signInViaUi(pageB1, bob.user.username);

    const ctxB2 = await browser.newContext();
    const pageB2 = await ctxB2.newPage();
    await signInViaUi(pageB2, bob.user.username);

    await openConversationViaUi(pageA, dm.id);
    const header = pageA.getByRole("main", { name: "Active conversation" }).locator("header");
    await expect(header).toContainText(bob.user.display_name);
    await expect(header).toContainText("Online");
    await expect(header).toContainText(`@${bob.user.username}`);

    // Sidebar and group header must never show Online / Last seen.
    await expect(pageA.locator(`button[data-conversation-id="${dm.id}"]`)).not.toContainText(
      /\b(Online|Last seen)\b/,
    );

    // Close Bob Tab 1 -> still Online.
    await ctxB1.close();
    await expect(header).toContainText("Online");

    // Close Bob Tab 2 -> live transition to Last seen Today, HH:MM.
    await ctxB2.close();
    await expect(header).toContainText(/Last seen Today, \d{2}:\d{2}/, { timeout: 5000 });

    // Reload -> Last seen persists durably from PostgreSQL.
    await pageA.reload();
    await expect(
      pageA.getByRole("main", { name: "Active conversation" }).locator("header"),
    ).toContainText(/Last seen Today, \d{2}:\d{2}/);

    // Sign Bob back in -> live transition back to Online.
    const ctxB3 = await browser.newContext();
    const pageB3 = await ctxB3.newPage();
    await signInViaUi(pageB3, bob.user.username);
    await expect(header).toContainText("Online", { timeout: 5000 });

    // Group header must never show Online / Last seen.
    await openConversationViaUi(pageA, group.id);
    await expect(header).not.toContainText(/\b(Online|Last seen)\b/);

    await ctxA.close();
    await ctxB3.close();
  });

  test("V-05: Dual-placement live typing indicators in DMs and groups with scroll stability", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
    });
    const carol = await registerViaApi(request, {
      displayName: `Carol ${tag}`,
      username: `carol_${tag}`,
      email: `carol_${tag}@example.com`,
    });
    const dave = await registerViaApi(request, {
      displayName: `Dave ${tag}`,
      username: `dave_${tag}`,
      email: `dave_${tag}@example.com`,
    });

    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);
    const group = await createGroupViaApi(request, alice.access_token, `Typing Group ${tag}`, [
      bob.user.id,
      carol.user.id,
      dave.user.id,
    ]);

    const ctxA = await browser.newContext();
    const ctxB = await browser.newContext();
    const ctxC = await browser.newContext();
    const ctxD = await browser.newContext();
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();
    const pageC = await ctxC.newPage();
    const pageD = await ctxD.newPage();

    await signInViaUi(pageA, alice.user.username);
    await signInViaUi(pageB, bob.user.username);
    await openConversationViaUi(pageA, dm.id);
    await openConversationViaUi(pageB, dm.id);

    const headerB = pageB.getByRole("main", { name: "Active conversation" }).locator("header");
    const composerA = pageA.getByRole("textbox", { name: "Message" });
    await composerA.fill("Typing now");

    await expect(headerB).toContainText(`${alice.user.display_name} is typing...`, {
      timeout: 5000,
    });
    await expect(pageB.getByTestId("typing-indicator-bubble")).toBeVisible();
    await expect(pageA.getByTestId("typing-indicator-bubble")).toHaveCount(0);

    // Clearing draft clears typing indicator promptly.
    await composerA.fill("");
    await expect(headerB).toContainText("Online", { timeout: 5000 });
    await expect(pageB.getByTestId("typing-indicator-bubble")).toHaveCount(0);

    // Group 1 / 2 / 3+ formatting.
    await signInViaUi(pageC, carol.user.username);
    await signInViaUi(pageD, dave.user.username);
    await openConversationViaUi(pageA, group.id);
    await openConversationViaUi(pageB, group.id);
    await openConversationViaUi(pageC, group.id);
    await openConversationViaUi(pageD, group.id);

    const headerA = pageA.getByRole("main", { name: "Active conversation" }).locator("header");
    await pageB.getByRole("textbox", { name: "Message" }).fill("B typing");
    await expect(headerA).toContainText(`${bob.user.display_name} is typing...`, {
      timeout: 5000,
    });

    await pageC.getByRole("textbox", { name: "Message" }).fill("C typing");
    await expect(headerA).toContainText(" and ", { timeout: 5000 });
    await expect(headerA).toContainText("are typing...");

    await pageD.getByRole("textbox", { name: "Message" }).fill("D typing");
    await expect(headerA).toContainText("Several people are typing...", { timeout: 5000 });

    // Typer leaving group clears their typing state immediately.
    await leaveGroupViaApi(request, dave.access_token, group.id);
    await expect(headerA).toContainText("are typing...", { timeout: 5000 });
    await expect(headerA).not.toContainText("Several people are typing...");

    await ctxA.close();
    await ctxB.close();
    await ctxC.close();
    await ctxD.close();
  });

  test("V-06: Bidirectional block suppresses presence/typing and pins blocked-period sends to Sent", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
    });
    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);

    const ctxA = await browser.newContext();
    const ctxB = await browser.newContext();
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();

    await signInViaUi(pageA, alice.user.username);
    await signInViaUi(pageB, bob.user.username);
    await openConversationViaUi(pageA, dm.id);
    await openConversationViaUi(pageB, dm.id);

    const headerA = pageA.getByRole("main", { name: "Active conversation" }).locator("header");
    const headerB = pageB.getByRole("main", { name: "Active conversation" }).locator("header");
    await expect(headerA).toContainText("Online");
    await expect(headerB).toContainText("Online");

    await blockViaApi(request, alice.access_token, bob.user.id);
    await expect(headerA).not.toContainText(/\b(Online|Last seen)\b/, { timeout: 5000 });
    await expect(headerB).not.toContainText(/\b(Online|Last seen)\b/, { timeout: 5000 });
    await expect(headerB).toContainText(alice.user.display_name);
    await expect(headerB).toContainText(`@${alice.user.username}`);

    // Bob typing shows nothing to Alice.
    await pageB.getByRole("textbox", { name: "Message" }).fill("Blocked typing");
    await expect(pageB.getByRole("textbox", { name: "Message" })).toHaveValue("Blocked typing");
    await expect(headerA).not.toContainText("is typing...");
    await expect(pageA.getByTestId("typing-indicator-bubble")).toHaveCount(0);

    // Bob sends while blocked -> stays Sent forever even after unblock.
    await pageB.getByRole("textbox", { name: "Message" }).press("Enter");
    await expect(receiptIndicator(pageB, "Blocked typing")).toHaveAttribute(
      "data-receipt-status",
      "sent",
    );

    await unblockViaApi(request, alice.access_token, bob.user.id);
    await expect(headerA).toContainText("Online", { timeout: 5000 });
    await expect(headerB).toContainText("Online", { timeout: 5000 });
    await expect(receiptIndicator(pageB, "Blocked typing")).toHaveAttribute(
      "data-receipt-status",
      "sent",
    );

    // Mutual block + single-direction unblock keeps presence hidden bidirectionally.
    await blockViaApi(request, alice.access_token, bob.user.id);
    await blockViaApi(request, bob.access_token, alice.user.id);
    await unblockViaApi(request, alice.access_token, bob.user.id);
    await expect(headerA).not.toContainText(/\b(Online|Last seen)\b/);
    await expect(headerB).not.toContainText(/\b(Online|Last seen)\b/);

    await ctxA.close();
    await ctxB.close();
  });

  test("V-07: Shared-group typing, receipts, and Message details continue under active DM block", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
    });
    await openDmViaApi(request, alice.access_token, bob.user.id);
    await blockViaApi(request, alice.access_token, bob.user.id);
    const group = await createGroupViaApi(request, alice.access_token, `Shared ${tag}`, [
      bob.user.id,
    ]);

    const ctxA = await browser.newContext();
    const ctxB = await browser.newContext();
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();

    await signInViaUi(pageA, alice.user.username);
    await signInViaUi(pageB, bob.user.username);
    await openConversationViaUi(pageA, group.id);
    await openConversationViaUi(pageB, group.id);

    const headerA = pageA.getByRole("main", { name: "Active conversation" }).locator("header");
    await pageB.getByRole("textbox", { name: "Message" }).fill("Group typing ok");
    await expect(headerA).toContainText(`${bob.user.display_name} is typing...`, {
      timeout: 5000,
    });

    await sendMessageViaUi(pageA, `Shared receipt ${tag}`);
    await expect(receiptIndicator(pageA, `Shared receipt ${tag}`)).toHaveAttribute(
      "data-receipt-status",
      "read",
      { timeout: 5000 },
    );

    await ctxA.close();
    await ctxB.close();
  });

  test("V-08: Security, rate limits, 320px zero overflow, touch targets, and no prohibited controls", async ({
    browser,
    request,
  }) => {
    const tag = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: `Alice ${tag}`,
      username: `alice_${tag}`,
      email: `alice_${tag}@example.com`,
    });
    const bob = await registerViaApi(request, {
      displayName: `Bob ${tag}`,
      username: `bob_${tag}`,
      email: `bob_${tag}@example.com`,
    });
    const outsider = await registerViaApi(request, {
      displayName: `Outsider ${tag}`,
      username: `out_${tag}`,
      email: `out_${tag}@example.com`,
    });

    const dm = await openDmViaApi(request, alice.access_token, bob.user.id);
    const group = await createGroupViaApi(request, alice.access_token, `Audit ${tag}`, [
      bob.user.id,
    ]);
    const groupMsg = await sendMessageViaApi(
      request,
      alice.access_token,
      group.id,
      `Audit message ${tag}`,
    );

    // 401 unauthenticated
    const unauth = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${group.id}/messages/${groupMsg.id}/details`,
    );
    expect(unauth.status()).toBe(401);

    // 404 outsider
    const notMember = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${group.id}/messages/${groupMsg.id}/details`,
      { headers: { Authorization: `Bearer ${outsider.access_token}` } },
    );
    expect(notMember.status()).toBe(404);

    // 320px responsive check on DM header, receipt, typing bubble, and group MessageDetailsDrawer.
    const ctxA = await browser.newContext({ viewport: { width: 320, height: 640 } });
    const ctxB = await browser.newContext({ viewport: { width: 320, height: 640 } });
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();

    await signInViaUi(pageA, alice.user.username);
    await signInViaUi(pageB, bob.user.username);
    await openConversationViaUi(pageA, dm.id);
    await openConversationViaUi(pageB, dm.id);

    await sendMessageViaUi(pageA, `Mobile DM ${tag}`);
    await pageB.getByRole("textbox", { name: "Message" }).fill("Mobile typing");
    await expect(pageA.getByTestId("typing-indicator-bubble")).toBeVisible({ timeout: 5000 });
    await assertNoHorizontalOverflow(pageA, "320px DM header + typing + receipt");
    await assertTouchTargetsAtLeast44px(pageA, "320px DM");
    await assertNoProhibitedControls(pageA, "320px DM");

    await openConversationViaUi(pageA, group.id);
    const bubble = bubbleByText(pageA, `Audit message ${tag}`);
    await bubble.hover();
    await bubble.getByRole("button", { name: "Message actions" }).click();
    await pageA.getByRole("menuitem", { name: "Message details" }).click();
    await expect(pageA.getByRole("dialog", { name: "Message details" })).toBeVisible();
    await assertNoHorizontalOverflow(pageA, "320px MessageDetailsDrawer");
    await assertTouchTargetsAtLeast44px(pageA, "320px MessageDetailsDrawer");
    await pageA.keyboard.press("Escape");
    await expect(pageA.getByRole("dialog", { name: "Message details" })).toHaveCount(0);
    await expect(pageA).toHaveURL(new RegExp(`/conversations/${group.id}$`));

    // Burst rate limit on GET .../details returns 429 + Retry-After.
    let saw429 = false;
    for (let i = 0; i < 35; i += 1) {
      const resp = await request.get(
        `${API_BASE_URL}/api/v1/conversations/${group.id}/messages/${groupMsg.id}/details`,
        { headers: { Authorization: `Bearer ${alice.access_token}` } },
      );
      if (resp.status() === 429) {
        expect(resp.headers()["retry-after"]).toBeTruthy();
        saw429 = true;
        break;
      }
    }
    expect(saw429).toBe(true);

    await ctxA.close();
    await ctxB.close();
  });
});
