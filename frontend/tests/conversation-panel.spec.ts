import { expect, type Page, test } from "@playwright/test"
import {
  askQuestions,
  createWorkspace,
  publishDocument,
  removeFromWorkspace,
} from "./utils/accountsApi.ts"
import {
  answers,
  ask,
  followUp,
  newUser,
  panel,
  question,
  robot,
  signIn,
  submit,
} from "./utils/conversationPanel.ts"
import {
  logInUser,
  logOutUser,
  openAccountMenu,
  openSignedOutPage,
  submitLoginForm,
} from "./utils/user.ts"

// A word no other Document in the library contains, so a question matches
// only the Documents written around it
const uniqueWord = () => `w${Math.random().toString(36).slice(2)}`

/** The middle has loaded, and has nothing to ask with and no history. */
const expectOnlyBrowsing = async (page: Page) => {
  const middle = page.getByRole("main")
  await expect(middle.getByRole("heading").first()).toBeVisible()
  await expect(middle.getByLabel(/question/i)).toHaveCount(0)
  await expect(middle.getByText("Your Conversations")).toHaveCount(0)
}

/** A User who can read one Document, which answers questions with its word. */
const newReader = async () => {
  const user = await newUser()
  const workspace = await createWorkspace(`Workspace ${uniqueWord()}`, [
    user.id,
  ])
  const word = uniqueWord()
  const document = await publishDocument(user, {
    workspace_id: workspace.id,
    title: "Holidays",
    body: `Everyone gets **${word}** days off, <b>paid</b>.`,
  })
  return { user, workspace, word, document }
}

test("A User asks and follows up in the panel without leaving the page", async ({
  browser,
}) => {
  const { user, workspace, word, document } = await newReader()
  // Two more of the same title: one that does not answer, and a better match
  // that the User cannot read
  await publishDocument(user, {
    workspace_id: workspace.id,
    title: "Holidays",
    body: "Public holidays follow the national calendar.",
  })
  const outsider = await newUser()
  const sealed = await createWorkspace(`Workspace ${uniqueWord()}`, [
    outsider.id,
  ])
  await publishDocument(outsider, {
    workspace_id: sealed.id,
    title: "Holidays",
    body: `How many ${word} days off? Secret bonus days.`,
  })
  const page = await signIn(browser, user)
  await page.getByRole("link", { name: "Documents", exact: true }).click()

  await robot(page).click()
  await ask(page, `How many ${word} days off?`)

  await expect(
    panel(page).getByRole("heading", { name: `How many ${word} days off?` }),
  ).toBeVisible()
  // Plain text: the answer is not trusted markup
  await expect(answers(page)).toContainText(
    `Everyone gets **${word}** days off, <b>paid</b>.`,
  )
  await expect(answers(page)).not.toContainText("Secret")
  await expect(answers(page).getByRole("link")).toHaveCount(1)
  await expect(page).toHaveURL("/documents")

  // Means nothing on its own: only the earlier question names the subject
  await followUp(page).fill("And part-timers?")
  await submit(page)
  await expect(answers(page)).toHaveCount(2)
  await expect(answers(page).nth(1)).toContainText(word)
  await expect(followUp(page)).toHaveValue("")
  await expect(page).toHaveURL("/documents")

  // A Source opens beside the panel, which stays as it was
  await answers(page).first().getByRole("link", { name: "Holidays" }).click()
  await expect(page).toHaveURL(`/documents/${document.id}`)
  await expect(
    page.getByRole("main").getByRole("heading", { name: "Holidays" }),
  ).toBeVisible()
  await expectOnlyBrowsing(page)
  await expect(answers(page)).toHaveCount(2)
})

test("A question no readable Document supports is refused, with no Sources", async ({
  browser,
}) => {
  const page = await signIn(browser, await newUser())
  await robot(page).click()
  await ask(page, `${uniqueWord()} ${uniqueWord()}?`)

  await expect(answers(page)).toContainText(
    "None of the Documents you can read answer this question",
  )
  await expect(answers(page).getByRole("link")).toHaveCount(0)
  await expect(panel(page).getByText("Sources")).toHaveCount(0)
})

test("The robot is on every signed-in page, and an open panel stays open between them, the only place to ask", async ({
  page,
  browser,
}) => {
  const signedOut = await openSignedOutPage(browser)
  await signedOut.goto("/login")
  await expect(signedOut.getByRole("button", { name: "Log In" })).toBeVisible()
  await expect(
    signedOut.getByRole("button", { name: "Conversation" }),
  ).toHaveCount(0)
  await expect(panel(signedOut)).toHaveCount(0)

  await page.goto("/")
  await robot(page).click()
  await expect(robot(page)).toHaveAttribute("aria-expanded", "true")
  for (const name of ["Documents", "Workspaces", "Users", "Home"]) {
    await page
      .getByRole("banner")
      .getByRole("link", { name, exact: true })
      .click()
    await expect(
      page.getByRole("navigation").locator('[aria-current="page"]'),
    ).toHaveAccessibleName(name)
    await expect(robot(page)).toBeVisible()
    await expect(panel(page)).toBeVisible()
    await expectOnlyBrowsing(page)
  }
  await openAccountMenu(page)
  await page.getByRole("menuitem", { name: "User Settings" }).click()
  await expect(page).toHaveURL("/settings")
  await expect(panel(page)).toBeVisible()
  await expectOnlyBrowsing(page)

  await robot(page).click()
  await expect(panel(page)).toBeHidden()
  await expect(robot(page)).toHaveAttribute("aria-expanded", "false")
})

test("Open or closed is remembered in this browser for each User", async ({
  browser,
}) => {
  const [first, second] = [await newUser(), await newUser()]
  const page = await signIn(browser, first)
  await expect(robot(page)).toBeVisible()
  await expect(panel(page)).toBeHidden()

  await robot(page).click()
  await expect(question(page)).toBeVisible()
  await page.reload()
  await expect(question(page)).toBeVisible()

  await logOutUser(page)
  await logInUser(page, second.email, second.password)
  await expect(robot(page)).toBeVisible()
  await expect(panel(page)).toBeHidden()

  await logOutUser(page)
  await logInUser(page, first.email, first.password)
  await expect(question(page)).toBeVisible()
  await robot(page).click()

  await logOutUser(page)
  await logInUser(page, first.email, first.password)
  await expect(robot(page)).toBeVisible()
  await expect(panel(page)).toBeHidden()
})

test("The current Conversation is kept through closing, New question, and another computer", async ({
  browser,
}) => {
  const user = await newUser()
  const page = await signIn(browser, user)
  await robot(page).click()
  await ask(page, "Where do I park?")
  const asked = (on: Page) =>
    panel(on).getByRole("heading", { name: "Where do I park?" })

  await robot(page).click()
  await expect(panel(page)).toBeHidden()
  await robot(page).click()
  await expect(asked(page)).toBeVisible()

  const elsewhere = await signIn(browser, user)
  await robot(elsewhere).click()
  await expect(asked(elsewhere)).toBeVisible()

  // Emptied there, it stays on screen here until a refresh
  const saved = elsewhere.waitForResponse(
    (response) =>
      response.request().method() === "PUT" &&
      response.url().endsWith("/conversations/current"),
  )
  await panel(elsewhere).getByRole("button", { name: "New question" }).click()
  await expect(question(elsewhere)).toBeVisible()
  await expect(asked(elsewhere)).toHaveCount(0)
  expect((await saved).ok()).toBe(true)
  await robot(elsewhere).click()
  await robot(elsewhere).click()
  await expect(question(elsewhere)).toBeVisible()

  await expect(asked(page)).toBeVisible()
  await page.reload()
  await expect(question(page)).toBeVisible()
})

test("The form refuses an empty question and one too long", async ({
  browser,
}) => {
  const page = await signIn(browser, await newUser())
  await robot(page).click()
  await expect(
    panel(page).getByText(
      "Answered only from the Documents you can read, each one it uses cited. Only you can see this Conversation.",
    ),
  ).toBeVisible()

  await question(page).fill("   ")
  await submit(page)
  await expect(panel(page).getByText("Ask a question")).toBeVisible()

  await question(page).fill("x".repeat(4001))
  await submit(page)
  await expect(
    panel(page).getByText("A question can be at most 4000 characters"),
  ).toBeVisible()
  await expect(answers(page)).toHaveCount(0)

  await ask(page, "x".repeat(4000))
})

test("A question or follow-up that fails is kept, to be asked again", async ({
  browser,
}) => {
  const page = await signIn(browser, await newUser())
  await robot(page).click()
  const conversationsApi = "**/api/v1/conversations/**"
  const failAsking = () =>
    page.route(conversationsApi, (route) =>
      route.request().method() === "POST"
        ? route.fulfill({ status: 503, json: { detail: "Try again later." } })
        : route.continue(),
    )

  await failAsking()
  await question(page).fill("Where do I park?")
  await submit(page)
  await expect(page.getByText("Try again later.")).toBeVisible()
  await expect(question(page)).toHaveValue("Where do I park?")
  await page.unroute(conversationsApi)
  await submit(page)
  await expect(answers(page)).toHaveCount(1)

  await failAsking()
  await followUp(page).fill("And bicycles?")
  await submit(page)
  await expect(followUp(page)).toBeEnabled()
  await expect(followUp(page)).toHaveValue("And bicycles?")
  await page.unroute(conversationsApi)
  await submit(page)
  await expect(answers(page)).toHaveCount(2)
})

test("Closing the panel keeps a question being answered", async ({
  browser,
}) => {
  const page = await signIn(browser, await newUser())
  await robot(page).click()
  let answer = () => {}
  const held = new Promise<void>((resolve) => {
    answer = resolve
  })
  await page.route("**/api/v1/conversations/", async (route) => {
    await held
    await route.continue()
  })

  await question(page).fill("Where do I park?")
  await submit(page)
  await robot(page).click()
  await expect(panel(page)).toBeHidden()
  await robot(page).click()
  await expect(question(page)).toHaveValue("Where do I park?")
  answer()
  await expect(answers(page)).toHaveCount(1)
})

test("An answer that arrives after Log Out is not shown to the next User", async ({
  browser,
}) => {
  const [first, second] = [await newUser(), await newUser()]
  const page = await signIn(browser, first)
  await robot(page).click()
  let answer = () => {}
  const held = new Promise<void>((resolve) => {
    answer = resolve
  })
  await page.route("**/api/v1/conversations/", async (route) => {
    await held
    await route.continue()
  })
  await question(page).fill("Is this private?")
  await submit(page)

  // In the same document, where the first User's question is still pending
  await openAccountMenu(page)
  await page.getByRole("menuitem", { name: "Log Out" }).click()
  await submitLoginForm(page, second.email, second.password)
  await robot(page).click()
  await expect(question(page)).toBeVisible()
  const answered = page.waitForResponse("**/api/v1/conversations/")
  answer()
  await (await answered).finished()

  await question(page).fill("Mine")
  await expect(question(page)).toHaveValue("Mine")
  await expect(page.getByText("Is this private?")).toHaveCount(0)
  await page.reload()
  await expect(question(page)).toBeVisible()
})

test("A Conversation that cannot be opened is not found, and New question goes on", async ({
  browser,
}) => {
  const [first, second] = [await newUser(), await newUser()]
  const [theirs] = await askQuestions(first, ["Who can see this?"])
  const page = await signIn(browser, second)
  await page.route("**/api/v1/conversations/current", (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: { conversation_id: theirs.id } })
      : route.continue(),
  )
  await robot(page).click()

  await expect(panel(page).getByText("Conversation not found")).toBeVisible()
  await expect(
    panel(page).getByRole("button", { name: "Try again" }),
  ).toHaveCount(0)
  await panel(page).getByRole("button", { name: "New question" }).click()
  await ask(page, "Can I ask?")
})

test("A Conversation that fails to load can be tried again", async ({
  browser,
}) => {
  const page = await signIn(browser, await newUser())
  await robot(page).click()
  await ask(page, "Will this load again?")

  // Neither which Conversation is current, nor then the Conversation, loads
  for (const api of [
    "**/api/v1/conversations/current",
    /\/conversations\/[0-9a-f-]{36}$/,
  ]) {
    await page.route(api, (route) => route.abort())
    await page.reload()
    // Shown only once the automatic retry is spent
    await expect(
      panel(page).getByText("The Conversation could not be loaded."),
    ).toBeVisible()
    await expect(question(page)).toHaveCount(0)
    await page.unroute(api)
    await panel(page).getByRole("button", { name: "Try again" }).click()
    await expect(answers(page)).toHaveCount(1)
  }
})

test("A Source no longer readable keeps its title and opens as unavailable", async ({
  browser,
}) => {
  const { user, workspace, word } = await newReader()
  const page = await signIn(browser, user)
  await robot(page).click()
  await ask(page, `How many ${word} days off?`)

  await removeFromWorkspace(workspace.id, user.id)
  await page.reload()
  await expect(answers(page)).toContainText(word)
  await answers(page).getByRole("link", { name: "Holidays" }).click()
  await expect(
    page.getByRole("main").getByText("Document not found"),
  ).toBeVisible()
  await expect(answers(page)).toHaveCount(1)
})

test("On a narrow screen the panel can be used, and closed from the top bar", async ({
  browser,
}) => {
  const page = await signIn(browser, await newUser())
  await page.setViewportSize({ width: 390, height: 844 })
  await robot(page).click()
  await ask(page, "Where do I park?")
  await followUp(page).fill("And bicycles?")
  await submit(page)
  await expect(answers(page)).toHaveCount(2)
  await robot(page).click()
  await expect(panel(page)).toBeHidden()
})
