import { expect, type Page, test } from "@playwright/test"
import { firstAdministrator, firstAdministratorPassword } from "./config.ts"
import {
  changeEmployee,
  createEmployee,
  createEmployeesPastFirstPage,
} from "./utils/accountsApi"
import {
  logInEmployee,
  openPageUntilSignedOut,
  openSignedOutPage,
  submitLoginForm,
} from "./utils/employee"
import { randomEmail, randomPassword } from "./utils/random"
import { findRowOnAnyTablePage } from "./utils/table"

test("Employees page is accessible and shows correct title", async ({
  page,
}) => {
  await page.goto("/employees")
  await expect(page.getByRole("heading", { name: "Employees" })).toBeVisible()
  await expect(
    page.getByText("Manage Employee accounts and permissions"),
  ).toBeVisible()
})

test("Add Employee button is visible", async ({ page }) => {
  await page.goto("/employees")
  await expect(page.getByRole("button", { name: "Add Employee" })).toBeVisible()
})

test("An Administrator can open an Employee past the first 100", async ({
  page,
}) => {
  test.setTimeout(180_000)
  const email = randomEmail()
  await createEmployeesPastFirstPage({
    email,
    password: randomPassword(),
  })
  await page.goto("/employees")
  await findRowOnAnyTablePage(page, email)
  await page
    .getByRole("row")
    .filter({ hasText: email })
    .getByRole("button", { name: "Employee actions" })
    .click()
  await expect(
    page.getByRole("menuitem", { name: "Disable Employee" }),
  ).toBeVisible()
})

test.describe("Employee management", () => {
  test("Create a new Employee successfully", async ({ page }) => {
    await page.goto("/employees")

    const email = randomEmail()
    const password = randomPassword()
    const fullName = "Test Employee"

    await page.getByRole("button", { name: "Add Employee" }).click()

    await page.getByPlaceholder("Email").fill(email)
    await page.getByPlaceholder("Full name").fill(fullName)
    await page.getByPlaceholder("Password").first().fill(password)
    await page.getByPlaceholder("Password").last().fill(password)

    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Employee created successfully")).toBeVisible()

    await expect(page.getByRole("dialog")).not.toBeVisible()

    await findRowOnAnyTablePage(page, email)
  })

  test("A created Employee can sign in with the initial password", async ({
    page,
    browser,
  }) => {
    const email = randomEmail()
    const password = randomPassword()

    await page.goto("/employees")
    await page.getByRole("button", { name: "Add Employee" }).click()
    await page.getByPlaceholder("Email").fill(email)
    await page.getByPlaceholder("Password").first().fill(password)
    await page.getByPlaceholder("Password").last().fill(password)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Employee created successfully")).toBeVisible()

    const employeePage = await openSignedOutPage(browser)
    await logInEmployee(employeePage, email, password)
    await expect(
      employeePage.getByText("There are no Documents to read yet"),
    ).toBeVisible()
  })

  test("Create an Administrator", async ({ page }) => {
    await page.goto("/employees")

    const email = randomEmail()
    const password = randomPassword()

    await page.getByRole("button", { name: "Add Employee" }).click()

    await page.getByPlaceholder("Email").fill(email)
    await page.getByPlaceholder("Password").first().fill(password)
    await page.getByPlaceholder("Password").last().fill(password)
    await page.getByLabel("Is Administrator?").check()
    await page.getByLabel("Is active?").check()

    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Employee created successfully")).toBeVisible()

    await expect(page.getByRole("dialog")).not.toBeVisible()

    await findRowOnAnyTablePage(page, email)
    const employeeRow = page.getByRole("row").filter({ hasText: email })
    await expect(employeeRow.getByText("Administrator")).toBeVisible()
  })

  test("Edit an Employee successfully", async ({ page }) => {
    await page.goto("/employees")

    const email = randomEmail()
    const password = randomPassword()
    const originalName = "Original Name"
    const updatedName = "Updated Name"

    await page.getByRole("button", { name: "Add Employee" }).click()
    await page.getByPlaceholder("Email").fill(email)
    await page.getByPlaceholder("Full name").fill(originalName)
    await page.getByPlaceholder("Password").first().fill(password)
    await page.getByPlaceholder("Password").last().fill(password)
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Employee created successfully")).toBeVisible()
    await expect(page.getByRole("dialog")).not.toBeVisible()

    await findRowOnAnyTablePage(page, email)
    const employeeRow = page.getByRole("row").filter({ hasText: email })
    await employeeRow.getByRole("button").click()

    await page.getByRole("menuitem", { name: "Edit Employee" }).click()

    await page.getByPlaceholder("Full name").fill(updatedName)
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Employee updated successfully")).toBeVisible()
    await expect(page.getByText(updatedName)).toBeVisible()
  })

  test("Set a new password for an Employee", async ({ page, browser }) => {
    const email = randomEmail()
    const oldPassword = randomPassword()
    const newPassword = randomPassword()
    await createEmployee({ email, password: oldPassword })

    await page.goto("/employees")
    await findRowOnAnyTablePage(page, email)
    const employeeRow = page.getByRole("row").filter({ hasText: email })
    await employeeRow.getByRole("button").click()
    await page.getByRole("menuitem", { name: "Edit Employee" }).click()
    await page.getByPlaceholder("Password").first().fill(newPassword)
    await page.getByPlaceholder("Password").last().fill(newPassword)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Employee updated successfully")).toBeVisible()

    const employeePage = await openSignedOutPage(browser)
    await employeePage.goto("/login")
    await submitLoginForm(employeePage, email, oldPassword)
    await expect(
      employeePage.getByText("Incorrect email or password"),
    ).toBeVisible()
    await logInEmployee(employeePage, email, newPassword)
  })

  test("Employees cannot be deleted", async ({ page }) => {
    const email = randomEmail()
    await createEmployee({ email, password: randomPassword() })

    await page.goto("/employees")
    await findRowOnAnyTablePage(page, email)
    const employeeRow = page.getByRole("row").filter({ hasText: email })
    await employeeRow.getByRole("button").click()

    await expect(
      page.getByRole("menuitem", { name: "Edit Employee" }),
    ).toBeVisible()
    await expect(page.getByRole("menuitem", { name: /delete/i })).toHaveCount(0)
  })

  test("Cancel Employee creation", async ({ page }) => {
    await page.goto("/employees")

    await page.getByRole("button", { name: "Add Employee" }).click()
    await page.getByPlaceholder("Email").fill("test@example.com")

    await page.getByRole("button", { name: "Cancel" }).click()

    await expect(page.getByRole("dialog")).not.toBeVisible()
  })

  test("Email is required and must be valid", async ({ page }) => {
    await page.goto("/employees")

    await page.getByRole("button", { name: "Add Employee" }).click()

    await page.getByPlaceholder("Email").fill("invalid-email")
    await page.getByPlaceholder("Email").blur()

    await expect(page.getByText("Invalid email address")).toBeVisible()
  })

  test("Password must be at least 8 characters", async ({ page }) => {
    await page.goto("/employees")

    await page.getByRole("button", { name: "Add Employee" }).click()

    await page.getByPlaceholder("Email").fill(randomEmail())
    await page.getByPlaceholder("Password").first().fill("short")
    await page.getByPlaceholder("Password").last().fill("short")
    await page.getByRole("button", { name: "Save" }).click()

    await expect(
      page.getByText("Password must be at least 8 characters"),
    ).toBeVisible()
  })

  test("Passwords must match", async ({ page }) => {
    await page.goto("/employees")

    await page.getByRole("button", { name: "Add Employee" }).click()

    await page.getByPlaceholder("Email").fill(randomEmail())
    await page.getByPlaceholder("Password").first().fill(randomPassword())
    await page.getByPlaceholder("Password").last().fill("different12345")
    await page.getByPlaceholder("Password").last().blur()

    await expect(page.getByText("The passwords don't match")).toBeVisible()
  })
})

test.describe("Employees page access control", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("Non-administrator cannot access Employees page", async ({ page }) => {
    const email = randomEmail()
    const password = randomPassword()

    await createEmployee({ email, password })
    await logInEmployee(page, email, password)

    await page.goto("/employees")

    await expect(
      page.getByRole("heading", { name: "Employees" }),
    ).not.toBeVisible()
    await expect(page).not.toHaveURL(/\/employees/)
  })

  test("Administrator can access Employees page", async ({ page }) => {
    await logInEmployee(page, firstAdministrator, firstAdministratorPassword)

    await page.goto("/employees")

    await expect(page.getByRole("heading", { name: "Employees" })).toBeVisible()
  })
})

const openActions = async (page: Page, email: string) => {
  await findRowOnAnyTablePage(page, email)
  await page
    .getByRole("row")
    .filter({ hasText: email })
    .getByRole("button", { name: "Employee actions" })
    .click()
}

test.describe("Disabling, re-enabling, appointing and dismissing", () => {
  test("Disable and re-enable an Employee", async ({ page, browser }) => {
    const email = randomEmail()
    const password = randomPassword()
    await createEmployee({ email, password })
    await page.goto("/employees")
    await findRowOnAnyTablePage(page, email)
    const row = page.getByRole("row").filter({ hasText: email })

    await openActions(page, email)
    await page.getByRole("menuitem", { name: "Disable Employee" }).click()
    await expect(page.getByText("Employee disabled")).toBeVisible()
    await expect(row.getByText("Inactive")).toBeVisible()

    const employeePage = await openSignedOutPage(browser)
    await employeePage.goto("/login")
    await submitLoginForm(employeePage, email, password)
    await expect(
      employeePage.getByText("Incorrect email or password"),
    ).toBeVisible()

    await openActions(page, email)
    await page.getByRole("menuitem", { name: "Re-enable Employee" }).click()
    await expect(page.getByText("Employee re-enabled")).toBeVisible()
    await expect(row.getByText("Active")).toBeVisible()
    await logInEmployee(employeePage, email, password)
  })

  test("Appoint an Employee as Administrator and dismiss them", async ({
    page,
  }) => {
    const email = randomEmail()
    await createEmployee({ email, password: randomPassword() })
    await page.goto("/employees")
    await findRowOnAnyTablePage(page, email)
    const row = page.getByRole("row").filter({ hasText: email })

    await openActions(page, email)
    await page
      .getByRole("menuitem", { name: "Appoint as Administrator" })
      .click()
    await expect(
      page.getByText("Employee appointed as Administrator"),
    ).toBeVisible()
    await expect(row.getByText("Administrator")).toBeVisible()

    await openActions(page, email)
    await page
      .getByRole("menuitem", { name: "Dismiss as Administrator" })
      .click()
    await expect(page.getByText("Administrator dismissed")).toBeVisible()
    await expect(row.getByText("Administrator")).toHaveCount(0)
  })

  test("A refused change shows the reason", async ({ page }) => {
    const email = randomEmail()
    await createEmployee({
      email,
      password: randomPassword(),
      is_administrator: true,
    })
    // Only a race between two Administrators makes the server refuse this,
    // so stand in for its answer.
    await page.route("**/api/v1/employees/*", async (route) => {
      if (route.request().method() !== "PATCH") return route.fallback()
      await route.fulfill({
        status: 400,
        json: {
          detail: "The last Administrator cannot be dismissed or disabled",
        },
      })
    })
    await page.goto("/employees")

    await openActions(page, email)
    await page.getByRole("menuitem", { name: "Disable Employee" }).click()

    await expect(
      page.getByText("The last Administrator cannot be dismissed or disabled"),
    ).toBeVisible()
    await expect(page).toHaveURL(/\/employees/)
  })

  test("Own row offers no actions", async ({ browser }) => {
    const email = randomEmail()
    const password = randomPassword()
    await createEmployee({ email, password, is_administrator: true })
    const page = await openSignedOutPage(browser)
    await logInEmployee(page, email, password)
    await page.goto("/employees")
    await findRowOnAnyTablePage(page, email)

    const ownRow = page.getByRole("row").filter({ hasText: email })
    await expect(ownRow.getByText("You")).toBeVisible()
    await expect(
      ownRow.getByRole("button", { name: "Employee actions" }),
    ).toHaveCount(0)
  })
})

test.describe("Disabled Employee's session", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  for (const path of ["/", "/settings", "/employees"]) {
    test(`is returned to sign-in from ${path}`, async ({ page }) => {
      const email = randomEmail()
      const password = randomPassword()
      const employee = await createEmployee({
        email,
        password,
        is_administrator: path === "/employees",
      })
      await logInEmployee(page, email, password)

      await changeEmployee(employee.id, { is_active: false })
      await openPageUntilSignedOut(page, path)
      await expect(page.getByRole("button", { name: "Log In" })).toBeVisible()
    })
  }
})

test.describe("Dismissed Administrator", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("stays signed in and is taken off the Employees page", async ({
    page,
  }) => {
    const email = randomEmail()
    const password = randomPassword()
    const administrator = await createEmployee({
      email,
      password,
      is_administrator: true,
    })
    const other = randomEmail()
    await createEmployee({ email: other, password: randomPassword() })
    await logInEmployee(page, email, password)
    await page.goto("/employees")
    await findRowOnAnyTablePage(page, other)

    await changeEmployee(administrator.id, { is_administrator: false })

    // An action from the page they still have open is refused...
    await page
      .getByRole("row")
      .filter({ hasText: other })
      .getByRole("button", { name: "Employee actions" })
      .click()
    await page.getByRole("menuitem", { name: "Disable Employee" }).click()
    await expect(
      page.getByText("The Employee doesn't have enough privileges"),
    ).toBeVisible()

    // ...and they land on the dashboard, still signed in, without the
    // Administrator pages
    await page.waitForURL("/")
    await expect(page.getByTestId("employee-menu")).toContainText(email)
    await expect(page.getByRole("link", { name: "Employees" })).toHaveCount(0)

    await page.goto("/employees")
    await page.waitForURL("/")
    await expect(page.getByTestId("employee-menu")).toContainText(email)
  })
})
