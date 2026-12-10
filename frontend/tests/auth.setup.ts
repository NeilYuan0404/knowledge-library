import { test as setup } from "@playwright/test"
import { firstAdministrator, firstAdministratorPassword } from "./config.ts"
import { submitLoginForm } from "./utils/employee.ts"

const authFile = "playwright/.auth/administrator.json"

setup("authenticate", async ({ page }) => {
  await page.goto("/login")
  await submitLoginForm(page, firstAdministrator, firstAdministratorPassword)
  await page.waitForURL("/")
  await page.context().storageState({ path: authFile })
})
