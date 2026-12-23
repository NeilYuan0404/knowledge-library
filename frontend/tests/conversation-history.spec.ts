import { expect, type Page, test } from "@playwright/test"
import { askQuestions } from "./utils/accountsApi.ts"
import {
  answers,
  ask,
  followUp,
  newUser,
  panel,
  question,
  robot,
  signIn,
  submit,
} from "./utils/conversationPanel.ts"

const historyControl = (page: Page) =>
  panel(page).getByRole("button", { name: "History", exact: true })

const earlier = (page: Page) => panel(page).getByRole("listitem")

// The list alone: its address has a query
const historyApi = "**/api/v1/conversations/?*"

const asked = (page: Page, text: string) =>
  panel(page).getByRole("heading", { name: text })

test("A User finds an earlier Conversation of their own and continues it beside the page", async ({
  browser,
}) => {
  const [user, other] = [await newUser(), await newUser()]
  await askQuestions(other, ["Is this private?"])
  await askQuestions(user, ["Where do I park?", "Who has the keys?"])
  const page = await signIn(browser, user)
  await page.getByRole("link", { name: "Documents", exact: true }).click()
  await robot(page).click()
  await ask(page, "When is lunch?")

  await historyControl(page).click()
  await expect(earlier(page)).toHaveText([
    /When is lunch\?/,
    /Who has the keys\?/,
    /Where do I park\?/,
  ])
  const saved = page.waitForResponse(
    (response) =>
      response.request().method() === "PUT" &&
      response.url().endsWith("/conversations/current"),
  )
  await earlier(page).getByRole("button", { name: "Where do I park?" }).click()

  await expect(asked(page, "Where do I park?")).toBeVisible()
  await expect(earlier(page).filter({ hasText: "Who has" })).toHaveCount(0)
  await expect(page).toHaveURL("/documents")
  await expect(historyControl(page)).toBeFocused()
  await followUp(page).fill("And bicycles?")
  await submit(page)
  await expect(answers(page)).toHaveCount(2)

  // On the account, so it is still the one after a refresh
  expect((await saved).ok()).toBe(true)
  await page.reload()
  await expect(asked(page, "Where do I park?")).toBeVisible()
})

test("Looking through history and back leaves the current Conversation as it was", async ({
  browser,
}) => {
  const page = await signIn(browser, await newUser())
  await robot(page).click()
  await question(page).fill("Not asked yet")
  await historyControl(page).click()
  await expect(question(page)).toBeHidden()
  await historyControl(page).click()
  await expect(question(page)).toHaveValue("Not asked yet")

  await ask(page, "Where do I park?")
  await followUp(page).fill("And bicycles?")
  await historyControl(page).click()
  await expect(earlier(page)).toHaveText([/Where do I park\?.*current/])
  await expect(followUp(page)).toBeHidden()
  await historyControl(page).click()
  await expect(asked(page, "Where do I park?")).toBeVisible()
  await expect(followUp(page)).toHaveValue("And bicycles?")
})

test("Closing the panel leaves history", async ({ browser }) => {
  const page = await signIn(browser, await newUser())
  await robot(page).click()
  await historyControl(page).click()
  await robot(page).click()
  await expect(panel(page)).toBeHidden()
  await robot(page).click()
  await expect(question(page)).toBeVisible()

  await ask(page, "Where do I park?")
  await historyControl(page).click()
  await expect(earlier(page)).toHaveCount(1)
  await robot(page).click()
  await expect(panel(page)).toBeHidden()
  await robot(page).click()
  await expect(asked(page, "Where do I park?")).toBeVisible()
  await expect(followUp(page)).toBeVisible()
})

test("Empty history says so, and a question can still be asked", async ({
  browser,
}) => {
  const page = await signIn(browser, await newUser())
  await robot(page).click()
  await historyControl(page).click()
  await expect(
    panel(page).getByText("You have not asked anything yet."),
  ).toBeVisible()

  await panel(page).getByRole("button", { name: "New question" }).click()
  await ask(page, "Where do I park?")
  await historyControl(page).click()
  await expect(earlier(page)).toHaveText([/Where do I park\?/])

  // From history, as from the Conversation, it starts another one
  await panel(page).getByRole("button", { name: "New question" }).click()
  await expect(question(page)).toHaveValue("")
  await ask(page, "Who has the keys?")
})

test("A Conversation chosen while a question is being answered stays the current one", async ({
  browser,
}) => {
  const user = await newUser()
  await askQuestions(user, ["Where do I park?"])
  const page = await signIn(browser, user)
  await robot(page).click()
  let answer = () => {}
  const held = new Promise<void>((resolve) => {
    answer = resolve
  })
  // Only the question's own address: the list has a query
  await page.route("**/api/v1/conversations/", async (route) => {
    await held
    await route.continue()
  })
  await question(page).fill("Who has the keys?")
  await submit(page)
  await historyControl(page).click()
  await earlier(page).getByRole("button", { name: "Where do I park?" }).click()
  await expect(asked(page, "Where do I park?")).toBeVisible()
  answer()

  // Answered, it waits in history
  await historyControl(page).click()
  await expect(earlier(page)).toHaveText([
    /Who has the keys\?/,
    /Where do I park\?.*current/,
  ])
  await historyControl(page).click()
  await expect(asked(page, "Where do I park?")).toBeVisible()
})

test("A Conversation can be chosen while the current one is still loading", async ({
  browser,
}) => {
  const user = await newUser()
  await askQuestions(user, ["Where do I park?"])
  const page = await signIn(browser, user)
  let load = () => {}
  const held = new Promise<void>((resolve) => {
    load = resolve
  })
  await page.route("**/api/v1/conversations/current", async (route) => {
    if (route.request().method() === "GET") {
      await held
      await route.fulfill({ json: { conversation_id: null } })
    } else await route.continue()
  })
  await robot(page).click()
  await historyControl(page).click()
  await earlier(page).getByRole("button", { name: "Where do I park?" }).click()
  await expect(asked(page, "Where do I park?")).toBeVisible()
  const loaded = page.waitForResponse(
    (response) =>
      response.request().method() === "GET" &&
      response.url().endsWith("/conversations/current"),
  )
  load()
  await (await loaded).finished()

  await followUp(page).fill("And bicycles?")
  await submit(page)
  await expect(answers(page)).toHaveCount(2)
})

test("History that fails to load is not shown as empty, and can be tried again", async ({
  browser,
}) => {
  const user = await newUser()
  await askQuestions(user, ["Where do I park?"])
  const page = await signIn(browser, user)
  await robot(page).click()
  await question(page).fill("Not asked yet")
  await page.route(historyApi, (route) => route.abort())
  await historyControl(page).click()

  // Shown only once the automatic retry is spent
  await expect(
    panel(page).getByText("Your Conversations could not be loaded."),
  ).toBeVisible()
  await expect(page.getByText("You have not asked anything yet.")).toHaveCount(
    0,
  )
  await page.unroute(historyApi)
  await panel(page).getByRole("button", { name: "Try again" }).click()
  await expect(earlier(page)).toHaveText([/Where do I park\?/])

  // Asking was never in the way of it
  await historyControl(page).click()
  await expect(question(page)).toHaveValue("Not asked yet")
  await submit(page)
  await expect(answers(page)).toHaveCount(1)
})

test("History past the first hundred loads on demand, retrying what fails", async ({
  browser,
}) => {
  test.setTimeout(120_000)
  const user = await newUser()
  await askQuestions(
    user,
    Array.from({ length: 101 }, (_, index) => `Paged ${index}?`),
  )
  const page = await signIn(browser, user)
  await robot(page).click()
  await historyControl(page).click()
  await expect(earlier(page)).toHaveCount(100)

  // A later page that fails keeps the Conversations already loaded
  await page.route(historyApi, (route) => route.abort())
  const more = panel(page).getByRole("button", {
    name: "Show more Conversations",
  })
  await more.click()
  const moreFailed = panel(page)
    .getByRole("alert")
    .filter({ hasText: "More Conversations could not be loaded." })
  await expect(moreFailed).toBeVisible()
  await expect(earlier(page)).toHaveCount(100)

  await page.unroute(historyApi)
  await moreFailed.getByRole("button", { name: "Try again" }).click()
  await expect(earlier(page)).toHaveCount(101)
  await expect(more).toHaveCount(0)

  // The oldest, from the end of a long list, opens at its question
  await earlier(page)
    .getByRole("button", { name: /^Paged 0\?/ })
    .click()
  await expect(asked(page, "Paged 0?")).toBeInViewport()
})
