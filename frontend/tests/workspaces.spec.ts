import { expect, test } from "@playwright/test"
import {
  createUser,
  createUsersPastFirstPage,
  createWorkspace,
} from "./utils/accountsApi"
import { randomEmail, randomPassword } from "./utils/random"
import { findRowOnAnyTablePage } from "./utils/table"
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
