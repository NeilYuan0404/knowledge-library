import { expect, test } from "@playwright/test"
import {
  createEmployee,
  createWorkspace,
  publishDocument,
  uploadDocument,
} from "./utils/accountsApi"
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

test("The publisher edits a Document in place; a colleague may not", async ({
  browser,
}) => {
  const publisher = { email: randomEmail(), password: randomPassword() }
  const colleague = { email: randomEmail(), password: randomPassword() }
  const { id: publisherId } = await createEmployee(publisher)
  const { id: colleagueId } = await createEmployee(colleague)
  const workspace = await createWorkspace(`Workspace ${randomSuffix()}`, [
    publisherId,
    colleagueId,
  ])
  const title = `Guide ${randomSuffix()}`
  const document = await publishDocument(publisher, {
    workspace_id: workspace.id,
    title,
    body: "# First draft",
  })

  const page = await openSignedOutPage(browser)
  await logInEmployee(page, publisher.email, publisher.password)
  await page.goto(`/documents/${document.id}`)
  await page.getByRole("link", { name: "Edit" }).click()

  await expect(page.getByLabel("Title")).toHaveValue(title)
  // An empty title is refused, and correcting it is enough to save
  await page.getByLabel("Title").fill("   ")
  await page.getByRole("button", { name: "Save" }).click()
  await expect(page.getByText("Title is required")).toBeVisible()
  await page.getByLabel("Title").fill(`${title} v2`)
  await expect(page.getByText("Title is required")).toHaveCount(0)
  await page.getByLabel("Markdown").fill("# Final version\n\nNow *accurate*.")
  await page.getByRole("button", { name: "Save" }).click()

  await expect(page).toHaveURL(`/documents/${document.id}`)
  await expect(page.getByRole("heading", { name: `${title} v2` })).toBeVisible()
  await expect(
    page.getByRole("heading", { name: "Final version" }),
  ).toBeVisible()
  await expect(page.getByText("Changed by Administrator")).toHaveCount(0)

  // A colleague reads the change but is offered neither edit nor delete
  const colleaguePage = await openSignedOutPage(browser)
  await logInEmployee(colleaguePage, colleague.email, colleague.password)
  await colleaguePage.goto(`/documents/${document.id}`)
  await expect(
    colleaguePage.getByRole("heading", { name: "Final version" }),
  ).toBeVisible()
  await expect(colleaguePage.getByRole("link", { name: "Edit" })).toHaveCount(0)
  await expect(
    colleaguePage.getByRole("button", { name: "Delete" }),
  ).toHaveCount(0)
  await colleaguePage.goto(`/documents/${document.id}/edit`)
  await expect(
    colleaguePage.getByText(
      "Only its publisher or an Administrator can edit this Document.",
    ),
  ).toBeVisible()
})

test("A failed load is not an empty library", async ({ browser }) => {
  const employee = { email: randomEmail(), password: randomPassword() }
  await createEmployee(employee)

  const page = await openSignedOutPage(browser)
  await page.route(/\/api\/v1\/workspaces\/mine/, (route) => route.abort())
  await page.route(/\/api\/v1\/documents\/?/, (route) => route.abort())
  await logInEmployee(page, employee.email, employee.password)

  const workspaces = page
    .getByRole("alert")
    .filter({ hasText: "Your Workspaces could not be loaded." })
  const documents = page
    .getByRole("alert")
    .filter({ hasText: "Documents could not be loaded." })
  await expect(workspaces).toBeVisible()
  await expect(documents).toBeVisible()
  await expect(page.getByText("You belong to no Workspace yet.")).toHaveCount(0)
  await expect(
    page.getByRole("heading", { name: "There are no Documents to read yet" }),
  ).toHaveCount(0)

  await page.unroute(/\/api\/v1\/workspaces\/mine/)
  await page.unroute(/\/api\/v1\/documents\/?/)
  await workspaces.getByRole("button", { name: "Try again" }).click()
  await documents.getByRole("button", { name: "Try again" }).click()
  await expect(page.getByText("You belong to no Workspace yet.")).toBeVisible()
  await expect(
    page.getByRole("heading", { name: "There are no Documents to read yet" }),
  ).toBeVisible()

  // A fresh visit, so a successful empty list is not already cached
  const publishPage = await openSignedOutPage(browser)
  await publishPage.route(/\/api\/v1\/workspaces\/mine/, (route) =>
    route.abort(),
  )
  await logInEmployee(publishPage, employee.email, employee.password)
  await publishPage.goto("/documents/new")
  const publish = publishPage
    .getByRole("alert")
    .filter({ hasText: "Workspaces could not be loaded." })
  await expect(publish).toBeVisible()
  await expect(publishPage.getByText("nowhere to publish")).toHaveCount(0)
  await publishPage.unroute(/\/api\/v1\/workspaces\/mine/)
  await publish.getByRole("button", { name: "Try again" }).click()
  await expect(publishPage.getByText("nowhere to publish")).toBeVisible()
})

test("An Employee can publish into a Workspace past the first hundred they belong to", async ({
  browser,
}) => {
  test.setTimeout(180_000)
  const employee = { email: randomEmail(), password: randomPassword() }
  const { id: employeeId } = await createEmployee(employee)
  const suffix = randomSuffix()
  const names = Array.from(
    { length: 101 },
    (_, index) => `Paged ${suffix} ${String(index).padStart(3, "0")}`,
  )
  for (const name of names) {
    await createWorkspace(name, [employeeId])
  }
  const lastName = names[100]

  const page = await openSignedOutPage(browser)
  await logInEmployee(page, employee.email, employee.password)
  await expect(page.getByText(lastName)).toBeVisible()
  await page.goto("/documents/new")
  await page.getByRole("combobox", { name: "Workspace" }).click()
  const option = page.getByRole("option", { name: lastName })
  await option.scrollIntoViewIfNeeded()
  await option.click()
  const title = `Past the page ${suffix}`
  await page.getByLabel("Title").fill(title)
  await page.getByLabel("Markdown").fill("Chosen from the second page")
  await page.getByRole("button", { name: "Publish" }).click()
  await expect(page.getByRole("heading", { name: title })).toBeVisible()
  await expect(page.getByText(lastName)).toBeVisible()
})

test("An Administrator edits another Employee's Document and is named, then deletes it after confirming", async ({
  page,
}) => {
  const publisher = { email: randomEmail(), password: randomPassword() }
  const { id: publisherId } = await createEmployee(publisher)
  // The Administrator does not belong to this Workspace
  const workspace = await createWorkspace(`Workspace ${randomSuffix()}`, [
    publisherId,
  ])
  const title = `Policy ${randomSuffix()}`
  const document = await publishDocument(publisher, {
    workspace_id: workspace.id,
    title,
    body: "# Old policy",
  })

  await page.goto(`/documents/${document.id}`)
  await page.getByRole("link", { name: "Edit" }).click()
  await page.getByLabel("Markdown").fill("# Corrected policy")
  await page.getByRole("button", { name: "Save" }).click()

  await expect(
    page.getByRole("heading", { name: "Corrected policy" }),
  ).toBeVisible()
  await expect(page.getByText("Published by Test Employee")).toBeVisible()
  await expect(page.getByText("Changed by Administrator")).toBeVisible()

  // Deleting asks first; cancelling keeps the Document
  await page.getByRole("button", { name: "Delete" }).click()
  const dialog = page.getByRole("dialog")
  await expect(dialog).toContainText(title)
  await dialog.getByRole("button", { name: "Cancel" }).click()
  await expect(page.getByRole("heading", { name: title })).toBeVisible()

  await page.getByRole("button", { name: "Delete" }).click()
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click()
  await expect(page).toHaveURL("/documents")
  await expect(page.getByRole("link", { name: title })).toHaveCount(0)
  await page.goto(`/documents/${document.id}`)
  await expect(page.getByText("Document not found")).toBeVisible()
})

// A one-page PDF, ending in a byte that would show any re-encoding
const PDF = Buffer.concat([
  Buffer.from(
    "%PDF-1.4\n1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj\n" +
      "2 0 obj <</Type /Pages /Kids [3 0 R] /Count 1>> endobj\n" +
      "3 0 obj <</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]>> endobj\n" +
      "trailer <</Root 1 0 R>>\n%%EOF\n",
  ),
  Buffer.from([0xff, 0x00]),
])

test("An Employee uploads a PDF that a colleague in the Workspace opens as it was", async ({
  browser,
}) => {
  const publisher = { email: randomEmail(), password: randomPassword() }
  const colleague = { email: randomEmail(), password: randomPassword() }
  const { id: publisherId } = await createEmployee(publisher)
  const { id: colleagueId } = await createEmployee(colleague)
  const workspaceName = `Workspace ${randomSuffix()}`
  await createWorkspace(workspaceName, [publisherId, colleagueId])
  const title = `Annual report ${randomSuffix()}`

  const page = await openSignedOutPage(browser)
  await logInEmployee(page, publisher.email, publisher.password)
  await page.goto("/documents/new")
  await page.getByRole("tab", { name: "Upload PDF or .docx" }).click()
  await page.getByRole("combobox", { name: "Workspace" }).click()
  await page.getByRole("option", { name: workspaceName }).click()

  // A legacy .doc is refused, naming what can be uploaded
  await page.getByLabel("File").setInputFiles({
    name: "notes.doc",
    mimeType: "application/msword",
    buffer: Buffer.from([0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]),
  })
  await expect(page.getByLabel("Title")).toHaveValue("notes")
  await page.getByRole("button", { name: "Upload" }).click()
  await expect(
    page.getByText("Only PDF and .docx files can be uploaded"),
  ).toBeVisible()

  await page.getByLabel("File").setInputFiles({
    name: "Annual report 2026.pdf",
    mimeType: "application/pdf",
    buffer: PDF,
  })
  await page.getByLabel("Title").fill(title)
  await page.getByRole("button", { name: "Upload" }).click()

  await expect(page.getByRole("heading", { name: title })).toBeVisible()
  await expect(page.getByText("Annual report 2026.pdf")).toBeVisible()
  await expect(page.getByText("Published by Test Employee")).toBeVisible()
  await expect(page.getByRole("button", { name: "Delete" })).toBeVisible()

  const colleaguePage = await openSignedOutPage(browser)
  await logInEmployee(colleaguePage, colleague.email, colleague.password)
  await colleaguePage
    .getByRole("link", { name: "Documents", exact: true })
    .click()
  const row = colleaguePage.getByRole("row").filter({ hasText: title })
  await expect(row).toContainText(workspaceName)
  await row.getByRole("link", { name: title }).click()

  const downloading = colleaguePage.waitForEvent("download")
  await colleaguePage.getByRole("button", { name: "Download original" }).click()
  const download = await downloading
  expect(download.suggestedFilename()).toBe("Annual report 2026.pdf")
  const stream = await download.createReadStream()
  const chunks: Buffer[] = []
  for await (const chunk of stream) chunks.push(chunk as Buffer)
  expect(Buffer.concat(chunks).equals(PDF)).toBe(true)
})

const readDownload = async (download: import("@playwright/test").Download) => {
  const chunks: Buffer[] = []
  for await (const chunk of await download.createReadStream())
    chunks.push(chunk as Buffer)
  return Buffer.concat(chunks)
}

test("The publisher retitles and replaces an upload; a colleague gets only the new file", async ({
  browser,
}) => {
  const publisher = { email: randomEmail(), password: randomPassword() }
  const colleague = { email: randomEmail(), password: randomPassword() }
  const { id: publisherId } = await createEmployee(publisher)
  const { id: colleagueId } = await createEmployee(colleague)
  const workspace = await createWorkspace(`Workspace ${randomSuffix()}`, [
    publisherId,
    colleagueId,
  ])
  const document = await uploadDocument(publisher, {
    workspace_id: workspace.id,
    title: `Report ${randomSuffix()}`,
    file: new File([PDF], "Report 2025.pdf", { type: "application/pdf" }),
  })
  const replacement = Buffer.concat([PDF, Buffer.from("% 2026\n")])
  const title = `Report 2026 ${randomSuffix()}`

  const page = await openSignedOutPage(browser)
  await logInEmployee(page, publisher.email, publisher.password)
  await page.goto(`/documents/${document.id}`)
  await page.getByRole("link", { name: "Edit" }).click()
  // Its content is replaced, never edited here
  await expect(page.getByLabel("Markdown")).toHaveCount(0)
  await expect(page.getByText("Currently Report 2025.pdf")).toBeVisible()

  // A refused file changes neither the file nor the title
  await page.getByLabel("Title").fill(title)
  await page.getByLabel("Replace the file").setInputFiles({
    name: "notes.doc",
    mimeType: "application/msword",
    buffer: Buffer.from([0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]),
  })
  await page.getByRole("button", { name: "Save" }).click()
  await expect(
    page.getByText("Only PDF and .docx files can be uploaded"),
  ).toBeVisible()

  await page.getByLabel("Replace the file").setInputFiles({
    name: "Report 2026.pdf",
    mimeType: "application/pdf",
    buffer: replacement,
  })
  await page.getByRole("button", { name: "Save" }).click()
  await expect(page.getByRole("heading", { name: title })).toBeVisible()
  await expect(page.getByText("Report 2026.pdf")).toBeVisible()
  await expect(page.getByText("Report 2025.pdf")).toHaveCount(0)

  const colleaguePage = await openSignedOutPage(browser)
  await logInEmployee(colleaguePage, colleague.email, colleague.password)
  await colleaguePage.goto(`/documents/${document.id}`)
  await expect(
    colleaguePage.getByRole("heading", { name: title }),
  ).toBeVisible()
  // Only the publisher or an Administrator changes it
  await expect(colleaguePage.getByRole("link", { name: "Edit" })).toHaveCount(0)
  const downloading = colleaguePage.waitForEvent("download")
  await colleaguePage.getByRole("button", { name: "Download original" }).click()
  const download = await downloading
  expect(download.suggestedFilename()).toBe("Report 2026.pdf")
  expect((await readDownload(download)).equals(replacement)).toBe(true)

  // Deleting it deletes the file too
  await page.getByRole("button", { name: "Delete" }).click()
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click()
  await expect(page).toHaveURL("/documents")
  await colleaguePage.reload()
  await expect(colleaguePage.getByText("Document not found")).toBeVisible()
})
