import { type Browser, expect, type Page } from "@playwright/test"

export async function submitLoginForm(
  page: Page,
  email: string,
  password: string,
) {
  await page.getByTestId("email-input").fill(email)
  await page.getByTestId("password-input").fill(password)
  await page.getByRole("button", { name: "Log In" }).click()
}

export async function logInEmployee(
  page: Page,
  email: string,
  password: string,
) {
  await page.goto("/login")

  await submitLoginForm(page, email, password)
  await page.waitForURL("/")
  await expect(
    page.getByText("Welcome back, nice to see you again!"),
  ).toBeVisible()
}

export async function logOutEmployee(page: Page) {
  await page.getByTestId("employee-menu").click()
  await page.getByRole("menuitem", { name: "Log out" }).click()
  await page.goto("/login")
}

export async function openPageUntilSignedOut(page: Page, path: string) {
  // A rejected session answers 401 and replaces the document with the
  // sign-in page. That aborts the load page.goto is waiting on.
  // waitForURL rejects with net::ERR_ABORTED when it is watching that
  // aborted load, even if the sign-in page then commits, so poll the URL.
  await page.goto(path, { waitUntil: "commit" }).catch((error: unknown) => {
    if (error instanceof Error && error.message.includes("net::ERR_ABORTED")) {
      return
    }
    throw error
  })
  await expect(page).toHaveURL("/login", { timeout: 15_000 })
}

export async function openSignedOutPage(browser: Browser) {
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  return context.newPage()
}
