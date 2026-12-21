import { expect, type Page, test } from "@playwright/test"
import { firstAdministrator, firstAdministratorPassword } from "./config.ts"
import {
  changeUser,
  createUser,
  createUsersPastFirstPage,
} from "./utils/accountsApi"
import { randomEmail, randomPassword } from "./utils/random"
import { findRowOnAnyTablePage } from "./utils/table"
import {
  logInUser,
  openPageUntilSignedOut,
  openSignedOutPage,
  submitLoginForm,
} from "./utils/user"

test("Users page is accessible and shows correct title", async ({ page }) => {
  await page.goto("/users")
  await expect(page.getByRole("heading", { name: "Users" })).toBeVisible()
  await expect(
    page.getByText("Manage User accounts and permissions"),
  ).toBeVisible()
})

test("Add User button is visible", async ({ page }) => {
  await page.goto("/users")
  await expect(page.getByRole("button", { name: "Add User" })).toBeVisible()
})

test("Users that fail to load can be retried", async ({ page }) => {
  await page.route("**/api/v1/users/?*", (route) =>
    route.fulfill({ status: 500, json: {} }),
  )
  await page.goto("/users")
  await expect(page.getByRole("alert")).toContainText(
    "Users could not be loaded",
    { timeout: 15_000 },
  )

  await page.unrouteAll()
  await page.getByRole("button", { name: "Try again" }).click()
  await findRowOnAnyTablePage(page, firstAdministrator)
})

test("An Administrator can open a User past the first 100", async ({
  page,
}) => {
  test.setTimeout(180_000)
  const email = randomEmail()
  await createUsersPastFirstPage({
    email,
    password: randomPassword(),
  })
  await page.goto("/users")
  await findRowOnAnyTablePage(page, email)
  await page
    .getByRole("row")
    .filter({ hasText: email })
    .getByRole("button", { name: "User actions" })
    .click()
  await expect(
    page.getByRole("menuitem", { name: "Disable User" }),
  ).toBeVisible()
})

test.describe("User management", () => {
  test("Create a new User successfully", async ({ page }) => {
    await page.goto("/users")

    const email = randomEmail()
    const password = randomPassword()
    const fullName = "Test User"

    await page.getByRole("button", { name: "Add User" }).click()

    await page.getByPlaceholder("Email").fill(email)
    await page.getByPlaceholder("Full name").fill(fullName)
    await page.getByPlaceholder("Password").first().fill(password)
    await page.getByPlaceholder("Password").last().fill(password)

    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("User created successfully")).toBeVisible()

    await expect(page.getByRole("dialog")).not.toBeVisible()

    await findRowOnAnyTablePage(page, email)
  })

  test("A created User can sign in with the initial password", async ({
    page,
    browser,
  }) => {
    const email = randomEmail()
    const password = randomPassword()

    await page.goto("/users")
    await page.getByRole("button", { name: "Add User" }).click()
    await page.getByPlaceholder("Email").fill(email)
    await page.getByPlaceholder("Password").first().fill(password)
    await page.getByPlaceholder("Password").last().fill(password)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("User created successfully")).toBeVisible()

    const userPage = await openSignedOutPage(browser)
    await logInUser(userPage, email, password)
    await expect(
      userPage.getByText("There are no Documents to read yet"),
    ).toBeVisible()
  })

  test("Create an Administrator", async ({ page }) => {
    await page.goto("/users")

    const email = randomEmail()
    const password = randomPassword()

    await page.getByRole("button", { name: "Add User" }).click()

    await page.getByPlaceholder("Email").fill(email)
    await page.getByPlaceholder("Password").first().fill(password)
    await page.getByPlaceholder("Password").last().fill(password)
    await page.getByLabel("Is Administrator?").check()
    await page.getByLabel("Is active?").check()

    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("User created successfully")).toBeVisible()

    await expect(page.getByRole("dialog")).not.toBeVisible()

    await findRowOnAnyTablePage(page, email)
    const userRow = page.getByRole("row").filter({ hasText: email })
    await expect(userRow.getByText("Administrator")).toBeVisible()
  })

  test("Edit a User successfully", async ({ page }) => {
    await page.goto("/users")

    const email = randomEmail()
    const password = randomPassword()
    const originalName = "Original Name"
    const updatedName = "Updated Name"

    await page.getByRole("button", { name: "Add User" }).click()
    await page.getByPlaceholder("Email").fill(email)
    await page.getByPlaceholder("Full name").fill(originalName)
    await page.getByPlaceholder("Password").first().fill(password)
    await page.getByPlaceholder("Password").last().fill(password)
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("User created successfully")).toBeVisible()
    await expect(page.getByRole("dialog")).not.toBeVisible()

    await findRowOnAnyTablePage(page, email)
    const userRow = page.getByRole("row").filter({ hasText: email })
    await userRow.getByRole("button").click()

    await page.getByRole("menuitem", { name: "Edit User" }).click()

    await page.getByPlaceholder("Full name").fill(updatedName)
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("User updated successfully")).toBeVisible()
    await findRowOnAnyTablePage(page, email)
    await expect(
      page.getByRole("row").filter({ hasText: email }).getByText(updatedName),
    ).toBeVisible()
  })

  test("Set a new password for a User", async ({ page, browser }) => {
    const email = randomEmail()
    const oldPassword = randomPassword()
    const newPassword = randomPassword()
    await createUser({ email, password: oldPassword })

    await page.goto("/users")
    await findRowOnAnyTablePage(page, email)
    const userRow = page.getByRole("row").filter({ hasText: email })
    await userRow.getByRole("button").click()
    await page.getByRole("menuitem", { name: "Edit User" }).click()
    await page.getByPlaceholder("Password").first().fill(newPassword)
    await page.getByPlaceholder("Password").last().fill(newPassword)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("User updated successfully")).toBeVisible()

    const userPage = await openSignedOutPage(browser)
    await userPage.goto("/login")
    await submitLoginForm(userPage, email, oldPassword)
    await expect(
      userPage.getByText("Incorrect email or password"),
    ).toBeVisible()
    await logInUser(userPage, email, newPassword)
  })

  test("Users cannot be deleted", async ({ page }) => {
    const email = randomEmail()
    await createUser({ email, password: randomPassword() })

    await page.goto("/users")
    await findRowOnAnyTablePage(page, email)
    const userRow = page.getByRole("row").filter({ hasText: email })
    await userRow.getByRole("button").click()

    await expect(
      page.getByRole("menuitem", { name: "Edit User" }),
    ).toBeVisible()
    await expect(page.getByRole("menuitem", { name: /delete/i })).toHaveCount(0)
  })

  test("Cancel User creation", async ({ page }) => {
    await page.goto("/users")

    await page.getByRole("button", { name: "Add User" }).click()
    await page.getByPlaceholder("Email").fill("test@example.com")

    await page.getByRole("button", { name: "Cancel" }).click()

    await expect(page.getByRole("dialog")).not.toBeVisible()
  })

  test("Email is required and must be valid", async ({ page }) => {
    await page.goto("/users")

    await page.getByRole("button", { name: "Add User" }).click()

    await page.getByPlaceholder("Email").fill("invalid-email")
    await page.getByPlaceholder("Email").blur()

    await expect(page.getByText("Invalid email address")).toBeVisible()
  })

  test("Password must be at least 8 characters", async ({ page }) => {
    await page.goto("/users")

    await page.getByRole("button", { name: "Add User" }).click()

    await page.getByPlaceholder("Email").fill(randomEmail())
    await page.getByPlaceholder("Password").first().fill("short")
    await page.getByPlaceholder("Password").last().fill("short")
    await page.getByRole("button", { name: "Save" }).click()

    await expect(
      page.getByText("Password must be at least 8 characters"),
    ).toBeVisible()
  })

  test("Passwords must match", async ({ page }) => {
    await page.goto("/users")

    await page.getByRole("button", { name: "Add User" }).click()

    await page.getByPlaceholder("Email").fill(randomEmail())
    await page.getByPlaceholder("Password").first().fill(randomPassword())
    await page.getByPlaceholder("Password").last().fill("different12345")
    await page.getByPlaceholder("Password").last().blur()

    await expect(page.getByText("The passwords don't match")).toBeVisible()
  })
})

test.describe("Users page access control", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("Non-administrator cannot access Users page", async ({ page }) => {
    const email = randomEmail()
    const password = randomPassword()

    await createUser({ email, password })
    await logInUser(page, email, password)

    await page.goto("/users")

    await expect(page.getByRole("heading", { name: "Users" })).not.toBeVisible()
    await expect(page).not.toHaveURL(/\/users/)
  })

  test("Administrator can access Users page", async ({ page }) => {
    await logInUser(page, firstAdministrator, firstAdministratorPassword)

    await page.goto("/users")

    await expect(page.getByRole("heading", { name: "Users" })).toBeVisible()
  })
})

const openActions = async (page: Page, email: string) => {
  await findRowOnAnyTablePage(page, email)
  await page
    .getByRole("row")
    .filter({ hasText: email })
    .getByRole("button", { name: "User actions" })
    .click()
}

test.describe("Disabling, re-enabling, appointing and dismissing", () => {
  test("Disable and re-enable a User", async ({ page, browser }) => {
    const email = randomEmail()
    const password = randomPassword()
    await createUser({ email, password })
    await page.goto("/users")
    await findRowOnAnyTablePage(page, email)
    const row = page.getByRole("row").filter({ hasText: email })

    await openActions(page, email)
    await page.getByRole("menuitem", { name: "Disable User" }).click()
    await expect(page.getByText("User disabled")).toBeVisible()
    await expect(row.getByText("Inactive")).toBeVisible()

    const userPage = await openSignedOutPage(browser)
    await userPage.goto("/login")
    await submitLoginForm(userPage, email, password)
    await expect(
      userPage.getByText("Incorrect email or password"),
    ).toBeVisible()

    await openActions(page, email)
    await page.getByRole("menuitem", { name: "Re-enable User" }).click()
    await expect(page.getByText("User re-enabled")).toBeVisible()
    await expect(row.getByText("Active")).toBeVisible()
    await logInUser(userPage, email, password)
  })

  test("Appoint a User as Administrator and dismiss them", async ({ page }) => {
    const email = randomEmail()
    await createUser({ email, password: randomPassword() })
    await page.goto("/users")
    await findRowOnAnyTablePage(page, email)
    const row = page.getByRole("row").filter({ hasText: email })

    await openActions(page, email)
    await page
      .getByRole("menuitem", { name: "Appoint as Administrator" })
      .click()
    await expect(
      page.getByText("User appointed as Administrator"),
    ).toBeVisible()
    await findRowOnAnyTablePage(page, email)
    await expect(row.getByText("Administrator")).toBeVisible()

    await openActions(page, email)
    await page
      .getByRole("menuitem", { name: "Dismiss as Administrator" })
      .click()
    await expect(page.getByText("Administrator dismissed")).toBeVisible()
    await findRowOnAnyTablePage(page, email)
    await expect(row.getByText("Administrator")).toHaveCount(0)
  })

  test("A refused change shows the reason", async ({ page }) => {
    const email = randomEmail()
    await createUser({
      email,
      password: randomPassword(),
      is_administrator: true,
    })
    // Only a race between two Administrators makes the server refuse this,
    // so stand in for its answer.
    await page.route("**/api/v1/users/*", async (route) => {
      if (route.request().method() !== "PATCH") return route.fallback()
      await route.fulfill({
        status: 400,
        json: {
          detail: "The last Administrator cannot be dismissed or disabled",
        },
      })
    })
    await page.goto("/users")

    await openActions(page, email)
    await page.getByRole("menuitem", { name: "Disable User" }).click()

    await expect(
      page.getByText("The last Administrator cannot be dismissed or disabled"),
    ).toBeVisible()
    await expect(page).toHaveURL(/\/users/)
  })

  test("Own row offers no actions", async ({ browser }) => {
    const email = randomEmail()
    const password = randomPassword()
    await createUser({ email, password, is_administrator: true })
    const page = await openSignedOutPage(browser)
    await logInUser(page, email, password)
    await page.goto("/users")
    await findRowOnAnyTablePage(page, email)

    const ownRow = page.getByRole("row").filter({ hasText: email })
    await expect(ownRow.getByText("You")).toBeVisible()
    await expect(
      ownRow.getByRole("button", { name: "User actions" }),
    ).toHaveCount(0)
  })
})

test.describe("Disabled User's session", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  for (const path of ["/", "/settings", "/users"]) {
    test(`is returned to sign-in from ${path}`, async ({ page }) => {
      const email = randomEmail()
      const password = randomPassword()
      const user = await createUser({
        email,
        password,
        is_administrator: path === "/users",
      })
      await logInUser(page, email, password)

      await changeUser(user.id, { is_active: false })
      await openPageUntilSignedOut(page, path)
      await expect(page.getByRole("button", { name: "Log In" })).toBeVisible()
    })
  }
})

test.describe("Dismissed Administrator", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("stays signed in and is taken off the Users page", async ({ page }) => {
    const email = randomEmail()
    const password = randomPassword()
    const administrator = await createUser({
      email,
      password,
      is_administrator: true,
    })
    const other = randomEmail()
    await createUser({ email: other, password: randomPassword() })
    await logInUser(page, email, password)
    await page.goto("/users")
    await findRowOnAnyTablePage(page, other)

    await changeUser(administrator.id, { is_administrator: false })

    // An action from the page they still have open is refused...
    await page
      .getByRole("row")
      .filter({ hasText: other })
      .getByRole("button", { name: "User actions" })
      .click()
    await page.getByRole("menuitem", { name: "Disable User" }).click()
    await expect(
      page.getByText("The User doesn't have enough privileges"),
    ).toBeVisible()

    // ...and they land on Home, still signed in, without the
    // Administrator pages
    await page.waitForURL("/")
    await expect(page.getByTestId("user-menu")).toContainText(email)
    await expect(page.getByRole("link", { name: "Users" })).toHaveCount(0)

    await page.goto("/users")
    await page.waitForURL("/")
    await expect(page.getByTestId("user-menu")).toContainText(email)
  })
})
