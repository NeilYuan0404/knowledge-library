import { expect, type Page, test } from "@playwright/test"
import { askQuestions } from "./utils/accountsApi.ts"
import {
  ask,
  currentConversationApi,
  currentSaved,
  followUp,
  historyControl,
  holdRequests,
  newUser,
  panel,
  question,
  robot,
  signIn,
  startApi,
  submit,
} from "./utils/conversationPanel.ts"
import {
  expectSignedInAs,
  openAccountMenu,
  submitLoginForm,
} from "./utils/user.ts"

const asked = (page: Page, text: string) =>
  panel(page).getByRole("heading", { name: text })

const choose = async (page: Page, text: string) => {
  await historyControl(page).click()
  await panel(page).getByRole("button", { name: text }).click()
  await expect(asked(page, text)).toBeVisible()
}

/** Someone else signs in without a page load, so what was pending still is. */
const switchUser = async (
  page: Page,
  next: { email: string; password: string },
) => {
  await openAccountMenu(page)
  await page.getByRole("menuitem", { name: "Log Out" }).click()
  await submitLoginForm(page, next.email, next.password)
  await expect(robot(page)).toBeVisible()
}

test("A save retried after Log Out is still the first User's, not the next one's", async ({
  browser,
}) => {
  const [first, second] = [await newUser(), await newUser()]
  for (const [user, text] of [
    [first, "Is this private?"],
    [second, "Is this mine?"],
  ] as const) {
    const own = await signIn(browser, user)
    await robot(own).click()
    const saved = currentSaved(own)
    await ask(own, text)
    await saved
    await own.context().close()
  }
  const page = await signIn(browser, first)
  await robot(page).click()
  await expect(asked(page, "Is this private?")).toBeVisible()

  // Emptying it fails for a moment, once someone else has signed in
  let failed = false
  const fail = await holdRequests(
    page,
    currentConversationApi,
    (route) => {
      if (failed) return route.continue()
      failed = true
      return route.fulfill({ status: 503, json: { detail: "Try later." } })
    },
    "PUT",
  )
  await panel(page).getByRole("button", { name: "New question" }).click()
  await switchUser(page, second)
  const retried = currentSaved(page)
  fail()
  await retried

  await robot(page).click()
  await expect(asked(page, "Is this mine?")).toBeVisible()
  await page.reload()
  await expect(asked(page, "Is this mine?")).toBeVisible()
  const elsewhere = await signIn(browser, first)
  await robot(elsewhere).click()
  await expect(question(elsewhere)).toBeVisible()
})

test("The last Conversation chosen before Log Out is saved, for that User alone", async ({
  browser,
}) => {
  const [first, second] = [await newUser(), await newUser()]
  const [, last] = await askQuestions(first, [
    "Where do I park?",
    "Who has the keys?",
  ])
  const page = await signIn(browser, first)
  await robot(page).click()

  // The first save is slow, so the second is still waiting for it at Log Out
  const save = await holdRequests(
    page,
    currentConversationApi,
    (route) => route.continue(),
    "PUT",
  )
  await choose(page, "Where do I park?")
  await choose(page, "Who has the keys?")
  await switchUser(page, second)
  const lastSaved = currentSaved(page, last.id)
  save()
  await lastSaved

  await robot(page).click()
  await expect(question(page)).toBeVisible()
  await page.reload()
  await expect(question(page)).toBeVisible()
  const elsewhere = await signIn(browser, first)
  await robot(elsewhere).click()
  await expect(asked(elsewhere, "Who has the keys?")).toBeVisible()
})

test("A save refused after Log Out does not sign the next User out", async ({
  browser,
}) => {
  const [first, second] = [await newUser(), await newUser()]
  await askQuestions(first, ["Where do I park?"])
  const page = await signIn(browser, first)
  await robot(page).click()
  const refuse = await holdRequests(
    page,
    currentConversationApi,
    (route) =>
      route.fulfill({ status: 401, json: { detail: "Not authenticated" } }),
    "PUT",
  )
  await choose(page, "Where do I park?")
  await switchUser(page, second)
  const refused = page.waitForResponse(
    (response) =>
      response.status() === 401 && response.url().endsWith("/current"),
  )
  refuse()
  await (await refused).finished()

  await robot(page).click()
  await expect(question(page)).toBeVisible()
  // Nor is it the next User's to hear of. Looked for only now: waiting for
  // there to be none would let one fade.
  expect(
    await page
      .getByText("The current Conversation could not be saved.")
      .count(),
  ).toBe(0)
  await page.reload()
  await expectSignedInAs(page, second.email)
})

test("A save that fails for good is said once, and choosing the Conversation again saves it", async ({
  browser,
}) => {
  const user = await newUser()
  const [conversation] = await askQuestions(user, ["Where do I park?"])
  const page = await signIn(browser, user)
  await robot(page).click()
  let attempts = 0
  await page.route(currentConversationApi, (route) => {
    if (route.request().method() !== "PUT") return route.fallback()
    attempts += 1
    return route.fulfill({ status: 500, json: { detail: "Broken" } })
  })
  await choose(page, "Where do I park?")
  await expect(
    page.getByText("The current Conversation could not be saved."),
  ).toBeVisible()
  // Not a failure that may pass by itself, so it is not retried
  expect(attempts).toBe(1)

  await page.unroute(currentConversationApi)
  const saved = currentSaved(page, conversation.id)
  await choose(page, "Where do I park?")
  await saved
  await page.reload()
  await expect(asked(page, "Where do I park?")).toBeVisible()
})

for (const { asking, api, start } of [
  { asking: "question", api: startApi, start: true },
  { asking: "follow-up", api: "**/conversations/*/questions", start: false },
]) {
  test(`An answer to a ${asking} after Log Out is not kept for the next User`, async ({
    browser,
  }) => {
    const [first, second] = [await newUser(), await newUser()]
    if (!start) await askQuestions(first, ["Is this private?"])
    const page = await signIn(browser, first)
    await robot(page).click()
    if (!start) await choose(page, "Is this private?")
    const answer = await holdRequests(page, api)
    const field = start ? question(page) : followUp(page)
    await field.fill("Is this private?")
    await submit(page)
    await switchUser(page, second)
    const answered = page.waitForResponse(api)
    answer()
    const { id } = await (await answered).json()

    // Even were it the next User's current one, nothing of it is here to show
    await page.route(currentConversationApi, (route) =>
      route.fulfill({ json: { conversation_id: id } }),
    )
    await page.route(`**/api/v1/conversations/${id}`, (route) => route.abort())
    await robot(page).click()
    await expect(
      panel(page).getByText("The Conversation could not be loaded."),
    ).toBeVisible()
    await expect(panel(page).getByText("Is this private?")).toHaveCount(0)
  })
}
