import { expect, test } from "@playwright/test"
import {
  createUser,
  createUsersPastFirstPage,
  createWorkspace,
} from "./utils/accountsApi"
import { randomEmail, randomPassword } from "./utils/random"
import { findRowOnAnyTablePage, returnToTab } from "./utils/table"
import { logInUser, openSignedOutPage } from "./utils/user"

const randomWorkspaceName = () =>
  `Workspace ${Math.random().toString(36).substring(7)}`

test("An Administrator creates a Workspace and adds a User to it", async ({
  page,
  browser,
}) => {
  const email = randomEmail()
  const password = randomPassword()
  await createUser({ email, password })
  const name = randomWorkspaceName()

  await page.goto("/workspaces")
  await page.getByRole("button", { name: "Add Workspace" }).click()
  await page.getByPlaceholder("Workspace name").fill(name)
  await page.getByRole("button", { name: "Save" }).click()
  await expect(page.getByText("Workspace created successfully")).toBeVisible()

  await findRowOnAnyTablePage(page, name)
  const row = page.getByRole("row").filter({ hasText: name })
  await row.getByRole("button", { name: "Workspace actions" }).click()
  await page.getByRole("menuitem", { name: "Manage Users" }).click()

  const dialog = page.getByRole("dialog")
  await dialog.getByRole("combobox", { name: "User" }).click()
  await page.getByRole("option", { name: email }).click()
  await dialog.getByRole("button", { name: "Add" }).click()
  await expect(page.getByText("User added to the Workspace")).toBeVisible()
  await expect(
    dialog.getByRole("listitem").filter({ hasText: email }),
  ).toBeVisible()

  // The User now sees the Workspace they belong to
  const userPage = await openSignedOutPage(browser)
  await logInUser(userPage, email, password)
  await expect(
    userPage.getByRole("listitem").filter({ hasText: name }),
  ).toBeVisible()
})

test("An Administrator can open a Workspace past the first 100", async ({
  page,
}) => {
  test.setTimeout(120_000)
  const name = randomWorkspaceName()
  await createWorkspace(name, [])
  for (let i = 0; i < 100; i++) {
    await createWorkspace(randomWorkspaceName(), [])
  }
  await page.goto("/workspaces")
  await findRowOnAnyTablePage(page, name)
})

test("An Administrator can remove a Workspace member past the first 100", async ({
  page,
}) => {
  test.setTimeout(180_000)
  const email = randomEmail()
  const outsider = randomEmail()
  await createUser({ email: outsider, password: randomPassword() })
  const { user, padded } = await createUsersPastFirstPage({
    email,
    password: randomPassword(),
  })
  const name = randomWorkspaceName()
  await createWorkspace(name, [
    user.id,
    ...padded.map((paddedUser) => paddedUser.id),
  ])

  await page.goto("/workspaces")
  await findRowOnAnyTablePage(page, name)
  const row = page.getByRole("row").filter({ hasText: name })
  await row.getByRole("button", { name: "Workspace actions" }).click()
  await page.getByRole("menuitem", { name: "Manage Users" }).click()

  const dialog = page.getByRole("dialog")
  await expect(
    dialog.getByRole("button", { name: `Remove ${email}` }),
  ).toBeVisible()
  await dialog.getByRole("combobox", { name: "User" }).click()
  await expect(page.getByRole("option", { name: outsider })).toBeVisible()
})

test("A Workspace name already in use is refused with a clear message", async ({
  page,
}) => {
  const name = randomWorkspaceName()
  await page.goto("/workspaces")
  for (const _ of [1, 2]) {
    await page.getByRole("button", { name: "Add Workspace" }).click()
    await page.getByPlaceholder("Workspace name").fill(name)
    await page.getByRole("button", { name: "Save" }).click()
  }
  await expect(
    page.getByText("A Workspace with this name already exists"),
  ).toBeVisible()
})

test("A User who is not an Administrator cannot open the Workspaces page", async ({
  browser,
}) => {
  const email = randomEmail()
  const password = randomPassword()
  await createUser({ email, password })

  const userPage = await openSignedOutPage(browser)
  await logInUser(userPage, email, password)
  await expect(
    userPage.getByText("You belong to no Workspace yet"),
  ).toBeVisible()
  await userPage.goto("/workspaces")
  await userPage.waitForURL("/")
})

test("Workspaces that fail to load can be retried", async ({ page }) => {
  const name = randomWorkspaceName()
  await createWorkspace(name, [])
  await page.route("**/api/v1/workspaces/?*", (route) =>
    route.fulfill({ status: 500, json: {} }),
  )
  await page.goto("/workspaces")
  await expect(page.getByRole("alert")).toContainText(
    "Workspaces could not be loaded",
  )
  await expect(page.getByText("There are no Workspaces yet")).toBeHidden()

  await page.unrouteAll()
  await page.getByRole("button", { name: "Try again" }).click()
  await findRowOnAnyTablePage(page, name)
})

test("Workspace members that fail to load are not mistaken for none", async ({
  page,
}) => {
  const email = randomEmail()
  const { id } = await createUser({ email, password: randomPassword() })
  const name = randomWorkspaceName()
  await createWorkspace(name, [id])
  await page.route(/\/api\/v1\/workspaces\/[^/]+\/users/, (route) =>
    route.fulfill({ status: 500, json: {} }),
  )
  await page.goto("/workspaces")
  await findRowOnAnyTablePage(page, name)
  await page
    .getByRole("row")
    .filter({ hasText: name })
    .getByRole("button", { name: "Workspace actions" })
    .click()
  await page.getByRole("menuitem", { name: "Manage Users" }).click()

  const dialog = page.getByRole("dialog")
  await expect(dialog.getByRole("alert")).toContainText(
    "The Users in this Workspace could not be loaded",
  )
  await expect(dialog.getByText("No User belongs")).toBeHidden()

  await page.unrouteAll()
  await dialog.getByRole("button", { name: "Try again" }).click()
  await expect(
    dialog.getByRole("listitem").filter({ hasText: email }),
  ).toBeVisible()
})

test("Users that fail to load are not mistaken for none to add", async ({
  page,
}) => {
  const email = randomEmail()
  await createUser({ email, password: randomPassword() })
  const name = randomWorkspaceName()
  await createWorkspace(name, [])
  await page.route("**/api/v1/users/?*", (route) =>
    route.fulfill({ status: 500, json: {} }),
  )
  await page.goto("/workspaces")
  await findRowOnAnyTablePage(page, name)
  await page
    .getByRole("row")
    .filter({ hasText: name })
    .getByRole("button", { name: "Workspace actions" })
    .click()
  await page.getByRole("menuitem", { name: "Manage Users" }).click()

  const dialog = page.getByRole("dialog")
  await expect(dialog.getByRole("alert")).toContainText(
    "The Users to add could not be loaded",
  )
  await expect(dialog.getByRole("combobox", { name: "User" })).toHaveCount(0)
  // Who belongs already is still shown
  await expect(dialog.getByText("No User belongs")).toBeVisible()

  await page.unrouteAll()
  await dialog.getByRole("button", { name: "Try again" }).click()
  await dialog.getByRole("combobox", { name: "User" }).click()
  await expect(page.getByRole("option", { name: email })).toBeVisible()
})

test("Deleting the only Workspace on the last page shows the page before it", async ({
  page,
}) => {
  // Other tests add Workspaces, so stand in for a list that fills one page
  // of the table and one row of the next
  const workspaces = Array.from({ length: 11 }, (_, index) => ({
    id: crypto.randomUUID(),
    name: `Team ${index + 1}.`,
  }))
  await page.route(/\/api\/v1\/workspaces\/\?/, (route) =>
    route.fulfill({ json: { data: workspaces, count: workspaces.length } }),
  )
  await page.route(`**/api/v1/workspaces/${workspaces[10].id}`, (route) => {
    workspaces.pop()
    return route.fulfill({ json: { message: "Workspace deleted" } })
  })
  await page.goto("/workspaces")
  await page.getByRole("button", { name: "Go to next page" }).click()
  await page.getByRole("button", { name: "Workspace actions" }).click()
  await page.getByRole("menuitem", { name: "Delete Workspace" }).click()
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click()

  await expect(page.getByText("Workspace deleted successfully")).toBeVisible()
  await expect(page.getByText("Showing 1 to 10 of 10 entries")).toBeVisible()
  await expect(page.getByRole("cell", { name: "Team 10." })).toBeVisible()
})

test("Delete Workspace deletes the Workspace it was opened for when a newer one is listed", async ({
  page,
}) => {
  // Other tests add Workspaces, so stand in for a list whose order is known
  const listed = (name: string) => ({ id: crypto.randomUUID(), name })
  let workspaces = [listed("Opened"), listed("Older")]
  await page.route(/\/api\/v1\/workspaces\/\?/, (route) =>
    route.fulfill({ json: { data: workspaces, count: workspaces.length } }),
  )
  await page.route(/\/api\/v1\/workspaces\/[0-9a-f-]{36}$/, (route) => {
    const id = route.request().url().split("/").pop()
    workspaces = workspaces.filter((workspace) => workspace.id !== id)
    return route.fulfill({ json: { message: "Workspace deleted" } })
  })
  await page.goto("/workspaces")
  await page
    .getByRole("row")
    .filter({ hasText: "Opened" })
    .getByRole("button", { name: "Workspace actions" })
    .click()
  await page.getByRole("menuitem", { name: "Delete Workspace" }).click()
  const dialog = page.getByRole("dialog")
  await expect(dialog).toContainText("Delete Opened?")

  workspaces = [listed("Newer"), ...workspaces]
  await returnToTab(page)
  await expect(page.getByText("Showing 1 to 3 of 3 entries")).toBeVisible()
  await dialog.getByRole("button", { name: "Delete" }).click()

  await expect(page.getByText("Workspace deleted successfully")).toBeVisible()
  await expect(page.getByRole("cell", { name: "Opened" })).toHaveCount(0)
  await expect(page.getByRole("cell", { name: "Newer" })).toBeVisible()
})
