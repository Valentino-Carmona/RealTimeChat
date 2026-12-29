import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const SPANISH_COPY_PATTERN =
  /\b(iniciar sesión|registrarse|crear cuenta|contraseña|olvidaste|cerrar sesión|configuración|correo electrónico|guardar cambios|volver|error de validación|usuario o correo|conversaciones|buscar|nuevo grupo|atrás)\b/i;

const RATE_LIMIT_MESSAGE = "Too many attempts. Please wait a moment and try again.";
const UNAVAILABLE_NOTICE_TEXT = "That conversation is not available.";
const MEDIA_REJECTED_TEXT = "Only text messages are supported.";
const MAX_LENGTH_WARNING = "Maximum 2,000 characters reached.";
const EMPTY_DM_PROMPT = "No messages yet. Say hello to start the conversation.";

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
  return `dm${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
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

async function dispatchPasteEvent(
  page: Page,
  selector: string,
  payload: { text?: string; files?: ReadonlyArray<{ name: string; type: string; content: string }> },
): Promise<boolean> {
  return page.evaluate(
    ({ targetSelector, data }) => {
      const target = document.querySelector(targetSelector);
      if (!target) {
        throw new Error(`Target not found: ${targetSelector}`);
      }
      const dt = new DataTransfer();
      if (data.text) {
        dt.setData("text/plain", data.text);
      }
      if (data.files) {
        for (const f of data.files) {
          dt.items.add(new File([f.content], f.name, { type: f.type }));
        }
      }
      const event = new ClipboardEvent("paste", {
        bubbles: true,
        cancelable: true,
        clipboardData: dt,
      });
      return target.dispatchEvent(event);
    },
    { targetSelector: selector, data: payload },
  );
}

async function dispatchDropEvent(
  page: Page,
  selector: string,
  files: ReadonlyArray<{ name: string; type: string; content: string }>,
): Promise<{ dragOverNotCancelled: boolean; dropNotCancelled: boolean }> {
  return page.evaluate(
    ({ targetSelector, fileList }) => {
      const target = document.querySelector(targetSelector);
      if (!target) {
        throw new Error(`Target not found: ${targetSelector}`);
      }
      const dt = new DataTransfer();
      for (const f of fileList) {
        dt.items.add(new File([f.content], f.name, { type: f.type }));
      }
      const dragOver = new DragEvent("dragover", {
        bubbles: true,
        cancelable: true,
        dataTransfer: dt,
      });
      const drop = new DragEvent("drop", {
        bubbles: true,
        cancelable: true,
        dataTransfer: dt,
      });
      return {
        dragOverNotCancelled: target.dispatchEvent(dragOver),
        dropNotCancelled: target.dispatchEvent(drop),
      };
    },
    { targetSelector: selector, fileList: files },
  );
}

test.describe("Direct messages and text core E2E journeys (V-01..V-09)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: searches open user directory with casing preservation, literal escaping, empty guard, and self-exclusion", async ({
    page,
    request,
  }) => {
    const tag = uniqueSuffix();
    const password = "Str0ng!Pass1";

    const selfUser = await registerViaApi(request, {
      displayName: `Self_${tag}`,
      username: `self_${tag}`,
      email: `self_${tag}@example.com`,
      password,
    });
    await registerViaApi(request, {
      displayName: `Mar${tag} Diaz`,
      username: `marco_${tag}`,
      email: `marco_${tag}@example.com`,
      password,
    });
    await registerViaApi(request, {
      displayName: `Mar${tag}ia Lopez`,
      username: `mlopez_${tag}`,
      email: `mlopez_${tag}@example.com`,
      password,
    });
    await registerViaApi(request, {
      displayName: `Sofia ${tag}`,
      username: `Sofia_${tag}`,
      email: `sofia_${tag}@example.com`,
      password,
    });

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, selfUser.user.username, password);

    const searchInput = page.getByRole("searchbox", { name: "Search conversations and users" });
    const resultsRegion = page.locator('[aria-label="Search results"]');

    // Partial match returns both Marco and Maria with zero friend-request buttons.
    await searchInput.fill(`mar${tag}`);
    await expect(resultsRegion.getByText(`Mar${tag} Diaz`)).toBeVisible();
    await expect(resultsRegion.getByText(`Mar${tag}ia Lopez`)).toBeVisible();
    await expect(resultsRegion.getByRole("button", { name: /add friend|request/i })).toHaveCount(0);

    // Case-insensitive username & leading @ preserve original casing Sofia_<tag>.
    await searchInput.fill(`sofia_${tag}`.toLowerCase());
    await expect(resultsRegion.getByText(`@Sofia_${tag}`)).toBeVisible();

    await searchInput.fill(`@sofia_${tag}`.toLowerCase());
    await expect(resultsRegion.getByText(`@Sofia_${tag}`)).toBeVisible();

    // Literal underscore matches Sofia_<tag> without dumping unrelated space-only names.
    await searchInput.fill(`_${tag}`);
    await expect(resultsRegion.getByText(`@Sofia_${tag}`)).toBeVisible();
    await expect(resultsRegion.getByText(`@${selfUser.user.username}`)).toHaveCount(0);

    // Empty / whitespace / lone @ do not show results or dump all users.
    for (const blankQuery of ["", "   ", "@"]) {
      await searchInput.fill(blankQuery);
      await expect(resultsRegion).toHaveCount(0);
    }

    // Unmatched query and self-only query show "No conversations or people matched your search."
    await searchInput.fill(`no_such_user_${tag}`);
    await expect(resultsRegion.getByRole("status").filter({ hasText: "No conversations or people matched your search." })).toBeVisible();

    await searchInput.fill(selfUser.user.username);
    await expect(resultsRegion.getByRole("status").filter({ hasText: "No conversations or people matched your search." })).toBeVisible();
  });

  test("V-02: enforces unique 1-on-1 DMs, pre-first-message visibility, concurrency safety, self-chat rejection, and 404 isolation", async ({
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
    const charlie = await registerViaApi(request, {
      displayName: `Charlie ${tag}`,
      username: `charlie_${tag}`,
      email: `charlie_${tag}@example.com`,
      password,
    });

    // Self-chat rejected with 400 self_chat_not_allowed.
    const selfChatResp = await request.post(`${API_BASE_URL}/api/v1/conversations/dm`, {
      headers: { Authorization: `Bearer ${alice.access_token}` },
      data: { recipient_id: alice.user.id },
    });
    expect(selfChatResp.status()).toBe(400);
    expect((await selfChatResp.json()).error.code).toBe("self_chat_not_allowed");

    // Alice opens DM with Bob via directory UI.
    const contextA = await browser.newContext();
    const pageA = await contextA.newPage();
    await pageA.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(pageA, alice.user.username, password);

    const searchInput = pageA.getByRole("searchbox", { name: "Search conversations and users" });
    await searchInput.fill(bob.user.username);
    await pageA.locator('[aria-label="Search results"]').getByRole("button").first().click();

    await expect(pageA).toHaveURL(/\/conversations\/[0-9a-f-]+$/);
    const dmId = pageA.url().split("/conversations/")[1]!;
    await expect(searchInput).toHaveValue("");
    await expect(pageA.getByText(EMPTY_DM_PROMPT)).toBeVisible();
    await expect(pageA.locator(`button[data-conversation-id="${dmId}"]`)).toBeVisible();

    // Bob does NOT see the 0-message DM yet.
    const bobListResp = await request.get(`${API_BASE_URL}/api/v1/conversations`, {
      headers: { Authorization: `Bearer ${bob.access_token}` },
    });
    expect(bobListResp.status()).toBe(200);
    expect((await bobListResp.json()).items).toHaveLength(0);

    // Non-participant Charlie receives neutral 404.
    const charlieGetResp = await request.get(`${API_BASE_URL}/api/v1/conversations/${dmId}`, {
      headers: { Authorization: `Bearer ${charlie.access_token}` },
    });
    expect(charlieGetResp.status()).toBe(404);
    expect((await charlieGetResp.json()).error.code).toBe("conversation_unavailable");

    // Alice sends first message -> Bob now sees the DM.
    const composer = pageA.getByRole("textbox", { name: "Message" });
    await composer.fill("Hello Bob!");
    await composer.press("Enter");
    await expect(pageA.getByRole("log", { name: "Messages" }).getByText("Hello Bob!")).toBeVisible();

    const bobListAfter = await request.get(`${API_BASE_URL}/api/v1/conversations`, {
      headers: { Authorization: `Bearer ${bob.access_token}` },
    });
    expect(bobListAfter.status()).toBe(200);
    const bobItems = (await bobListAfter.json()).items as Array<{ id: string }>;
    expect(bobItems.map((i) => i.id)).toEqual([dmId]);

    // Concurrent A->B and B->A DM opens yield strictly 1 identical DM row.
    const [respA, respB] = await Promise.all([
      request.post(`${API_BASE_URL}/api/v1/conversations/dm`, {
        headers: { Authorization: `Bearer ${alice.access_token}` },
        data: { recipient_id: bob.user.id },
      }),
      request.post(`${API_BASE_URL}/api/v1/conversations/dm`, {
        headers: { Authorization: `Bearer ${bob.access_token}` },
        data: { recipient_id: alice.user.id },
      }),
    ]);
    expect(respA.status()).toBe(200);
    expect(respB.status()).toBe(200);
    expect((await respA.json()).conversation.id).toBe(dmId);
    expect((await respB.json()).conversation.id).toBe(dmId);

    // Reopening via directory after reload shows intact message and 0 duplicates.
    await pageA.reload();
    await expect(pageA.getByRole("log", { name: "Messages" }).getByText("Hello Bob!")).toBeVisible();
    await expect(pageA.locator(`button[data-conversation-id="${dmId}"]`)).toHaveCount(1);

    // Charlie navigating directly to Alice/Bob DM redirects to / with neutral notice.
    const contextC = await browser.newContext();
    const pageC = await contextC.newPage();
    await signInViaUi(pageC, charlie.user.username, password);
    await pageC.goto(`/conversations/${dmId}`);
    await expect(pageC).toHaveURL(/\/$/);
    await expect(pageC.getByRole("status").filter({ hasText: UNAVAILABLE_NOTICE_TEXT })).toBeVisible();

    await contextA.close();
    await contextC.close();
  });

  test("V-03: sends plain text with emojis, multi-line Shift+Enter, 2000-code-point cap, paste truncation, and in-session drafts", async ({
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

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);

    await page.locator(`button[data-conversation-id="${dmBob.conversation.id}"]`).click();
    const composer = page.getByRole("textbox", { name: "Message" });
    const sendButton = page.getByRole("button", { name: "Send" });

    // Blank / whitespace sends are blocked.
    await expect(sendButton).toBeDisabled();
    await composer.fill("   \n  ");
    await expect(sendButton).toBeDisabled();

    // Multi-line message with emoji and literal formatting symbols.
    await composer.fill("Line 1 *hello* # title 👋");
    await composer.press("Shift+Enter");
    await composer.type("Line 2 _plain_");
    await sendButton.click();

    await expect(page.getByText("Line 1 *hello* # title 👋\nLine 2 _plain_")).toBeVisible();
    await expect(composer).toHaveValue("");

    // Counter thresholds at 1,800, 1,950, and 2,000 + paste truncation.
    await composer.fill("a".repeat(1800));
    await expect(page.getByText("1,800 / 2,000")).toBeVisible();

    await composer.fill("a".repeat(1950));
    await expect(page.getByText("1,950 / 2,000")).toBeVisible();

    await composer.fill("");
    await dispatchPasteEvent(page, 'textarea[aria-label="Message"]', {
      text: "b".repeat(2050),
    });
    await expect(page.getByText("2,000 / 2,000")).toBeVisible();
    await expect(page.getByText(MAX_LENGTH_WARNING)).toBeVisible();
    expect((await composer.inputValue()).length).toBe(2000);

    // Server rejects > 2,000 code points with 422.
    const tooLongResp = await request.post(
      `${API_BASE_URL}/api/v1/conversations/${dmBob.conversation.id}/messages`,
      {
        headers: { Authorization: `Bearer ${alice.access_token}` },
        data: { body: "c".repeat(2001) },
      },
    );
    expect(tooLongResp.status()).toBe(422);

    // Draft survives switching conversations and clears on reload.
    await composer.fill("Unsent draft for Bob");
    await page.locator(`button[data-conversation-id="${dmCarol.conversation.id}"]`).click();
    await expect(composer).toHaveValue("");
    await page.locator(`button[data-conversation-id="${dmBob.conversation.id}"]`).click();
    await expect(composer).toHaveValue("Unsent draft for Bob");

    await page.reload();
    await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue("");
  });

  test("V-04: linkifies only explicit http/https URLs safely with zero previews or embeds", async ({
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

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);
    await page.locator(`button[data-conversation-id="${dm.conversation.id}"]`).click();

    const composer = page.getByRole("textbox", { name: "Message" });
    await composer.fill(
      "Check https://example.com. Also (https://en.wikipedia.org/wiki/Foo_(bar)), www.example.com, javascript:alert(1), and https://cdn.example.com/photo.png",
    );
    await composer.press("Enter");

    const log = page.getByRole("log", { name: "Messages" });
    await expect(log.locator('a[href="https://example.com"]')).toHaveAttribute("target", "_blank");
    await expect(log.locator('a[href="https://example.com"]')).toHaveAttribute(
      "rel",
      "noopener noreferrer",
    );
    await expect(
      log.locator('a[href="https://en.wikipedia.org/wiki/Foo_(bar)"]'),
    ).toBeVisible();
    await expect(log.locator('a[href^="javascript:"]')).toHaveCount(0);
    await expect(log.locator('a[href*="www.example.com"]')).toHaveCount(0);
    await expect(log.locator("img, video, iframe")).toHaveCount(0);
  });

  test("V-05: renders multi-day WhatsApp DM anatomy, 24-hour tooltip/popover, and Escape isolation", async ({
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

    const now = new Date();
    const olderDate = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 5, 12, 0, 0, 0);
    const yesterdayDate = new Date(
      now.getFullYear(),
      now.getMonth(),
      now.getDate() - 1,
      12,
      0,
      0,
      0,
    );
    const todayFirstDate = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 12, 0, 0, 0);
    const todaySecondDate = new Date(
      now.getFullYear(),
      now.getMonth(),
      now.getDate(),
      12,
      1,
      0,
      0,
    );
    const expectedOlderLabel = new Intl.DateTimeFormat("en-GB", {
      day: "numeric",
      month: "long",
      year: "numeric",
    }).format(olderDate);

    await seedMessagesViaApi(request, dm.conversation.id, [
      {
        sender_id: bob.user.id,
        body: "Old message from earlier date",
        created_at: olderDate.toISOString(),
      },
      {
        sender_id: alice.user.id,
        body: "Yesterday reply",
        created_at: yesterdayDate.toISOString(),
      },
      {
        sender_id: bob.user.id,
        body: "Today first",
        created_at: todayFirstDate.toISOString(),
      },
      {
        sender_id: alice.user.id,
        body: "Today second",
        created_at: todaySecondDate.toISOString(),
      },
    ]);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);
    await page.locator(`button[data-conversation-id="${dm.conversation.id}"]`).click();

    await expect(page.getByText(expectedOlderLabel)).toBeVisible();
    await expect(page.getByText("Yesterday", { exact: true })).toBeVisible();
    await expect(page.getByText("Today", { exact: true })).toBeVisible();

    const ownBubble = page.locator('[data-alignment="right"]').filter({ hasText: "Today second" });
    const otherBubble = page.locator('[data-alignment="left"]').filter({ hasText: "Today first" });
    await expect(ownBubble).toBeVisible();
    await expect(otherBubble).toBeVisible();
    // Sender name omitted inside DMs for both own and partner bubbles.
    await expect(otherBubble.getByText(`Bob ${tag}`)).toHaveCount(0);
    await expect(ownBubble.getByText(`Alice ${tag}`)).toHaveCount(0);

    // Click time button to open detail popover, Escape closes popover without deselecting DM.
    const timeButton = ownBubble.getByRole("button", { name: /Message details, sent/ });
    await timeButton.click();
    await expect(timeButton).toHaveAttribute("aria-expanded", "true");
    await page.keyboard.press("Escape");
    await expect(timeButton).toHaveAttribute("aria-expanded", "false");
    await expect(page).toHaveURL(new RegExp(`/conversations/${dm.conversation.id}$`));
  });

  test("V-06: rejects pasted, mixed, dropped, and multi-file media cleanly with zero prohibited controls", async ({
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

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);
    await page.locator(`button[data-conversation-id="${dm.conversation.id}"]`).click();

    const composer = page.getByRole("textbox", { name: "Message" });
    await composer.fill("Keep this draft");

    // Image-only paste rejected.
    const imagePasteResult = await dispatchPasteEvent(page, 'textarea[aria-label="Message"]', {
      files: [{ name: "cat.png", type: "image/png", content: "fake-png" }],
    });
    expect(imagePasteResult).toBe(false);
    await expect(page.getByRole("status").filter({ hasText: MEDIA_REJECTED_TEXT })).toBeVisible();
    await expect(composer).toHaveValue("Keep this draft");

    // Mixed text + image paste rejected atomically (existing draft unchanged).
    const mixedPasteResult = await dispatchPasteEvent(page, 'textarea[aria-label="Message"]', {
      text: "Extra text",
      files: [{ name: "doc.pdf", type: "application/pdf", content: "fake-pdf" }],
    });
    expect(mixedPasteResult).toBe(false);
    await expect(composer).toHaveValue("Keep this draft");

    // Dismiss notice and test drag/drop onto feed panel with multiple files.
    await page.getByRole("button", { name: "Dismiss notice" }).click();
    const dropResult = await dispatchDropEvent(page, 'main[aria-label="Active conversation"]', [
      { name: "a.png", type: "image/png", content: "a" },
      { name: "b.txt", type: "text/plain", content: "b" },
    ]);
    expect(dropResult.dragOverNotCancelled).toBe(false);
    expect(dropResult.dropNotCancelled).toBe(false);
    await expect(page.getByRole("status").filter({ hasText: MEDIA_REJECTED_TEXT })).toHaveCount(1);
    await expect(page).toHaveURL(new RegExp(`/conversations/${dm.conversation.id}$`));

    // Zero prohibited controls anywhere in the shell or active DM panel.
    await expect(page.locator('input[type="file"]')).toHaveCount(0);
    // "New group" is intentionally present since 008 US-15; keep media controls prohibited.
    for (const label of ["Attach", "Record voice"]) {
      await expect(page.getByRole("button", { name: label, exact: true })).toHaveCount(0);
    }
  });

  test("V-07: paginates 120 seeded messages cleanly and propagates display_name updates", async ({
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

    const baseTime = new Date("2026-12-20T10:00:00Z").getTime();
    const seeded = Array.from({ length: 120 }, (_, i) => ({
      sender_id: i % 2 === 0 ? alice.user.id : bob.user.id,
      body: `Message #${i + 1}`,
      created_at: new Date(baseTime + i * 60_000).toISOString(),
    }));
    await seedMessagesViaApi(request, dm.conversation.id, seeded);

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);
    await page.locator(`button[data-conversation-id="${dm.conversation.id}"]`).click();

    await expect(page.getByText("Message #120")).toBeVisible();
    await expect(page.getByText("Message #71")).toBeVisible();
    await expect(page.getByText("Message #70")).toHaveCount(0);

    const loadOlderButton = page.getByRole("button", { name: "Load older messages" });
    await expect(loadOlderButton).toBeVisible();
    await loadOlderButton.click();

    await expect(page.getByText("Message #21")).toBeVisible();
    await expect(page.getByText("Message #70")).toBeVisible();

    // Update display_name in Settings and verify propagation in sidebar header.
    await page.getByRole("link", { name: "Account settings" }).click();
    await expect(page).toHaveURL(/\/settings$/);
    const updatedName = `Alice Updated ${tag}`;
    await page.getByLabel("Display name").fill(updatedName);
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Display name updated." })).toBeVisible();
    await page.getByRole("link", { name: "Back to app" }).click();
    await expect(page.locator("header p").first()).toHaveText(updatedName);
  });

  test("V-08: keeps responsive layout, Escape guards, focus handling, and draft state across desktop/mobile resize", async ({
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

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);
    await page.locator(`button[data-conversation-id="${dm.conversation.id}"]`).click();

    const searchInput = page.getByRole("searchbox", { name: "Search conversations and users" });
    const composer = page.getByRole("textbox", { name: "Message" });
    await composer.fill("Resize draft stays here");

    // Escape inside composer or search input never deselects active DM.
    await composer.focus();
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL(new RegExp(`/conversations/${dm.conversation.id}$`));

    await searchInput.focus();
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL(new RegExp(`/conversations/${dm.conversation.id}$`));

    // Resize desktop -> mobile -> 320px preserves open DM and unsent draft with zero overflow.
    for (const viewport of [
      { width: 390, height: 844 },
      { width: 320, height: 640 },
    ]) {
      await page.setViewportSize(viewport);
      await expect(page).toHaveURL(new RegExp(`/conversations/${dm.conversation.id}$`));
      await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue(
        "Resize draft stays here",
      );
      await assertNoHorizontalOverflow(page, `${viewport.width}x${viewport.height} active dm`);
      const bodyText = await page.locator("body").innerText();
      expect(bodyText).not.toMatch(SPANISH_COPY_PATTERN);
    }

    await page.getByRole("button", { name: "Back" }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.locator(`button[data-conversation-id="${dm.conversation.id}"]`)).toBeFocused();
  });

  test("V-09: enforces directory search and message send rate limits while preserving unsent draft", async ({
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

    // Exhaust directory search rule (30 / 60s).
    let lastSearchStatus = 200;
    for (let i = 0; i < 31; i += 1) {
      const resp = await request.get(`${API_BASE_URL}/api/v1/users/search?q=a`, {
        headers: { Authorization: `Bearer ${alice.access_token}` },
      });
      lastSearchStatus = resp.status();
      if (lastSearchStatus === 429) {
        expect(resp.headers()["retry-after"]).toBeTruthy();
        expect((await resp.json()).error.message).toBe(RATE_LIMIT_MESSAGE);
        break;
      }
    }
    expect(lastSearchStatus).toBe(429);

    // Exhaust message send rule (20 / 10s), then attempt UI send verifying draft preservation.
    for (let i = 0; i < 20; i += 1) {
      const resp = await request.post(
        `${API_BASE_URL}/api/v1/conversations/${dm.conversation.id}/messages`,
        {
          headers: { Authorization: `Bearer ${alice.access_token}` },
          data: { body: `Burst ${i + 1}` },
        },
      );
      expect(resp.status()).toBe(201);
    }

    await page.setViewportSize({ width: 1280, height: 720 });
    await signInViaUi(page, alice.user.username, password);
    await page.locator(`button[data-conversation-id="${dm.conversation.id}"]`).click();

    const composer = page.getByRole("textbox", { name: "Message" });
    await composer.fill("Draft preserved during 429");
    await page.getByRole("button", { name: "Send" }).click();

    await expect(page.getByRole("alert").filter({ hasText: RATE_LIMIT_MESSAGE })).toBeVisible();
    await expect(composer).toHaveValue("Draft preserved during 429");
    await expect(page.getByRole("log", { name: "Messages" }).getByText("Draft preserved during 429")).toHaveCount(0);

    await resetTestSeams(request);
  });
});
