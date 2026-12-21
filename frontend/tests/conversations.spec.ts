import { expect, type Page, test } from "@playwright/test"
import {
  askQuestions,
  createUser,
  createWorkspace,
  publishDocument,
  removeFromWorkspace,
} from "./utils/accountsApi"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser, openSignedOutPage } from "./utils/user"

// A word no other Document in the library contains, so a question matches
// only the Documents written around it
const uniqueWord = () => `w${Math.random().toString(36).slice(2)}`

// Home has a Question field too, so wait until it is gone
const openConversations = async (page: Page) => {
  await page.getByRole("link", { name: "Conversations" }).click()
  await expect(
    page.getByRole("heading", { name: "Your Conversations" }),
  ).toBeVisible()
}

test("A User asks a question and follows the citation to its Document", async ({
  browser,
}) => {
  const user = { email: randomEmail(), password: randomPassword() }
  const outsider = { email: randomEmail(), password: randomPassword() }
  const { id: userId } = await createUser(user)
  const { id: outsiderId } = await createUser(outsider)
  const readable = await createWorkspace(`Workspace ${uniqueWord()}`, [userId])
  const sealed = await createWorkspace(`Workspace ${uniqueWord()}`, [
    outsiderId,
  ])
  const word = uniqueWord()
  // Three Documents of one title: two the User can read, of which only
  // the first answers, and a better match they cannot read
  await publishDocument(user, {
    workspace_id: readable.id,
    title: "Holidays",
    body: `Everyone gets ${word} days off.`,
  })
  await publishDocument(user, {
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
  await logInUser(page, user.email, user.password)
  await openConversations(page)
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
  await createUser(other)
  const otherPage = await openSignedOutPage(browser)
  await logInUser(otherPage, other.email, other.password)
  await otherPage.goto(conversationUrl)

  await expect(otherPage.getByText("Conversation not found")).toBeVisible()
})

test("A User reopens a Conversation, asks a follow-up, and finds a lost Document unavailable", async ({
  browser,
}) => {
  const user = { email: randomEmail(), password: randomPassword() }
  const { id: userId } = await createUser(user)
  const workspace = await createWorkspace(`Workspace ${uniqueWord()}`, [userId])
  const word = uniqueWord()
  await publishDocument(user, {
    workspace_id: workspace.id,
    title: "Holidays",
    body: `Everyone gets ${word} days off.`,
  })

  const page = await openSignedOutPage(browser)
  await logInUser(page, user.email, user.password)
  await openConversations(page)
  await page.getByLabel("Question").fill(`How many ${word} days off?`)
  await page.getByRole("button", { name: "Ask" }).click()
  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible()

  // Away and back, through the list of the User's own Conversations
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
  await removeFromWorkspace(workspace.id, userId)
  await page.reload()
  await expect(answers).toHaveCount(2)
  await expect(answers.first()).toContainText(`Everyone gets ${word} days off.`)
  await answers.first().getByRole("link", { name: "Holidays" }).click()
  await expect(page.getByText("Document not found")).toBeVisible()
  await expect(
    page.getByText("It may have been deleted, or you can no longer read it."),
  ).toBeVisible()
})

test("A Conversation that fails to load can be tried again", async ({
  page,
}) => {
  await page.goto("/conversations")
  await page.getByLabel("Question").fill("Will this load again?")
  await page.getByRole("button", { name: "Ask" }).click()
  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible()

  const conversationApi = "**/api/v1/conversations/*"
  await page.route(conversationApi, (route) => route.abort())
  await page.reload()

  // Shown only once the automatic retries are spent
  await expect(
    page.getByText("The Conversation could not be loaded."),
  ).toBeVisible()
  await page.unroute(conversationApi)
  await page.getByRole("button", { name: "Try again" }).click()

  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible()
})

test("A list of Conversations that fails to load leaves asking possible and can be tried again", async ({
  page,
}) => {
  const question = `Is ${uniqueWord()} listed?`
  await page.goto("/conversations")
  await page.getByLabel("Question").fill(question)
  await page.getByRole("button", { name: "Ask" }).click()
  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible()

  const conversationsApi = "**/api/v1/conversations/?*"
  await page.route(conversationsApi, (route) => route.abort())
  await page.goto("/conversations")

  // Shown only once the automatic retries are spent
  await expect(
    page.getByText("Your Conversations could not be loaded."),
  ).toBeVisible()
  await expect(page.getByLabel("Question")).toBeVisible()
  await expect(page.getByText("You have not asked anything yet.")).toHaveCount(
    0,
  )

  await page.unroute(conversationsApi)
  await page.getByLabel("Question").fill("Not asked yet")
  await page.getByRole("button", { name: "Try again" }).click()
  await expect(page.getByRole("link", { name: question })).toBeVisible()
  await expect(page.getByLabel("Question")).toHaveValue("Not asked yet")
})

test("A User loads Conversations past the first hundred, retrying what fails", async ({
  browser,
}) => {
  test.setTimeout(120_000)
  const user = { email: randomEmail(), password: randomPassword() }
  await createUser(user)
  await askQuestions(
    user,
    Array.from({ length: 101 }, (_, index) => `Paged ${index}?`),
  )

  const page = await openSignedOutPage(browser)
  await logInUser(page, user.email, user.password)
  await openConversations(page)
  const titles = page.getByRole("listitem").getByRole("link", { name: "Paged" })
  await expect(titles).toHaveCount(100)

  // A later page that fails keeps the Conversations already loaded
  const conversationsApi = "**/api/v1/conversations/?*"
  await page.route(conversationsApi, (route) => route.abort())
  const more = page.getByRole("button", { name: "Show more Conversations" })
  await more.click()
  const moreFailed = page
    .getByRole("alert")
    .filter({ hasText: "More Conversations could not be loaded." })
  await expect(moreFailed).toBeVisible()
  await expect(titles).toHaveCount(100)

  await page.unroute(conversationsApi)
  await moreFailed.getByRole("button", { name: "Try again" }).click()
  await expect(titles).toHaveCount(101)
  await expect(more).toHaveCount(0)
})

test("An answer is plain text, and New question returns to Conversations", async ({
  browser,
}) => {
  const user = { email: randomEmail(), password: randomPassword() }
  const { id: userId } = await createUser(user)
  const workspace = await createWorkspace(`Workspace ${uniqueWord()}`, [userId])
  const word = uniqueWord()
  await publishDocument(user, {
    workspace_id: workspace.id,
    title: "Holidays",
    body: `Everyone gets **${word}** days off, <b>paid</b>.`,
  })

  const page = await openSignedOutPage(browser)
  await logInUser(page, user.email, user.password)
  await openConversations(page)
  await page.getByLabel("Question").fill(`How many ${word} days off?`)
  await page.getByRole("button", { name: "Ask" }).click()

  await expect(
    page.getByRole("heading", { name: `How many ${word} days off?` }),
  ).toBeVisible()
  await expect(page.getByRole("region", { name: "Answer" })).toContainText(
    `Everyone gets **${word}** days off, <b>paid</b>.`,
  )

  await page.getByRole("link", { name: "New question" }).click()
  await expect(page).toHaveURL("/conversations")
  await expect(
    page.getByRole("heading", { name: "Ask a question" }),
  ).toBeVisible()
})
