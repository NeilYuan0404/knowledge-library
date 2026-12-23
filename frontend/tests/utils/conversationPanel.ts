import { type Browser, expect, type Page, type Route } from "@playwright/test"
import { createUser } from "./accountsApi.ts"
import { randomEmail, randomPassword } from "./random.ts"
import { logInUser, openSignedOutPage } from "./user.ts"

export const robot = (page: Page) =>
  page.getByRole("banner").getByRole("button", { name: "Conversation" })

export const panel = (page: Page) =>
  page.getByRole("complementary", { name: "Conversation" })

export const answers = (page: Page) =>
  panel(page).getByRole("region", { name: "Answer" })

export const question = (page: Page) =>
  panel(page).getByLabel("Question", { exact: true })

/** The heading a question is shown as in the open Conversation. */
export const asked = (page: Page, text: string) =>
  panel(page).getByRole("heading", { name: text })

export const followUp = (page: Page) =>
  panel(page).getByLabel("Follow-up question")

export const historyControl = (page: Page) =>
  panel(page).getByRole("button", { name: "History", exact: true })

export const submit = (page: Page) =>
  panel(page).getByRole("button", { name: "Ask", exact: true }).click()

export const ask = async (page: Page, text: string) => {
  await question(page).fill(text)
  await submit(page)
  await expect(answers(page)).toHaveCount(1)
}

/** Where a question that starts a Conversation goes; the list has a query. */
export const startApi = "**/api/v1/conversations/"

export const currentConversationApi = "**/api/v1/conversations/current"

/** The next save of the current Conversation, or of this one, that succeeds. */
export const currentSaved = (page: Page, conversationId?: string) =>
  page.waitForResponse(
    (response) =>
      response.ok() &&
      response.request().method() === "PUT" &&
      response.url().endsWith("/conversations/current") &&
      (!conversationId ||
        response.request().postDataJSON().conversation_id === conversationId),
  )

/** Holds matching requests until the function it returns is called. */
export const holdRequests = async (
  page: Page,
  url: string,
  handle: (route: Route) => Promise<void> = (route) => route.continue(),
  method?: string,
) => {
  let release = () => {}
  const held = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route(url, async (route) => {
    if (method && route.request().method() !== method) return route.fallback()
    await held
    await handle(route)
  })
  return release
}

export const signIn = async (
  browser: Browser,
  user: { email: string; password: string },
) => {
  const page = await openSignedOutPage(browser)
  await logInUser(page, user.email, user.password)
  return page
}

export const newUser = async () => {
  const user = { email: randomEmail(), password: randomPassword() }
  const { id } = await createUser(user)
  return { ...user, id }
}
