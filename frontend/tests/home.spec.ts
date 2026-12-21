import { expect, type Locator, test } from "@playwright/test"
import {
  createUser,
  createWorkspace,
  publishDocument,
} from "./utils/accountsApi.ts"
import { randomEmail, randomPassword } from "./utils/random.ts"
import { logInUser, openSignedOutPage } from "./utils/user.ts"

test("A User asks from Home and lands in their new Conversation", async ({
  browser,
}) => {
  const user = { email: randomEmail(), password: randomPassword() }
  await createUser(user)
  const page = await openSignedOutPage(browser)
  await logInUser(page, user.email, user.password)

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Ask a question",
  )
  await expect(
    page.getByText(
      "Answered only from the Documents you can read, each one it uses cited. Only you can see this Conversation.",
    ),
  ).toBeVisible()

  // Nothing is asked until there is a question
  await page.getByRole("button", { name: "Ask" }).click()
  await expect(page.getByLabel("Question")).toHaveAttribute(
    "aria-invalid",
    "true",
  )
  await expect(page).toHaveURL("/")

  await page.getByLabel("Question").fill("Where do I park?")
  await page.getByRole("button", { name: "Ask" }).click()

  await expect(page).toHaveURL(/\/conversations\/.+/)
  await expect(page.getByText("Where do I park?").first()).toBeVisible()
  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible()

  // The same Conversation is in the history kept on Conversations
  await page.getByRole("link", { name: "Conversations", exact: true }).click()
  await expect(
    page.getByRole("link", { name: "Where do I park?" }),
  ).toBeVisible()
})

test("Home lists recent Documents and names the User's Workspaces", async ({
  browser,
}) => {
  const user = { email: randomEmail(), password: randomPassword() }
  const { id } = await createUser(user)
  const workspace = await createWorkspace(`Workspace ${crypto.randomUUID()}`, [
    id,
  ])
  for (let i = 1; i <= 6; i++) {
    await publishDocument(user, {
      workspace_id: workspace.id,
      title: `Notice ${i}`,
      body: `Body of notice ${i}.`,
    })
  }
  const page = await openSignedOutPage(browser)
  await logInUser(page, user.email, user.password)

  // The five published last, latest first
  const recent = page.getByRole("region", { name: "Recent Documents" })
  const items = recent.getByRole("listitem")
  await expect(items.getByRole("link")).toHaveText([
    "Notice 6",
    "Notice 5",
    "Notice 4",
    "Notice 3",
    "Notice 2",
  ])
  await expect(items.first()).toContainText(workspace.name)
  await expect(items.first()).toContainText("Test User")

  // Where the User belongs is named, but leads nowhere
  const workspaces = page.getByRole("region", { name: "Your Workspaces" })
  await expect(workspaces.getByRole("listitem")).toHaveText([workspace.name])
  await expect(workspaces.getByRole("link")).toHaveCount(0)
  await expect(workspaces.getByRole("button")).toHaveCount(0)

  await items.getByRole("link", { name: "Notice 4" }).click()
  await expect(page.getByText("Body of notice 4.")).toBeVisible()

  await page.getByRole("link", { name: "Home", exact: true }).click()
  await recent.getByRole("link", { name: "All Documents" }).click()
  await expect(page).toHaveURL("/documents")
  await expect(page.getByRole("link", { name: "Notice 1" })).toBeVisible()
})

test("Home sets Your Workspaces beside the rest when wide, and last when narrow", async ({
  page,
}) => {
  await page.goto("/")
  const place = async (locator: Locator) => {
    const box = await locator.boundingBox()
    if (!box) throw new Error("Not on the page")
    return box
  }
  const ask = page.getByRole("heading", { name: "Ask a question" })
  const recent = page.getByRole("heading", { name: "Recent Documents" })
  const workspaces = page.getByRole("heading", { name: "Your Workspaces" })
  await expect(workspaces).toBeVisible()

  await page.setViewportSize({ width: 1280, height: 800 })
  expect((await place(recent)).y).toBeGreaterThan((await place(ask)).y)
  expect((await place(recent)).x).toBe((await place(ask)).x)
  expect((await place(workspaces)).x).toBeGreaterThan(
    (await place(page.getByLabel("Question"))).x +
      (await place(page.getByLabel("Question"))).width,
  )
  expect((await place(workspaces)).y).toBeLessThan((await place(recent)).y)

  await page.setViewportSize({ width: 390, height: 844 })
  expect((await place(recent)).y).toBeGreaterThan((await place(ask)).y)
  expect((await place(workspaces)).y).toBeGreaterThan((await place(recent)).y)
})

test("Home tells a User with nothing yet apart from a load that failed", async ({
  browser,
}) => {
  const user = { email: randomEmail(), password: randomPassword() }
  await createUser(user)
  const page = await openSignedOutPage(browser)
  await logInUser(page, user.email, user.password)

  const recent = page.getByRole("region", { name: "Recent Documents" })
  const workspaces = page.getByRole("region", { name: "Your Workspaces" })
  await expect(recent).toContainText("There are no Documents to read yet")
  await expect(recent).toContainText(
    "Documents published in your Workspaces will appear here",
  )
  await expect(workspaces).toContainText(
    "You belong to no Workspace yet. An Administrator can add you to one.",
  )

  await page.route("**/api/v1/documents/**", (route) => route.abort())
  await page.route("**/api/v1/workspaces/mine**", (route) => route.abort())
  await page.reload()
  await expect(recent).toContainText("Documents could not be loaded.")
  await expect(workspaces).toContainText("Your Workspaces could not be loaded.")
  await expect(page.getByLabel("Question")).toBeEditable()

  await page.unrouteAll()
  await recent.getByRole("button", { name: "Try again" }).click()
  await expect(recent).toContainText("There are no Documents to read yet")
  await workspaces.getByRole("button", { name: "Try again" }).click()
  await expect(workspaces).toContainText("You belong to no Workspace yet")
})
