import { type Browser, expect, type Page } from "@playwright/test"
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

export const followUp = (page: Page) =>
  panel(page).getByLabel("Follow-up question")

export const submit = (page: Page) =>
  panel(page).getByRole("button", { name: "Ask", exact: true }).click()

export const ask = async (page: Page, text: string) => {
  await question(page).fill(text)
  await submit(page)
  await expect(answers(page)).toHaveCount(1)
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
