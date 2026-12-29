import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = (process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const SPANISH_COPY_PATTERN =
  /\b(iniciar sesión|registrarse|crear cuenta|contraseña|olvidaste|cerrar sesión|configuración|correo electrónico|guardar cambios|volver|error de validación|usuario o correo|conversaciones|buscar|nuevo grupo|atrás|salir del grupo|eliminar del grupo|quitar de la barra)\b/i;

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

interface CreateGroupApiResponse {
  conversation: {
    id: string;
    type: "group";
    title: string;
    unread_count: number;
  };
  group: {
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
  };
}

let counter = 0;
function uniqueSuffix(): string {
  counter += 1;
  return `gv${Date.now().toString(36)}${counter}${Math.floor(Math.random() * 1000).toString(36)}`;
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
  quotedMessageId?: string,
): Promise<{ id: string; seq: number; body: string }> {
  const response = await request.post(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      data: quotedMessageId ? { body, quoted_message_id: quotedMessageId } : { body },
    },
  );
  expect(response.status()).toBe(201);
  return (await response.json()) as { id: string; seq: number; body: string };
}

async function promoteMemberViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
  memberUserId: string,
): Promise<void> {
  const response = await request.patch(
    `${API_BASE_URL}/api/v1/conversations/${conversationId}/members/${memberUserId}/role`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      data: { role: "admin" },
    },
  );
  expect(response.status()).toBe(200);
}

async function addMembersViaApi(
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
  expect(response.status()).toBe(200);
}

async function renameGroupViaApi(
  request: APIRequestContext,
  accessToken: string,
  conversationId: string,
  name: string,
): Promise<void> {
  const response = await request.patch(`${API_BASE_URL}/api/v1/conversations/${conversationId}/group`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: { name },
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

async function openConversationByTitle(page: Page, title: string): Promise<void> {
  await page.getByRole("button", { name: new RegExp(title, "i") }).first().click();
}

function feed(page: Page) {
  return page.getByRole("log", { name: "Messages" });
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
        ariaLabel === "Dismiss notice" ||
        ariaLabel === "Dismiss error" ||
        ariaLabel.startsWith("Member actions for ") ||
        ariaLabel.startsWith("Conversation options for ");
      if (rect.height < 43.5 || (isIconOnly && rect.width < 43.5)) {
        const label = ariaLabel || control.textContent?.trim() || control.tagName;
        failures.push(
          `${control.tagName} "${label}" ${rect.width.toFixed(1)}x${rect.height.toFixed(1)}px`,
        );
      }
    }
    return failures;
  });
  expect(smallTargets, `Touch targets below 44px on ${viewName}`).toEqual([]);
}

test.describe("Groups governance and departures E2E (V-01..V-09)", () => {
  test.beforeEach(async ({ request }) => {
    await resetTestSeams(request);
  });

  test("V-01: Admin removes Regular Member and another Admin with confirmation, live read-only cutoff, and 1-member continuity", async ({
    browser,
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
    const groupName = `Ops Squad ${id}`;
    const created = await createGroupViaApi(request, alice.access_token, {
      name: groupName,
      member_ids: [bob.user.id, charlie.user.id],
    });
    const cid = created.conversation.id;
    await promoteMemberViaApi(request, alice.access_token, cid, bob.user.id);

    // Regular Member C direct DELETE returns 403 group_admin_required
    const forbidden = await request.delete(
      `${API_BASE_URL}/api/v1/conversations/${cid}/members/${bob.user.id}`,
      { headers: { Authorization: `Bearer ${charlie.access_token}` } },
    );
    expect(forbidden.status()).toBe(403);
    expect(((await forbidden.json()) as { error: { code: string } }).error.code).toBe(
      "group_admin_required",
    );

    const ctxAlice = await browser.newContext();
    const ctxCharlie = await browser.newContext();
    try {
      const pageAlice = await ctxAlice.newPage();
      const pageCharlie = await ctxCharlie.newPage();
      await Promise.all([
        signInViaUi(pageAlice, alice.user.username),
        signInViaUi(pageCharlie, charlie.user.username),
      ]);
      await openConversationByTitle(pageAlice, groupName);
      await openConversationByTitle(pageCharlie, groupName);

      // Charlie sees zero member action menus
      await pageCharlie.getByRole("button", { name: `Open group details for ${groupName}` }).click();
      await expect(pageCharlie.getByRole("dialog", { name: "Group details" })).toBeVisible();
      await expect(pageCharlie.getByRole("button", { name: /Member actions for/i })).toHaveCount(0);
      await pageCharlie.getByRole("button", { name: "Close group details" }).click();

      // Alice opens remove confirmation on Charlie and cancels -> Charlie stays active
      await pageAlice.getByRole("button", { name: `Open group details for ${groupName}` }).click();
      await pageAlice.getByRole("button", { name: "Member actions for Charlie" }).click();
      await pageAlice.getByRole("menuitem", { name: "Remove from group" }).click();
      const cancelDialog = pageAlice.getByRole("alertdialog");
      await expect(cancelDialog).toBeVisible();
      await cancelDialog.getByRole("button", { name: "Cancel" }).click();
      await expect(cancelDialog).toBeHidden();
      await expect(pageAlice.getByText("Charlie", { exact: true })).toBeVisible();

      // Alice confirms removal of Charlie
      await pageAlice.getByRole("button", { name: "Member actions for Charlie" }).click();
      await pageAlice.getByRole("menuitem", { name: "Remove from group" }).click();
      await pageAlice.getByRole("alertdialog").getByRole("button", { name: "Remove" }).click();
      await expect(pageAlice.getByRole("alertdialog")).toBeHidden();

      // Notice appears for both; Charlie switches live to read-only departed notice
      await expect(feed(pageAlice).getByText("Alice removed Charlie")).toBeVisible();
      await expect(feed(pageCharlie).getByText("Alice removed Charlie")).toBeVisible();
      await expect(
        pageCharlie.getByText("You are no longer a member of this group."),
      ).toBeVisible();
      await expect(
        pageCharlie.getByRole("region", { name: "Departed group notice" }).getByRole("button", {
          name: "Remove from sidebar",
        }),
      ).toBeVisible();

      // Alice removes Admin Bob -> valid open 1-member group
      await pageAlice.getByRole("button", { name: "Member actions for Bob" }).click();
      await pageAlice.getByRole("menuitem", { name: "Remove from group" }).click();
      await pageAlice.getByRole("alertdialog").getByRole("button", { name: "Remove" }).click();
      await expect(feed(pageAlice).getByText("Alice removed Bob")).toBeVisible();
      await expect(
        pageAlice.getByRole("dialog", { name: "Group details" }).getByText("1 / 100 members"),
      ).toBeVisible();

      // Sole Admin Alice can still send messages in the 1-member open group
      await pageAlice.getByRole("button", { name: "Close group details" }).click();
      await pageAlice.getByRole("textbox", { name: "Message" }).fill("Still open solo");
      await pageAlice.getByRole("button", { name: "Send" }).click();
      await expect(feed(pageAlice).getByText("Still open solo")).toBeVisible();
      // Charlie receives zero post-removal messages
      await expect(feed(pageCharlie).getByText("Still open solo")).toHaveCount(0);
    } finally {
      await ctxAlice.close();
      await ctxCharlie.close();
    }
  });

  test("V-02: promotes and demotes Admins live without modals and blocks sole-Admin self-demotion", async ({
    browser,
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
    const groupName = `Roles ${id}`;
    const created = await createGroupViaApi(request, alice.access_token, {
      name: groupName,
      member_ids: [bob.user.id],
    });
    const cid = created.conversation.id;

    // Regular Member B direct PATCH returns 403
    const forbidden = await request.patch(
      `${API_BASE_URL}/api/v1/conversations/${cid}/members/${bob.user.id}/role`,
      {
        headers: { Authorization: `Bearer ${bob.access_token}` },
        data: { role: "admin" },
      },
    );
    expect(forbidden.status()).toBe(403);

    // Direct sole-Admin self-demotion returns 409 group_last_admin_cannot_demote
    const lastAdmin = await request.patch(
      `${API_BASE_URL}/api/v1/conversations/${cid}/members/${alice.user.id}/role`,
      {
        headers: { Authorization: `Bearer ${alice.access_token}` },
        data: { role: "member" },
      },
    );
    expect(lastAdmin.status()).toBe(409);
    expect(((await lastAdmin.json()) as { error: { code: string } }).error.code).toBe(
      "group_last_admin_cannot_demote",
    );

    const ctxAlice = await browser.newContext();
    const ctxBob = await browser.newContext();
    try {
      const pageAlice = await ctxAlice.newPage();
      const pageBob = await ctxBob.newPage();
      await Promise.all([
        signInViaUi(pageAlice, alice.user.username),
        signInViaUi(pageBob, bob.user.username),
      ]);
      await openConversationByTitle(pageAlice, groupName);
      await openConversationByTitle(pageBob, groupName);

      await pageAlice.getByRole("button", { name: `Open group details for ${groupName}` }).click();
      await pageBob.getByRole("button", { name: `Open group details for ${groupName}` }).click();

      // Sole Admin UI self-demotion shows inline explanation
      await pageAlice.getByRole("button", { name: "Member actions for Alice" }).click();
      await pageAlice.getByRole("menuitem", { name: "Step down as Admin" }).click();
      await expect(pageAlice.getByRole("alert")).toContainText(/at least one Admin/i);

      // Promote Bob without confirmation modal -> Bob gains Admin controls live
      await pageAlice.getByRole("button", { name: "Member actions for Bob" }).click();
      await pageAlice.getByRole("menuitem", { name: "Make Admin" }).click();
      await expect(pageAlice.getByRole("alertdialog")).toHaveCount(0);
      await expect(feed(pageAlice).getByText("Alice promoted Bob to Admin")).toBeVisible();
      await expect(pageBob.getByRole("button", { name: "Member actions for Alice" })).toBeVisible();

      // Demote Bob back -> Bob loses Admin controls live
      await pageAlice.getByRole("button", { name: "Member actions for Bob" }).click();
      await pageAlice.getByRole("menuitem", { name: "Remove as Admin" }).click();
      await expect(feed(pageAlice).getByText("Alice removed Bob as Admin")).toBeVisible();
      await expect(pageBob.getByRole("button", { name: /Member actions for/i })).toHaveCount(0);

      // Re-promote Bob and Alice steps down cleanly
      await pageAlice.getByRole("button", { name: "Member actions for Bob" }).click();
      await pageAlice.getByRole("menuitem", { name: "Make Admin" }).click();
      await expect(pageBob.getByRole("button", { name: "Member actions for Alice" })).toBeVisible();
      await pageAlice.getByRole("button", { name: "Member actions for Alice" }).click();
      await pageAlice.getByRole("menuitem", { name: "Step down as Admin" }).click();
      await expect(feed(pageAlice).getByText("Alice stepped down as Admin")).toBeVisible();
      await expect(pageAlice.getByRole("button", { name: /Member actions for/i })).toHaveCount(0);
    } finally {
      await ctxAlice.close();
      await ctxBob.close();
    }
  });

  test("V-03 & V-04: voluntary leave and deterministic automatic Admin succession (active-only promotion notice)", async ({
    browser,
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
    const groupName = `Succession ${id}`;
    const created = await createGroupViaApi(request, alice.access_token, {
      name: groupName,
      member_ids: [bob.user.id],
    });
    const cid = created.conversation.id;
    await addMembersViaApi(request, alice.access_token, cid, [charlie.user.id]);

    const ctxAlice = await browser.newContext();
    const ctxBob = await browser.newContext();
    try {
      const pageAlice = await ctxAlice.newPage();
      const pageBob = await ctxBob.newPage();
      await Promise.all([
        signInViaUi(pageAlice, alice.user.username),
        signInViaUi(pageBob, bob.user.username),
      ]);
      await openConversationByTitle(pageAlice, groupName);
      await openConversationByTitle(pageBob, groupName);

      // Cancel leave confirmation -> Alice stays active
      await pageAlice.getByRole("button", { name: `Open group details for ${groupName}` }).click();
      await pageAlice.getByRole("button", { name: "Leave group" }).click();
      await pageAlice.getByRole("alertdialog").getByRole("button", { name: "Cancel" }).click();
      await expect(pageAlice.getByRole("button", { name: "Leave group" })).toBeVisible();

      // Confirm leave -> automatic Admin transfer to Bob (joined earlier than Charlie)
      await pageAlice.getByRole("button", { name: "Leave group" }).click();
      await pageAlice.getByRole("alertdialog").getByRole("button", { name: "Leave group" }).click();

      await expect(feed(pageAlice).getByText("Alice left")).toBeVisible();
      await expect(pageAlice.getByText("You are no longer a member of this group.")).toBeVisible();
      // Promotion notice is strictly excluded from leaver's view
      await expect(pageAlice.getByText("Bob became Admin")).toHaveCount(0);

      // Bob sees promotion notice and immediately gains Admin controls
      await expect(feed(pageBob).getByText("Alice left")).toBeVisible();
      await expect(feed(pageBob).getByText("Bob became Admin")).toBeVisible();
      await pageBob.getByRole("button", { name: `Open group details for ${groupName}` }).click();
      await expect(pageBob.getByRole("button", { name: "Member actions for Charlie" })).toBeVisible();
    } finally {
      await ctxAlice.close();
      await ctxBob.close();
    }
  });

  test("V-05, V-06 & V-07: departed read-only frozen name, preserved unread, re-addition gap exclusion, and sidebar removal fresh start", async ({
    browser,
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
    const initialName = `Archive ${id}`;
    const renamedName = `Renamed ${id}`;
    const created = await createGroupViaApi(request, alice.access_token, {
      name: initialName,
      member_ids: [bob.user.id],
    });
    const cid = created.conversation.id;

    // Pre-departure messages (M1 visible, M2 unread)
    await sendMessageViaApi(request, alice.access_token, cid, "pre-dep visible");
    await sendMessageViaApi(request, alice.access_token, cid, "pre-dep unread");

    // Alice removes Bob while Bob has not opened the group yet
    const removeResp = await request.delete(
      `${API_BASE_URL}/api/v1/conversations/${cid}/members/${bob.user.id}`,
      { headers: { Authorization: `Bearer ${alice.access_token}` } },
    );
    expect(removeResp.status()).toBe(200);

    // Active member renames group and sends absence-gap message
    await renameGroupViaApi(request, alice.access_token, cid, renamedName);
    const gapMsg = await sendMessageViaApi(
      request,
      alice.access_token,
      cid,
      "gap secret never visible",
    );

    const ctxBob = await browser.newContext();
    try {
      const pageBob = await ctxBob.newPage();
      await signInViaUi(pageBob, bob.user.username);

      // Frozen name appears in sidebar and unread badge is preserved
      await expect(pageBob.getByText(initialName)).toBeVisible();
      await expect(pageBob.getByText(renamedName)).toHaveCount(0);
      await expect(pageBob.getByLabel("2 unread messages")).toBeVisible();

      // Open departed group -> static header, no details trigger, composer notice shown
      await openConversationByTitle(pageBob, initialName);
      await expect(
        pageBob.getByRole("button", { name: `Open group details for ${initialName}` }),
      ).toHaveCount(0);
      await expect(pageBob.getByText("You are no longer a member of this group.")).toBeVisible();
      await expect(pageBob.getByText("pre-dep visible")).toBeVisible();
      await expect(pageBob.getByText("gap secret never visible")).toHaveCount(0);

      // Reload verifies frozen name persists
      await pageBob.reload();
      await openConversationByTitle(pageBob, initialName);
      await expect(pageBob.getByRole("heading", { name: initialName })).toBeVisible();
      await expect(pageBob.getByText(renamedName)).toHaveCount(0);

      // Re-add Bob (kept in sidebar) -> gap message excluded, post-readd message visible
      await addMembersViaApi(request, alice.access_token, cid, [bob.user.id]);
      await sendMessageViaApi(
        request,
        alice.access_token,
        cid,
        "after readd quoting gap",
        gapMsg.id,
      );
      await expect(feed(pageBob).getByText("after readd quoting gap")).toBeVisible();
      await expect(feed(pageBob).getByText("pre-dep visible")).toBeVisible();
      await expect(feed(pageBob).getByText("gap secret never visible")).toHaveCount(0);

      // Bob leaves and confirms "Remove from sidebar" -> clean navigation without unavailable notice
      await pageBob.getByRole("button", { name: `Open group details for ${renamedName}` }).click();
      await pageBob.getByRole("button", { name: "Leave group" }).click();
      await pageBob.getByRole("alertdialog").getByRole("button", { name: "Leave group" }).click();
      await pageBob
        .getByRole("region", { name: "Departed group notice" })
        .getByRole("button", { name: "Remove from sidebar" })
        .click();
      await pageBob
        .getByRole("alertdialog")
        .getByRole("button", { name: "Remove from sidebar" })
        .click();

      await expect(pageBob.getByText(UNAVAILABLE_NOTICE_TEXT)).toHaveCount(0);
      await expect(pageBob.getByText(renamedName)).toHaveCount(0);

      // Direct API access returns 404 after sidebar removal
      const directGet = await request.get(`${API_BASE_URL}/api/v1/conversations/${cid}`, {
        headers: { Authorization: `Bearer ${bob.access_token}` },
      });
      expect(directGet.status()).toBe(404);

      // Re-add after sidebar removal starts fresh (0 discarded pre-departure messages)
      await sendMessageViaApi(request, alice.access_token, cid, "gap two discarded");
      await addMembersViaApi(request, alice.access_token, cid, [bob.user.id]);
      await expect(pageBob.getByText(renamedName)).toBeVisible();
      await openConversationByTitle(pageBob, renamedName);
      await expect(pageBob.getByText("Alice added Bob")).toBeVisible();
      await expect(pageBob.getByText("pre-dep visible")).toHaveCount(0);
      await expect(pageBob.getByText("gap two discarded")).toHaveCount(0);
    } finally {
      await ctxBob.close();
    }
  });

  test("V-09: verifies 320px zero horizontal overflow, >= 44px touch targets, Escape isolation, and English copy", async ({
    browser,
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
    const groupName = `Mobile A11y ${id}`;
    await createGroupViaApi(request, alice.access_token, {
      name: groupName,
      member_ids: [bob.user.id],
    });

    const context = await browser.newContext({ viewport: { width: 320, height: 640 } });
    try {
      const page = await context.newPage();
      await signInViaUi(page, alice.user.username);
      await assertNoHorizontalOverflow(page, "320px sidebar");

      await openConversationByTitle(page, groupName);
      await assertNoHorizontalOverflow(page, "320px active group");
      await assertTouchTargetsAtLeast44px(page, "320px active group");

      await page.getByRole("button", { name: `Open group details for ${groupName}` }).click();
      await expect(page.getByRole("dialog", { name: "Group details" })).toBeVisible();
      await assertNoHorizontalOverflow(page, "320px group details drawer");
      await assertTouchTargetsAtLeast44px(page, "320px group details drawer");

      // Open confirm dialog, verify Escape closes ONLY the dialog (not drawer / conversation)
      await page.getByRole("button", { name: "Leave group" }).click();
      await expect(page.getByRole("alertdialog")).toBeVisible();
      await assertNoHorizontalOverflow(page, "320px confirm dialog");
      await assertTouchTargetsAtLeast44px(page, "320px confirm dialog");

      await page.keyboard.press("Escape");
      await expect(page.getByRole("alertdialog")).toBeHidden();
      await expect(page.getByRole("dialog", { name: "Group details" })).toBeVisible();

      const bodyText = await page.evaluate(() => document.body.innerText);
      expect(bodyText).not.toMatch(SPANISH_COPY_PATTERN);
    } finally {
      await context.close();
    }
  });
});
