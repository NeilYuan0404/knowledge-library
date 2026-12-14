import { expect, type Page, test } from "@playwright/test"
import { firstAdministrator, firstAdministratorPassword } from "./config.ts"
import { createEmployee } from "./utils/accountsApi.ts"
import {
  logInEmployee,
  openPageUntilSignedOut,
  submitLoginForm,
} from "./utils/employee.ts"
import { randomEmail, randomPassword } from "./utils/random.ts"

test.use({ storageState: { cookies: [], origins: [] } })

const verifyInput = async (page: Page, testId: string) => {
  const input = page.getByTestId(testId)
  await expect(input).toBeVisible()
  await expect(input).toHaveText("")
  await expect(input).toBeEditable()
}

test("Inputs are visible, empty and editable", async ({ page }) => {
  await page.goto("/login")

  await verifyInput(page, "email-input")
  await verifyInput(page, "password-input")
})

test("Log In button is visible", async ({ page }) => {
  await page.goto("/login")

  await expect(page.getByRole("button", { name: "Log In" })).toBeVisible()
})

for (const path of [
  "/signup",
  "/recover-password",
  "/reset-password?token=abc",
  "/items",
]) {
  test(`${path} does not exist`, async ({ page }) => {
    await page.goto(path)

    await expect(page.getByTestId("not-found")).toBeVisible()
  })
}

test("Log in with valid email and password ", async ({ page }) => {
  await page.goto("/login")

  await submitLoginForm(page, firstAdministrator, firstAdministratorPassword)

  await page.waitForURL("/")

  await expect(
    page.getByText("Welcome back, nice to see you again!"),
  ).toBeVisible()
})

test("Log in with invalid email", async ({ page }) => {
  await page.goto("/login")

  await submitLoginForm(page, "invalidemail", firstAdministratorPassword)

  await expect(page.getByText("Invalid email address")).toBeVisible()
})

test("Log in with invalid password", async ({ page }) => {
  const password = randomPassword()

  await page.goto("/login")
  await submitLoginForm(page, firstAdministrator, password)

  await expect(page.getByText("Incorrect email or password")).toBeVisible()
})

test("Log in with unknown email shows the same error", async ({ page }) => {
  await page.goto("/login")
  await submitLoginForm(page, randomEmail(), firstAdministratorPassword)

  await expect(page.getByText("Incorrect email or password")).toBeVisible()
})

test("Disabled Employee cannot log in and sees the same error", async ({
  page,
}) => {
  const email = randomEmail()
  const password = randomPassword()
  await createEmployee({ email, password, is_active: false })

  await page.goto("/login")
  await submitLoginForm(page, email, password)

  await expect(page.getByText("Incorrect email or password")).toBeVisible()
})

test("Session survives a page reload", async ({ page }) => {
  await logInEmployee(page, firstAdministrator, firstAdministratorPassword)

  await page.reload()

  await expect(page).toHaveURL("/")
  await expect(page.getByTestId("employee-menu")).toContainText(
    firstAdministrator,
  )
})

test("Next Employee to log in does not see the previous Employee's data", async ({
  page,
}) => {
  const email = randomEmail()
  const password = randomPassword()
  await createEmployee({ email, password })
  await logInEmployee(page, firstAdministrator, firstAdministratorPassword)
  await expect(page.getByRole("link", { name: "Employees" })).toBeVisible()
  await page.getByTestId("employee-menu").click()
  await page.getByRole("menuitem", { name: "Log out" }).click()
  await page.waitForURL("/login")

  // Keep the new Employee's own data from arriving, so anything shown is left over
  await page.route("**/api/v1/employees/me", () => {})
  await submitLoginForm(page, email, password)
  await page.waitForURL("/")

  await expect(page.getByRole("link", { name: "Dashboard" })).toBeVisible()
  await expect(page.getByText(firstAdministrator)).toHaveCount(0)
  await expect(page.getByRole("link", { name: "Employees" })).toHaveCount(0)
})

test("Successful log out", async ({ page }) => {
  await page.goto("/login")

  await submitLoginForm(page, firstAdministrator, firstAdministratorPassword)

  await page.waitForURL("/")

  await expect(
    page.getByText("Welcome back, nice to see you again!"),
  ).toBeVisible()

  await page.getByTestId("employee-menu").click()
  await page.getByRole("menuitem", { name: "Log out" }).click()
  await page.waitForURL("/login")
})

test("Logged-out Employee cannot access protected routes", async ({ page }) => {
  await page.goto("/login")

  await submitLoginForm(page, firstAdministrator, firstAdministratorPassword)

  await page.waitForURL("/")

  await expect(
    page.getByText("Welcome back, nice to see you again!"),
  ).toBeVisible()

  await page.getByTestId("employee-menu").click()
  await page.getByRole("menuitem", { name: "Log out" }).click()
  await page.waitForURL("/login")

  await page.goto("/settings")
  await page.waitForURL("/login")
})

test("Redirects to /login when token is wrong", async ({ page }) => {
  await page.goto("/login")
  await page.evaluate(() => {
    localStorage.setItem("access_token", "invalid_token")
  })
  await openPageUntilSignedOut(page, "/settings")
  await expect(page).toHaveURL("/login")
})
