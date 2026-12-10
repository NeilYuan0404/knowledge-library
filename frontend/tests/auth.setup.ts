import { test as setup } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { submitLoginForm } from "./utils/user.ts"

const authFile = "playwright/.auth/user.json"

setup("authenticate", async ({ page }) => {
  await page.goto("/login")
  await submitLoginForm(page, firstSuperuser, firstSuperuserPassword)
  await page.waitForURL("/")
  await page.context().storageState({ path: authFile })
})
