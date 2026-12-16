import { expect, test } from "@playwright/test"
import { createEmployee, createWorkspace } from "./utils/accountsApi"
import { logInEmployee, openSignedOutPage } from "./utils/employee"
import { randomEmail, randomPassword } from "./utils/random"

const randomSuffix = () => Math.random().toString(36).substring(7)

test("An Employee publishes a Document that a colleague in the Workspace opens", async ({
  browser,
}) => {
  const publisher = { email: randomEmail(), password: randomPassword() }
  const colleague = { email: randomEmail(), password: randomPassword() }
  const { id: publisherId } = await createEmployee(publisher)
  const { id: colleagueId } = await createEmployee(colleague)
  const workspaceName = `Workspace ${randomSuffix()}`
  await createWorkspace(workspaceName, [publisherId, colleagueId])
  const title = `Onboarding ${randomSuffix()}`

  const page = await openSignedOutPage(browser)
  await logInEmployee(page, publisher.email, publisher.password)
  await page.getByRole("link", { name: "Documents", exact: true }).click()
  await page.getByRole("link", { name: "Publish Document" }).click()

  await page.getByRole("combobox", { name: "Workspace" }).click()
  await page.getByRole("option", { name: workspaceName }).click()
  await page.getByLabel("Title").fill(title)
  await page
    .getByLabel("Markdown")
    .fill(
      '# Welcome aboard\n\nRead **this** first.\n\n<script>window.pwned = true</script>\n\n<img src=x onerror="window.pwned = true">',
    )
  await page.getByRole("button", { name: "Publish" }).click()

  // The Document is readable at once, rendered, naming its publisher
  await expect(
    page.getByRole("heading", { name: "Welcome aboard" }),
  ).toBeVisible()
  await expect(page.getByRole("heading", { name: title })).toBeVisible()
  await expect(page.getByText("Published by Test Employee")).toBeVisible()
  await expect(page.locator("strong", { hasText: "this" })).toBeVisible()
  await expect(page.locator("article script, article img")).toHaveCount(0)
  expect(await page.evaluate(() => "pwned" in window)).toBe(false)

  const colleaguePage = await openSignedOutPage(browser)
  await logInEmployee(colleaguePage, colleague.email, colleague.password)
  await colleaguePage
    .getByRole("link", { name: "Documents", exact: true })
    .click()
  const row = colleaguePage.getByRole("row").filter({ hasText: title })
  await expect(row).toContainText(workspaceName)
  await expect(row).toContainText("Test Employee")
  await row.getByRole("link", { name: title }).click()
  await expect(
    colleaguePage.getByRole("heading", { name: "Welcome aboard" }),
  ).toBeVisible()
})

test("A Document from a Workspace one does not belong to cannot be opened", async ({
  browser,
}) => {
  const publisher = { email: randomEmail(), password: randomPassword() }
  const outsider = { email: randomEmail(), password: randomPassword() }
  const { id: publisherId } = await createEmployee(publisher)
  await createEmployee(outsider)
  await createWorkspace(`Workspace ${randomSuffix()}`, [publisherId])

  const page = await openSignedOutPage(browser)
  await logInEmployee(page, publisher.email, publisher.password)
  await page.goto("/documents/new")
  await page.getByRole("combobox", { name: "Workspace" }).click()
  await page.getByRole("option").first().click()
  await page.getByLabel("Title").fill("Private")
  await page.getByLabel("Markdown").fill("Only for us")
  await page.getByRole("button", { name: "Publish" }).click()
  await expect(page.getByRole("heading", { name: "Private" })).toBeVisible()
  const documentUrl = new URL(page.url()).pathname

  const outsiderPage = await openSignedOutPage(browser)
  await logInEmployee(outsiderPage, outsider.email, outsider.password)
  await outsiderPage.goto(documentUrl)
  await expect(outsiderPage.getByText("Document not found")).toBeVisible()
  await expect(outsiderPage.getByText("Only for us")).toHaveCount(0)
})
