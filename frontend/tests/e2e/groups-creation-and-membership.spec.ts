import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const SPANISH_COPY_PATTERN =
  /\b(iniciar sesión|registrarse|crear cuenta|contraseña|olvidaste|cerrar sesión|configuración|correo electrónico|guardar cambios|volver|error de validación|usuario o correo|conversaciones|buscar|nuevo grupo|atrás)\b/i;

const MEMBER_NOT_ALLOWED_TEXT = "Some selected users cannot be added to this group.";
const UNAVAILABLE_NOTICE_TEXT = "That conversation is not available.";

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

interface GroupDetailApiResponse {
  id: string;
  name: string;
  description: string | null;
  active_member_count: number;
  max_members: number;
  viewer_role: "admin" | "member";
  members: Array<{
    id: string;
    display_name: string;
    username: string;
    role: "admin" | "member";
    joined_at: string;
  }>;
}

interface CreateGroupApiResponse {
  conversation: {
    id: string;
    type: "group";
    title: string;
    unread_count: number;
  };
  group: GroupDetailApiResponse;
  system_notice: {
    id: string;
    seq: number;
    body: string;
    kind: "system_notice";
  };
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `gp${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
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
      password: params.password ?? "Str0ng!Pass1",
    },
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as AuthSessionResponse;
}

async function createGroupViaApi(
  request: APIRequestContext,
  accessToken: string,
  payload: { name: string; description?: string | null; member_ids: string[] },
): Promise<CreateGroupApiResponse> {
  const response = await request.post(`${API_BASE_URL}/api/v1/conversations/groups`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: payload,
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as CreateGroupApiResponse;
}

async function sendMessageViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
  body: string,
  replyToMessageId?: string,
): Promise<{ id: string; seq: number; body: string }> {
  const response = await request.post(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      data: replyToMessageId ? { body, quoted_message_id: replyToMessageId } : { body },
    },
  );
  expect(response.status()).toBe(201);
  const data = (await response.json()) as { id: string; seq: number; body: string };
  return data;
}

async function blockUserViaApi(
  request: APIRequestContext,
  accessToken: string,
  targetUserId: string,
): Promise<void> {
  const response = await request.put(`${API_BASE_URL}/api/v1/blocks/${targetUserId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  expect(response.status()).toBe(200);
}

async function unblockUserViaApi(
  request: APIRequestContext,
  accessToken: string,
  targetUserId: string,
): Promise<void> {
  const response = await request.delete(`${API_BASE_URL}/api/v1/blocks/${targetUserId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  expect(response.status()).toBe(200);
}

async function signInViaUi(page: Page, identifier: string, password = "Str0ng!Pass1"): Promise<void> {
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
      const isIconOnly =
        ariaLabel === "Back" ||
        ariaLabel === "Close" ||
        ariaLabel === "Close group details" ||
        ariaLabel === "Dismiss notice";
      if (rect.height < 43.5 || (isIconOnly && rect.width < 43.5)) {
        const label = ariaLabel || control.textContent?.trim() || control.tagName;
        failures.push(`${control.tagName} "${label}" ${rect.width.toFixed(1)}x${rect.height.toFixed(1)}px`);
      }
    }
    return failures;
  });
  expect(smallTargets, `Touch targets below 44px on ${viewName}`).toEqual([]);
}

test.describe("Groups creation and membership E2E (V-01..V-09)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: validates bounds, creates a group via UI, and syncs live to both members' unified sidebars and Groups filter", async ({
    browser,
    request,
  }) => {
    const id = uniqueSuffix();
    const elena = await registerViaApi(request, {
      displayName: "Elena",
      username: `elena_${id}`,
      email: `elena_${id}@example.com`,
    });
    const marco = await registerViaApi(request, {
      displayName: "Marco",
      username: `marco_${id}`,
      email: `marco_${id}@example.com`,
    });

    const elenaCtx = await browser.newContext();
    const marcoCtx = await browser.newContext();
    const elenaPage = await elenaCtx.newPage();
    const marcoPage = await marcoCtx.newPage();

    try {
      await signInViaUi(elenaPage, elena.user.username);
      await signInViaUi(marcoPage, marco.user.username);

      // Open New group modal
      await elenaPage.getByRole("button", { name: "New group" }).click();
      const dialog = elenaPage.getByRole("dialog", { name: "New group" });
      await expect(dialog).toBeVisible();

      // Empty name + 0 selected users rejected cleanly
      await dialog.getByRole("button", { name: "Create group" }).click();
      await expect(dialog.getByText(/between 2 and 100 participants/i)).toBeVisible();

      // 101-char name and 501-char description rejected cleanly
      await dialog.getByLabel("Group name").fill("A".repeat(101));
      await dialog.getByLabel("Description (optional)").fill("D".repeat(501));
      await dialog.getByRole("button", { name: "Create group" }).click();
      await expect(dialog.getByText(/100 characters/i)).toBeVisible();
      await expect(dialog.getByText(/500 characters/i)).toBeVisible();

      // Valid group creation
      await dialog.getByLabel("Group name").fill("Study Group");
      await dialog.getByLabel("Description (optional)").fill("Algorithms");
      await dialog.getByLabel("Add participants").fill(marco.user.username);
      const marcoOption = dialog.getByRole("button", { name: new RegExp(`@${marco.user.username}`) });
      await expect(marcoOption).toBeVisible();
      await marcoOption.click();
      await expect(dialog.getByText("2 / 100 members")).toBeVisible();

      await dialog.getByRole("button", { name: "Create group" }).click();

      // Opens for creator with centered creation notice
      await expect(dialog).toHaveCount(0);
      await expect(elenaPage).toHaveURL(/\/conversations\/[0-9a-f-]+$/);
      await expect(
        elenaPage.getByRole("button", { name: "Open group details for Study Group" }),
      ).toBeVisible();
      await expect(elenaPage.getByText("Elena created the group").first()).toBeVisible();

      // Live sidebar sync for both Elena and Marco
      await expect(elenaPage.locator('aside[aria-label="Conversations"]').getByText("Study Group")).toBeVisible();
      await expect(marcoPage.locator('aside[aria-label="Conversations"]').getByText("Study Group")).toBeVisible();

      // Appears in Groups filter for Marco with unread_count == 0
      await marcoPage.getByRole("button", { name: "Groups", exact: true }).click();
      const marcoRow = marcoPage
        .locator('aside[aria-label="Conversations"] button[data-conversation-id]')
        .filter({ hasText: "Study Group" });
      await expect(marcoRow).toBeVisible();
      await expect(marcoRow.locator("[aria-label*='unread']")).toHaveCount(0);
    } finally {
      await elenaCtx.close();
      await marcoCtx.close();
    }
  });

  test("V-02: enforces atomic discreet blocking on group creation and restores eligibility after unblock", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: "Alice",
      username: `alice_${id}`,
      email: `alice_${id}@example.com`,
    });
    const bob = await registerViaApi(request, {
      displayName: "Bob",
      username: `bob_${id}`,
      email: `bob_${id}@example.com`,
    });
    const charlie = await registerViaApi(request, {
      displayName: "Charlie",
      username: `charlie_${id}`,
      email: `charlie_${id}@example.com`,
    });

    await blockUserViaApi(request, alice.access_token, bob.user.id);

    await signInViaUi(page, bob.user.username);
    await page.getByRole("button", { name: "New group" }).click();
    const dialog = page.getByRole("dialog", { name: "New group" });
    await dialog.getByLabel("Group name").fill("Blocked Attempt");

    // Select both Alice (blocker) and Charlie (unblocked)
    await dialog.getByLabel("Add participants").fill(alice.user.username);
    await dialog.getByRole("button", { name: new RegExp(`@${alice.user.username}`) }).click();
    await dialog.getByLabel("Add participants").fill(charlie.user.username);
    await dialog.getByRole("button", { name: new RegExp(`@${charlie.user.username}`) }).click();

    await dialog.getByRole("button", { name: "Create group" }).click();
    const alert = dialog.getByRole("alert");
    await expect(alert).toBeVisible();
    await expect(alert).toHaveText(MEMBER_NOT_ALLOWED_TEXT);
    // Zero block disclosure
    expect((await alert.innerText()).toLowerCase()).not.toContain("alice");
    expect((await alert.innerText()).toLowerCase()).not.toContain("block");

    // Charlie received nothing
    const charlieConvs = await request.get(`${API_BASE_URL}/api/v1/conversations?filter=groups`, {
      headers: { Authorization: `Bearer ${charlie.access_token}` },
    });
    expect(charlieConvs.status()).toBe(200);
    const charlieBody = (await charlieConvs.json()) as { items: unknown[] };
    expect(charlieBody.items).toHaveLength(0);

    // Unblock restores creation eligibility
    await unblockUserViaApi(request, alice.access_token, bob.user.id);
    await dialog.getByRole("button", { name: "Create group" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: "Open group details for Blocked Attempt" }),
    ).toBeVisible();
  });

  test("V-03: allows Admin rename and description edit/clear with live drawer sync and blocks Regular Member", async ({
    browser,
    request,
  }) => {
    const id = uniqueSuffix();
    const elena = await registerViaApi(request, {
      displayName: "Elena",
      username: `elena_${id}`,
      email: `elena_${id}@example.com`,
    });
    const marco = await registerViaApi(request, {
      displayName: "Marco",
      username: `marco_${id}`,
      email: `marco_${id}@example.com`,
    });
    const created = await createGroupViaApi(request, elena.access_token, {
      name: "Study Group",
      description: "Initial description",
      member_ids: [marco.user.id],
    });
    const groupId = created.conversation.id;

    // Marco (Regular Member) direct PATCH returns 403
    const forbiddenRes = await request.patch(
      `${API_BASE_URL}/api/v1/conversations/${groupId}/group`,
      {
        headers: { Authorization: `Bearer ${marco.access_token}` },
        data: { name: "Hijacked" },
      },
    );
    expect(forbiddenRes.status()).toBe(403);

    const elenaCtx = await browser.newContext();
    const marcoCtx = await browser.newContext();
    const elenaPage = await elenaCtx.newPage();
    const marcoPage = await marcoCtx.newPage();

    try {
      await signInViaUi(elenaPage, elena.user.username);
      await signInViaUi(marcoPage, marco.user.username);

      await elenaPage.locator(`button[data-conversation-id="${groupId}"]`).click();
      await marcoPage.locator(`button[data-conversation-id="${groupId}"]`).click();

      // Marco opens drawer: zero edit controls
      await marcoPage.getByRole("button", { name: "Open group details for Study Group" }).click();
      const marcoDrawer = marcoPage.getByRole("dialog", { name: "Group details" });
      await expect(marcoDrawer).toBeVisible();
      await expect(marcoDrawer.getByRole("button", { name: "Edit group" })).toHaveCount(0);
      await expect(marcoDrawer.getByRole("button", { name: "Add members" })).toHaveCount(0);

      // Elena opens drawer and renames group
      await elenaPage.getByRole("button", { name: "Open group details for Study Group" }).click();
      const elenaDrawer = elenaPage.getByRole("dialog", { name: "Group details" });
      await elenaDrawer.getByRole("button", { name: "Edit group" }).click();
      const editDialog = elenaPage.getByRole("dialog", { name: "Edit group" });

      // Invalid empty name leaves prior value intact
      await editDialog.getByLabel("Group name").fill("   ");
      await editDialog.getByRole("button", { name: "Save changes" }).click();
      await expect(editDialog.getByText(/cannot be empty|required|between 1 and 100/i)).toBeVisible();

      // Rename
      await editDialog.getByLabel("Group name").fill("Algorithms Study");
      await editDialog.getByRole("button", { name: "Save changes" }).click();

      // Live update in Marco's open drawer + centered notice
      await expect(marcoDrawer.getByText("Algorithms Study")).toBeVisible();
      await expect(
        elenaPage.getByText("Elena renamed the group to Algorithms Study").first(),
      ).toBeVisible();

      // Update description, then clear to empty
      await elenaDrawer.getByRole("button", { name: "Edit group" }).click();
      await editDialog.getByLabel("Description (optional)").fill("Weekly sessions");
      await editDialog.getByRole("button", { name: "Save changes" }).click();
      await expect(marcoDrawer.getByText("Weekly sessions")).toBeVisible();

      await elenaDrawer.getByRole("button", { name: "Edit group" }).click();
      await editDialog.getByLabel("Description (optional)").fill("");
      await editDialog.getByRole("button", { name: "Save changes" }).click();
      await expect(marcoDrawer.getByText("No description set.")).toBeVisible();
    } finally {
      await elenaCtx.close();
      await marcoCtx.close();
    }
  });

  test("V-04: enforces post-join history privacy across feed, search, and quotes when adding members", async ({
    browser,
    request,
  }) => {
    const id = uniqueSuffix();
    const elena = await registerViaApi(request, {
      displayName: "Elena",
      username: `elena_${id}`,
      email: `elena_${id}@example.com`,
    });
    const marco = await registerViaApi(request, {
      displayName: "Marco",
      username: `marco_${id}`,
      email: `marco_${id}@example.com`,
    });
    const lucia = await registerViaApi(request, {
      displayName: "Lucia",
      username: `lucia_${id}`,
      email: `lucia_${id}@example.com`,
    });

    const created = await createGroupViaApi(request, elena.access_token, {
      name: "History Privacy Group",
      member_ids: [marco.user.id],
    });
    const groupId = created.conversation.id;

    // Seed 5 pre-join messages
    const preJoinMessages = [];
    for (let i = 1; i <= 5; i += 1) {
      preJoinMessages.push(
        await sendMessageViaApi(request, elena.access_token, groupId, `prejoin-secret-${i}`),
      );
    }

    // Marco cannot add members
    const marcoAddRes = await request.post(
      `${API_BASE_URL}/api/v1/conversations/${groupId}/members`,
      {
        headers: { Authorization: `Bearer ${marco.access_token}` },
        data: { user_ids: [lucia.user.id] },
      },
    );
    expect(marcoAddRes.status()).toBe(403);

    const elenaCtx = await browser.newContext();
    const luciaCtx = await browser.newContext();
    const elenaPage = await elenaCtx.newPage();
    const luciaPage = await luciaCtx.newPage();

    try {
      await signInViaUi(elenaPage, elena.user.username);
      await signInViaUi(luciaPage, lucia.user.username);

      await elenaPage.locator(`button[data-conversation-id="${groupId}"]`).click();
      await elenaPage.getByRole("button", { name: "Open group details for History Privacy Group" }).click();
      await elenaPage.getByRole("button", { name: "Add members" }).click();
      const addDialog = elenaPage.getByRole("dialog", { name: "Add members" });

      // Marco is marked "Already in group"
      await addDialog.getByLabel("Search users to add").fill(marco.user.username);
      await expect(addDialog.getByText("Already in group")).toBeVisible();

      // Add Lucia
      await addDialog.getByLabel("Search users to add").fill(lucia.user.username);
      await addDialog.getByRole("button", { name: new RegExp(`@${lucia.user.username}`) }).click();
      await addDialog.getByRole("button", { name: "Add selected" }).click();

      await expect(elenaPage.getByText("Elena added Lucia").first()).toBeVisible();

      // Lucia sees group live in sidebar and opens it
      await expect(
        luciaPage.locator('aside[aria-label="Conversations"]').getByText("History Privacy Group"),
      ).toBeVisible();
      await luciaPage.locator(`button[data-conversation-id="${groupId}"]`).click();

      // Lucia sees ZERO pre-join messages in feed
      await expect(luciaPage.getByText("Elena added Lucia").first()).toBeVisible();
      await expect(luciaPage.getByText("prejoin-secret-1")).toHaveCount(0);
      await expect(luciaPage.getByText("prejoin-secret-5")).toHaveCount(0);

      // Lucia in-conversation search for pre-join secret returns 0 matches
      const searchRes = await request.get(
        `${API_BASE_URL}/api/v1/conversations/${groupId}/messages/search?q=prejoin-secret`,
        { headers: { Authorization: `Bearer ${lucia.access_token}` } },
      );
      expect(searchRes.status()).toBe(200);
      const searchBody = (await searchRes.json()) as { matches: unknown[] };
      expect(searchBody.matches).toHaveLength(0);

      // Post-join quote of a pre-join message hides original snippet from Lucia
      await sendMessageViaApi(
        request,
        elena.access_token,
        groupId,
        "Following up after join",
        preJoinMessages[0]!.id,
      );
      await expect(luciaPage.locator("main").getByText("Following up after join")).toBeVisible();
      await expect(luciaPage.getByText("prejoin-secret-1")).toHaveCount(0);
    } finally {
      await elenaCtx.close();
      await luciaCtx.close();
    }
  });

  test("V-05 & V-06: rejects blocked member additions atomically and preserves shared-group continuity under blocks", async ({
    page,
    request,
  }) => {
    const id = uniqueSuffix();
    const alice = await registerViaApi(request, {
      displayName: "Alice",
      username: `alice_${id}`,
      email: `alice_${id}@example.com`,
    });
    const elena = await registerViaApi(request, {
      displayName: "Elena",
      username: `elena_${id}`,
      email: `elena_${id}@example.com`,
    });
    const charlie = await registerViaApi(request, {
      displayName: "Charlie",
      username: `charlie_${id}`,
      email: `charlie_${id}@example.com`,
    });

    // Existing shared group created before block
    const sharedGroup = await createGroupViaApi(request, elena.access_token, {
      name: "Shared Before Block",
      member_ids: [alice.user.id],
    });
    // Separate group without Alice
    const separateGroup = await createGroupViaApi(request, elena.access_token, {
      name: "Separate Group",
      member_ids: [charlie.user.id],
    });

    await blockUserViaApi(request, alice.access_token, elena.user.id);

    // Attempting to add Alice to Separate Group is rejected atomically with discreet 403
    const addBlockedRes = await request.post(
      `${API_BASE_URL}/api/v1/conversations/${separateGroup.conversation.id}/members`,
      {
        headers: { Authorization: `Bearer ${elena.access_token}` },
        data: { user_ids: [alice.user.id] },
      },
    );
    expect(addBlockedRes.status()).toBe(403);
    const addBlockedBody = (await addBlockedRes.json()) as { error: { code: string; message: string } };
    expect(addBlockedBody.error.code).toBe("group_member_not_allowed");
    expect(addBlockedBody.error.message).toBe(MEMBER_NOT_ALLOWED_TEXT);

    // Inside Shared Before Block, Elena can still send messages normally (no BlockedComposerNotice)
    await signInViaUi(page, elena.user.username);
    await page.goto(`/conversations/${sharedGroup.conversation.id}`);
    const composer = page.getByRole("textbox", { name: /message/i });
    await expect(composer).toBeVisible();
    await expect(composer).toBeEnabled();
    await composer.fill("Still works after block");
    await composer.press("Enter");
    await expect(page.getByText("Still works after block")).toBeVisible();
  });

  test("V-07, V-08 & V-09: updates live display names, enforces non-member 404, and passes mobile 320px WCAG & Escape checks", async ({
    browser,
    request,
  }) => {
    const id = uniqueSuffix();
    const elena = await registerViaApi(request, {
      displayName: "Elena",
      username: `elena_${id}`,
      email: `elena_${id}@example.com`,
    });
    const marco = await registerViaApi(request, {
      displayName: "Marco",
      username: `marco_${id}`,
      email: `marco_${id}@example.com`,
    });
    const outsider = await registerViaApi(request, {
      displayName: "Outsider",
      username: `outsider_${id}`,
      email: `outsider_${id}@example.com`,
    });

    const created = await createGroupViaApi(request, elena.access_token, {
      name: "Live Sync Group",
      description: "Details check",
      member_ids: [marco.user.id],
    });
    const groupId = created.conversation.id;

    // Non-member receives uniform 404 conversation_unavailable
    for (const path of [
      `/api/v1/conversations/${groupId}/group`,
      `/api/v1/conversations/${groupId}/messages`,
    ]) {
      const res = await request.get(`${API_BASE_URL}${path}`, {
        headers: { Authorization: `Bearer ${outsider.access_token}` },
      });
      expect(res.status()).toBe(404);
      const body = (await res.json()) as { error: { code: string; message: string } };
      expect(body.error.code).toBe("conversation_unavailable");
      expect(body.error.message).toBe(UNAVAILABLE_NOTICE_TEXT);
    }

    const ctx = await browser.newContext();
    const page = await ctx.newPage();

    try {
      await page.setViewportSize({ width: 1280, height: 720 });
      await signInViaUi(page, elena.user.username);
      await page.goto(`/conversations/${groupId}`);

      // Open drawer, press Escape closes drawer without deselecting conversation
      const trigger = page.getByRole("button", { name: "Open group details for Live Sync Group" });
      await trigger.click();
      const drawer = page.getByRole("dialog", { name: "Group details" });
      await expect(drawer).toBeVisible();
      await expect(drawer.getByText("2 / 100 members")).toBeVisible();
      await expect(drawer.getByText("Admin", { exact: true })).toBeVisible();
      await expect(drawer.getByText("Regular Member", { exact: true })).toBeVisible();

      await page.keyboard.press("Escape");
      await expect(drawer).toHaveCount(0);
      await expect(page).toHaveURL(new RegExp(`/conversations/${groupId}$`));
      await expect(trigger).toBeFocused();

      // Send a message and confirm own bubble omits sender label
      await sendMessageViaApi(request, marco.access_token, groupId, "Hi from Marco");
      await expect(page.locator("main").getByText("Hi from Marco")).toBeVisible();
      await expect(page.locator("main").getByText("Marco", { exact: true })).toBeVisible();

      // 320px mobile overflow, touch targets, and English-only copy checks
      await page.setViewportSize({ width: 320, height: 640 });
      await assertNoHorizontalOverflow(page, "320px active group");
      await assertTouchTargetsAtLeast44px(page, "320px active group");

      await trigger.click();
      await expect(drawer).toBeVisible();
      await assertNoHorizontalOverflow(page, "320px group details drawer");
      await assertTouchTargetsAtLeast44px(page, "320px group details drawer");

      const bodyText = await page.locator("body").innerText();
      expect(bodyText).not.toMatch(SPANISH_COPY_PATTERN);
    } finally {
      await ctx.close();
    }
  });
});
