import { expect, type Page, test } from "@playwright/test"
import {
  createUser,
  createWorkspace,
  publishDocument,
} from "./utils/accountsApi.ts"
import { randomEmail, randomPassword } from "./utils/random.ts"
import { expectSignedInAs, logInUser, openSignedOutPage } from "./utils/user.ts"

const topBar = (page: Page) => page.getByRole("banner")

const destinations = (page: Page) =>
  topBar(page).getByRole("navigation").getByRole("link")

const currentDestination = (page: Page) =>
  topBar(page).getByRole("navigation").locator('[aria-current="page"]')

const expectDestinations = async (page: Page, names: string[]) => {
  await expect(destinations(page)).toHaveCount(names.length)
  for (const [index, name] of names.entries()) {
    await expect(destinations(page).nth(index)).toHaveAccessibleName(name)
  }
}

const createPublisher = async () => {
  const user = { email: randomEmail(), password: randomPassword() }
  const { id } = await createUser(user)
  const workspace = await createWorkspace(`Workspace ${crypto.randomUUID()}`, [
    id,
  ])
  return { user, workspace }
}

test("The login page presents as Knowledge Library", async ({ browser }) => {
  const page = await openSignedOutPage(browser)
  await page.goto("/login")

  await expect(page).toHaveTitle("Log In - Knowledge Library")
  await expect(
    page.getByRole("heading", { name: "Log in to Knowledge Library" }),
  ).toBeVisible()
  await expect(
    page.getByText("Knowledge Library", { exact: true }),
  ).toBeVisible()
  await expect(page.getByLabel("Email")).toBeVisible()
  await expect(page.getByLabel("Password", { exact: true })).toBeVisible()
  await expect(
    page.getByText(
      "Forgot your password or need an account? Ask an Administrator.",
    ),
  ).toBeVisible()
  await expect(page.getByText(/FastAPI/)).toHaveCount(0)
  await expect(page.getByAltText(/FastAPI/)).toHaveCount(0)
  await expect(page.getByText(/Full Stack FastAPI Template/)).toHaveCount(0)
})

test("An Administrator sees all five destinations in the top bar", async ({
  page,
}) => {
  await page.goto("/")

  await expectDestinations(page, [
    "Home",
    "Documents",
    "Conversations",
    "Workspaces",
    "Users",
  ])
  await expect(page.getByAltText(/FastAPI/)).toHaveCount(0)
  await expect(page.getByText(/Full Stack FastAPI Template/)).toHaveCount(0)

  for (const name of ["Workspaces", "Users"]) {
    await topBar(page).getByRole("link", { name, exact: true }).click()
    await expect(page.getByRole("heading", { name, level: 1 })).toBeVisible()
    await expect(currentDestination(page)).toHaveAccessibleName(name)
  }

  await topBar(page).getByRole("link", { name: "Knowledge Library" }).click()
  await expect(page).toHaveURL("/")
  await expect(currentDestination(page)).toHaveAccessibleName("Home")
})

test("The account control recovers after two temporary profile failures", async ({
  page,
}) => {
  let failures = 0
  await page.route("**/api/v1/users/me", (route) => {
    if (failures === 2) return route.continue()
    failures += 1
    return route.fulfill({ status: 503, json: {} })
  })

  await page.goto("/")
  await topBar(page).getByRole("button", { name: "Account" }).click()
  expect(failures).toBe(2)
  await expect(page.getByRole("menuitem", { name: "Log Out" })).toBeVisible()
  await page.getByRole("menuitem", { name: "User Settings" }).click()
  await expect(
    page.getByRole("heading", { name: "User Settings" }),
  ).toBeVisible()
})

test("A User who is not an Administrator sees only the daily destinations", async ({
  browser,
}) => {
  const user = { email: randomEmail(), password: randomPassword() }
  await createUser(user)
  const page = await openSignedOutPage(browser)
  await logInUser(page, user.email, user.password)

  // Who they are has loaded, so an Administrator's links would be there too
  await expectSignedInAs(page, user.email)
  await expectDestinations(page, ["Home", "Documents", "Conversations"])
})

test("Reading and editing a long Document keeps the top bar in view and Documents highlighted", async ({
  browser,
}) => {
  const { user, workspace } = await createPublisher()
  const document = await publishDocument(user, {
    workspace_id: workspace.id,
    title: "Handbook",
    body: Array.from({ length: 100 }, (_, i) => `Paragraph ${i + 1}.`).join(
      "\n\n",
    ),
  })
  const page = await openSignedOutPage(browser)
  await logInUser(page, user.email, user.password)
  await page.goto(`/documents/${document.id}`)

  await expect(currentDestination(page)).toHaveAccessibleName("Documents")
  await page.getByText("Paragraph 100.").scrollIntoViewIfNeeded()
  await expect(
    page.getByRole("heading", { name: "Handbook" }),
  ).not.toBeInViewport()
  await expect(topBar(page)).toBeInViewport({ ratio: 1 })

  await page.goto(`/documents/${document.id}/edit`)
  await expect(page.getByLabel("Title")).toHaveValue("Handbook")
  await expect(currentDestination(page)).toHaveAccessibleName("Documents")
})

test("Reading a Conversation keeps the top bar in view and Conversations highlighted", async ({
  page,
}) => {
  await page.goto("/conversations")
  await expect(currentDestination(page)).toHaveAccessibleName("Conversations")

  const question = Array.from({ length: 80 }, (_, i) => `Line ${i + 1}`).join(
    "\n",
  )
  await page.getByLabel("Question").fill(question)
  await page.getByRole("button", { name: "Ask" }).click()
  await page.waitForURL(/\/conversations\/.+/)

  await expect(currentDestination(page)).toHaveAccessibleName("Conversations")
  await page.getByLabel("Follow-up question").scrollIntoViewIfNeeded()
  await expect(page.getByText("Line 1\n")).toBeVisible()
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0)
  await expect(topBar(page)).toBeInViewport({ ratio: 1 })
})

test("On a narrow screen the same destinations are behind a menu button", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto("/documents")

  await expect(destinations(page)).toHaveCount(0)
  const menuButton = topBar(page).getByRole("button", { name: "Menu" })
  await menuButton.click()
  await expect(page.getByRole("menuitem")).toHaveText([
    "Home",
    "Documents",
    "Conversations",
    "Workspaces",
    "Users",
  ])
  await expect(
    page.getByRole("menuitem", { name: "Documents" }),
  ).toHaveAttribute("aria-current", "page")

  await page.getByRole("menuitem", { name: "Conversations" }).click()
  await expect(page).toHaveURL("/conversations")
  await expect(page.getByRole("menuitem")).toHaveCount(0)

  // Appearance and the account control stay in the bar
  await expect(
    topBar(page).getByRole("button", { name: "Appearance" }),
  ).toBeInViewport()
  await topBar(page).getByRole("button", { name: "Account" }).click()
  await page.getByRole("menuitem", { name: "User Settings" }).click()
  await expect(page).toHaveURL("/settings")
})

test("The library opens in the dark theme, whatever the system prefers", async ({
  browser,
}) => {
  const context = await browser.newContext({
    colorScheme: "light",
    storageState: { cookies: [], origins: [] },
  })
  const page = await context.newPage()
  await page.goto("/login")
  await expect(page.locator("html")).toHaveClass("dark")

  await page.getByRole("button", { name: "Appearance" }).click()
  await page.getByRole("menuitem", { name: "System" }).click()
  await expect(page.locator("html")).toHaveClass("light")
})

test("An unknown page leads back Home", async ({ page }) => {
  await page.goto("/no-such-page")
  await expect(
    page.getByText("The page you are looking for was not found."),
  ).toBeVisible()

  await page.getByRole("link", { name: "Go Back" }).click()
  await expect(page).toHaveURL("/")
  await expect(topBar(page)).toBeVisible()
})

test("An unexpected error leads back Home", async ({ page }) => {
  await page.route("**/api/v1/users/me", (route) =>
    route.fulfill({ status: 500, json: {} }),
  )
  await page.goto("/users")
  await expect(
    page.getByText("Something went wrong. Please try again."),
  ).toBeVisible()

  await page.unrouteAll()
  await page.getByRole("link", { name: "Go Home" }).click()
  await expect(page).toHaveURL("/")
  await expect(topBar(page)).toBeVisible()
})
