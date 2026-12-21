import { expect, test } from "@playwright/test"
import {
  createEmployee,
  createEmployeesPastFirstPage,
  createWorkspace,
} from "./utils/accountsApi"
import { logInEmployee, openSignedOutPage } from "./utils/employee"
import { randomEmail, randomPassword } from "./utils/random"
import { findRowOnAnyTablePage } from "./utils/table"

const randomWorkspaceName = () =>
  `Workspace ${Math.random().toString(36).substring(7)}`

test("An Administrator creates a Workspace and adds an Employee to it", async ({
  page,
  browser,
}) => {
  const email = randomEmail()
  const password = randomPassword()
  await createEmployee({ email, password })
  const name = randomWorkspaceName()

  await page.goto("/workspaces")
  await page.getByRole("button", { name: "Add Workspace" }).click()
  await page.getByPlaceholder("Workspace name").fill(name)
  await page.getByRole("button", { name: "Save" }).click()
  await expect(page.getByText("Workspace created successfully")).toBeVisible()

  await findRowOnAnyTablePage(page, name)
  const row = page.getByRole("row").filter({ hasText: name })
  await row.getByRole("button", { name: "Workspace actions" }).click()
  await page.getByRole("menuitem", { name: "Manage Employees" }).click()

  const dialog = page.getByRole("dialog")
  await dialog.getByRole("combobox", { name: "Employee" }).click()
  await page.getByRole("option", { name: email }).click()
  await dialog.getByRole("button", { name: "Add" }).click()
  await expect(page.getByText("Employee added to the Workspace")).toBeVisible()
  await expect(
    dialog.getByRole("listitem").filter({ hasText: email }),
  ).toBeVisible()

  // The Employee now sees the Workspace they belong to
  const employeePage = await openSignedOutPage(browser)
  await logInEmployee(employeePage, email, password)
  await expect(
    employeePage.getByRole("listitem").filter({ hasText: name }),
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
  await createEmployee({ email: outsider, password: randomPassword() })
  const { employee, padded } = await createEmployeesPastFirstPage({
    email,
    password: randomPassword(),
  })
  const name = randomWorkspaceName()
  await createWorkspace(name, [
    employee.id,
    ...padded.map((paddedEmployee) => paddedEmployee.id),
  ])

  await page.goto("/workspaces")
  await findRowOnAnyTablePage(page, name)
  const row = page.getByRole("row").filter({ hasText: name })
  await row.getByRole("button", { name: "Workspace actions" }).click()
  await page.getByRole("menuitem", { name: "Manage Employees" }).click()

  const dialog = page.getByRole("dialog")
  await expect(
    dialog.getByRole("button", { name: `Remove ${email}` }),
  ).toBeVisible()
  await dialog.getByRole("combobox", { name: "Employee" }).click()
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

test("An Employee who is not an Administrator cannot open the Workspaces page", async ({
  browser,
}) => {
  const email = randomEmail()
  const password = randomPassword()
  await createEmployee({ email, password })

  const employeePage = await openSignedOutPage(browser)
  await logInEmployee(employeePage, email, password)
  await expect(
    employeePage.getByText("You belong to no Workspace yet"),
  ).toBeVisible()
  await employeePage.goto("/workspaces")
  await employeePage.waitForURL("/")
})
