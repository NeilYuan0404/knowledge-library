import { expect, test } from "@playwright/test"
import {
  createEmployee,
  createWorkspace,
  publishDocument,
  removeFromWorkspace,
} from "./utils/accountsApi"
import { logInEmployee, openSignedOutPage } from "./utils/employee"
import { randomEmail, randomPassword } from "./utils/random"

// A word no other Document in the library contains, so a question matches
// only the Documents written around it
const uniqueWord = () => `w${Math.random().toString(36).slice(2)}`

test("An Employee asks a question and follows the citation to its Document", async ({
  browser,
}) => {
  const employee = { email: randomEmail(), password: randomPassword() }
  const outsider = { email: randomEmail(), password: randomPassword() }
  const { id: employeeId } = await createEmployee(employee)
  const { id: outsiderId } = await createEmployee(outsider)
  const readable = await createWorkspace(`Workspace ${uniqueWord()}`, [
    employeeId,
  ])
  const sealed = await createWorkspace(`Workspace ${uniqueWord()}`, [
    outsiderId,
  ])
  const word = uniqueWord()
  // Three Documents of one title: two the Employee can read, of which only
  // the first answers, and a better match they cannot read
  await publishDocument(employee, {
    workspace_id: readable.id,
    title: "Holidays",
    body: `Everyone gets ${word} days off.`,
  })
  await publishDocument(employee, {
    workspace_id: readable.id,
    title: "Holidays",
    body: "Public holidays follow the national calendar.",
  })
  await publishDocument(outsider, {
    workspace_id: sealed.id,
    title: "Holidays",
    body: `How many ${word} days off? Secret bonus days.`,
  })

  const page = await openSignedOutPage(browser)
  await logInEmployee(page, employee.email, employee.password)
  await page.getByRole("link", { name: "Conversations" }).click()
  await page.getByLabel("Question").fill(`How many ${word} days off?`)
  await page.getByRole("button", { name: "Ask" }).click()

  const answer = page.getByRole("region", { name: "Answer" })
  await expect(answer).toContainText(`Everyone gets ${word} days off.`)
  await expect(answer).not.toContainText("Secret")
  const sources = answer.getByRole("link")
  await expect(sources).toHaveCount(1)
  await sources.click()

  await expect(page.getByRole("heading", { name: "Holidays" })).toBeVisible()
  // The very Document cited, not another of its title
  await expect(page.getByText(`Everyone gets ${word} days off.`)).toBeVisible()
  await expect(page.getByText("national calendar")).toHaveCount(0)
})

test("A question no readable Document supports is answered with a refusal", async ({
  page,
}) => {
  await page.goto("/conversations")
  await page.getByLabel("Question").fill(`${uniqueWord()} ${uniqueWord()}?`)
  await page.getByRole("button", { name: "Ask" }).click()

  const answer = page.getByRole("region", { name: "Answer" })
  await expect(answer).toContainText(
    "None of the Documents you can read answer this question",
  )
  await expect(answer.getByRole("link")).toHaveCount(0)
})

test("Someone else's Conversation is not found", async ({ browser, page }) => {
  await page.goto("/conversations")
  await page.getByLabel("Question").fill("Who can see this?")
  await page.getByRole("button", { name: "Ask" }).click()
  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible()
  const conversationUrl = page.url()

  const other = { email: randomEmail(), password: randomPassword() }
  await createEmployee(other)
  const otherPage = await openSignedOutPage(browser)
  await logInEmployee(otherPage, other.email, other.password)
  await otherPage.goto(conversationUrl)

  await expect(otherPage.getByText("Conversation not found")).toBeVisible()
})

test("An Employee reopens a Conversation, asks a follow-up, and finds a lost Document unavailable", async ({
  browser,
}) => {
  const employee = { email: randomEmail(), password: randomPassword() }
  const { id: employeeId } = await createEmployee(employee)
  const workspace = await createWorkspace(`Workspace ${uniqueWord()}`, [
    employeeId,
  ])
  const word = uniqueWord()
  await publishDocument(employee, {
    workspace_id: workspace.id,
    title: "Holidays",
    body: `Everyone gets ${word} days off.`,
  })

  const page = await openSignedOutPage(browser)
  await logInEmployee(page, employee.email, employee.password)
  await page.getByRole("link", { name: "Conversations" }).click()
  await page.getByLabel("Question").fill(`How many ${word} days off?`)
  await page.getByRole("button", { name: "Ask" }).click()
  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible()

  // Away and back, through the list of the Employee's own Conversations
  await page.getByRole("link", { name: "Documents" }).click()
  await page.getByRole("link", { name: "Conversations" }).click()
  await page.getByRole("link", { name: `How many ${word} days off?` }).click()
  const answers = page.getByRole("region", { name: "Answer" })
  await expect(answers).toHaveCount(1)
  await expect(answers).toContainText(`Everyone gets ${word} days off.`)

  // Means nothing on its own: only the earlier question names the subject
  await page.getByLabel("Follow-up question").fill("And part-timers?")
  await page.getByRole("button", { name: "Ask" }).click()
  await expect(answers).toHaveCount(2)
  await expect(page.getByText("And part-timers?")).toBeVisible()
  await expect(answers.nth(1)).toContainText(`Everyone gets ${word} days off.`)
  await expect(page.getByLabel("Follow-up question")).toHaveValue("")

  // Once the Document cannot be read, the answers and cited title stay
  await removeFromWorkspace(workspace.id, employeeId)
  await page.reload()
  await expect(answers).toHaveCount(2)
  await expect(answers.first()).toContainText(`Everyone gets ${word} days off.`)
  await answers.first().getByRole("link", { name: "Holidays" }).click()
  await expect(page.getByText("Document not found")).toBeVisible()
  await expect(
    page.getByText("It may have been deleted, or you can no longer read it."),
  ).toBeVisible()
})
