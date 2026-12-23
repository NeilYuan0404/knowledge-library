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

export async function logInUser(page: Page, email: string, password: string) {
  await page.goto("/login")

  await submitLoginForm(page, email, password)
  await page.waitForURL("/")
  await expect(
    page.getByRole("heading", { name: "Recent Documents" }),
  ).toBeVisible()
}

const accountControl = (page: Page) =>
  page.getByRole("banner").getByRole("button", { name: "Account" })

export async function openAccountMenu(page: Page) {
  await accountControl(page).click()
}

/** The account menu names the User who is signed in; it is closed again. */
export async function expectSignedInAs(page: Page, email: string) {
  await openAccountMenu(page)
  await expect(page.getByRole("menu")).toContainText(email)
  await page.keyboard.press("Escape")
  await expect(page.getByRole("menu")).toHaveCount(0)
}

export async function logOutUser(page: Page) {
  await openAccountMenu(page)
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
