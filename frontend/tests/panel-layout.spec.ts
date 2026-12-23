import { type Browser, expect, type Page, test } from "@playwright/test"
import {
  createUser,
  createWorkspace,
  publishDocument,
} from "./utils/accountsApi.ts"
import { randomEmail, randomPassword } from "./utils/random.ts"
import { findRowOnAnyTablePage } from "./utils/table.ts"
import {
  logInUser,
  logOutUser,
  openAccountMenu,
  openSignedOutPage,
  submitLoginForm,
} from "./utils/user.ts"

const robot = (page: Page) =>
  page.getByRole("banner").getByRole("button", { name: "Conversation" })

const panel = (page: Page) =>
  page.getByRole("complementary", { name: "Conversation" })

const question = (page: Page) =>
  panel(page).getByLabel("Question", { exact: true })

// What the User drags or, by keyboard, moves to size the panel
const gap = (page: Page) =>
  page.getByRole("separator", { name: "Resize Conversation" })

const box = async (page: Page, name: "main" | "panel" | "gap") => {
  const found = {
    main: page.getByRole("main"),
    panel: panel(page),
    gap: gap(page),
  }
  const measured = await found[name].boundingBox()
  if (!measured) throw new Error(`The ${name} is not shown`)
  return measured
}

const panelWidth = async (page: Page) =>
  Math.round((await box(page, "panel")).width)

/** Take hold of the gap, and move it without letting go. */
const dragGap = async (page: Page, by: number) => {
  const { x, y, width, height } = await box(page, "gap")
  const [startX, startY] = [x + width / 2, y + height / 2]
  await page.mouse.move(startX, startY)
  await page.mouse.down()
  await page.mouse.move(startX + by, startY, { steps: 4 })
}

const newUser = async () => {
  const user = { email: randomEmail(), password: randomPassword() }
  await createUser(user)
  return user
}

/** A User who has just opened the panel in a window this wide. */
const openPanel = async (
  browser: Browser,
  width: number,
  user?: { email: string; password: string },
) => {
  const { email, password } = user ?? (await newUser())
  const page = await openSignedOutPage(browser)
  await page.setViewportSize({ width, height: 800 })
  await logInUser(page, email, password)
  await robot(page).click()
  await expect(question(page)).toBeVisible()
  return page
}

test("Dragging the gap sizes the panel, and always leaves room for both sides", async ({
  browser,
}) => {
  const page = await openPanel(browser, 1280)
  const [main, handle, side] = [
    await box(page, "main"),
    await box(page, "gap"),
    await box(page, "panel"),
  ]
  expect(main.x + main.width).toBeLessThanOrEqual(handle.x)
  expect(handle.x + handle.width).toBeLessThanOrEqual(side.x)

  await dragGap(page, -100)
  await expect.poll(() => panelWidth(page)).toBe(Math.round(side.width) + 100)
  await page.mouse.up()
  await expect.poll(() => panelWidth(page)).toBe(Math.round(side.width) + 100)

  await dragGap(page, -1200)
  await page.mouse.up()
  expect((await box(page, "main")).width).toBeGreaterThanOrEqual(400)
  expect(await panelWidth(page)).toBeGreaterThan(side.width + 100)

  await dragGap(page, 1200)
  await page.mouse.up()
  expect(await panelWidth(page)).toBe(320)
  await expect(question(page)).toBeVisible()
})

test("The width is remembered in this browser for each User", async ({
  browser,
}) => {
  const [first, second] = [await newUser(), await newUser()]
  const page = await openPanel(browser, 1280, first)
  const initial = await panelWidth(page)
  await dragGap(page, -100)
  await page.mouse.up()
  const chosen = initial + 100
  await page.reload()
  await expect(question(page)).toBeVisible()
  expect(await panelWidth(page)).toBe(chosen)

  // In the same document, so nothing shown to the first is left behind
  await openAccountMenu(page)
  await page.getByRole("menuitem", { name: "Log Out" }).click()
  await submitLoginForm(page, second.email, second.password)
  await robot(page).click()
  await expect(question(page)).toBeVisible()
  expect(await panelWidth(page)).toBe(initial)

  await logOutUser(page)
  await logInUser(page, first.email, first.password)
  await expect(question(page)).toBeVisible()
  expect(await panelWidth(page)).toBe(chosen)

  // A smaller window has no room for it, and does not forget it, even when
  // the gap is pressed without being moved
  await page.setViewportSize({ width: 800, height: 800 })
  await expect.poll(() => panelWidth(page)).toBeLessThan(chosen)
  await dragGap(page, 0)
  await page.mouse.up()
  await page.setViewportSize({ width: 1280, height: 800 })
  await expect.poll(() => panelWidth(page)).toBe(chosen)
})

test("The gap lights while it is dragged, and sizes the panel without motion too", async ({
  browser,
}) => {
  const page = await openPanel(browser, 1280)
  const look = () => gap(page).screenshot({ animations: "disabled" })
  await page.mouse.move(10, 400)
  const resting = await look()

  await dragGap(page, -60)
  expect(resting.equals(await look())).toBe(false)
  await page.mouse.up()
  await page.mouse.move(10, 400)
  expect(resting.equals(await look())).toBe(true)

  await page.emulateMedia({ reducedMotion: "reduce" })
  const before = await panelWidth(page)
  await dragGap(page, -60)
  await page.mouse.up()
  expect(await panelWidth(page)).toBe(before + 60)
})

test("The gap sizes the panel from the keyboard", async ({ browser }) => {
  const page = await openPanel(browser, 1280)
  const initial = await panelWidth(page)
  await gap(page).focus()
  await expect(gap(page)).toBeFocused()

  await page.keyboard.press("ArrowLeft")
  await expect.poll(() => panelWidth(page)).toBeGreaterThan(initial)
  await page.keyboard.press("ArrowRight")
  await expect.poll(() => panelWidth(page)).toBe(initial)

  await page.keyboard.press("Home")
  await expect.poll(() => panelWidth(page)).toBe(320)
  await expect(gap(page)).toHaveAttribute("aria-valuenow", "320")
  await page.keyboard.press("End")
  await expect.poll(async () => (await box(page, "main")).width).toBe(400)
  const widest = await panelWidth(page)
  await page.reload()
  await expect(question(page)).toBeVisible()
  expect(await panelWidth(page)).toBe(widest)
})

test("On a narrow screen the panel covers the page below a usable top bar, and Escape closes it", async ({
  browser,
}) => {
  const page = await openPanel(browser, 390)
  await expect(gap(page)).toBeHidden()
  const { x, width } = await box(page, "panel")
  expect([x, width]).toEqual([0, 390])
  // Nothing covered can be reached
  await expect(
    page.getByRole("heading", { name: "Recent Documents" }),
  ).toBeHidden()

  // Escape closes what is on top first
  await page.getByRole("button", { name: "Menu" }).click()
  await page.keyboard.press("Escape")
  await expect(page.getByRole("menu")).toHaveCount(0)
  await expect(panel(page)).toBeVisible()
  await page.getByRole("button", { name: "Menu" }).click()
  await page.getByRole("menuitem", { name: "Documents" }).click()
  await expect(page).toHaveURL("/documents")
  await expect(panel(page)).toBeVisible()

  await question(page).fill("Not asked yet")
  await page.keyboard.press("Escape")
  await expect(panel(page)).toBeHidden()
  await expect(robot(page)).toBeFocused()
  await expect(robot(page)).toHaveAttribute("aria-expanded", "false")
  await expect(
    page.getByRole("heading", { name: "Documents", exact: true }),
  ).toBeVisible()
  await robot(page).click()
  await expect(question(page)).toHaveValue("Not asked yet")
})

test("Escape leaves the panel open beside the page on a wide screen", async ({
  browser,
}) => {
  const page = await openPanel(browser, 1280)
  await question(page).press("Escape")
  await expect(robot(page)).toHaveAttribute("aria-expanded", "true")
  await expect(question(page)).toBeVisible()
})

test("A dialog makes the robot and panel unavailable until it closes", async ({
  browser,
}) => {
  const administrator = {
    email: randomEmail(),
    password: randomPassword(),
    is_administrator: true,
  }
  await createUser(administrator)
  const workspace = await createWorkspace(`Workspace ${randomEmail()}`, [])
  const page = await openPanel(browser, 1280, administrator)

  const manageUsers = async () => {
    await page.goto("/workspaces")
    await findRowOnAnyTablePage(page, workspace.name)
    await page
      .getByRole("row")
      .filter({ hasText: workspace.name })
      .getByRole("button", { name: "Workspace actions" })
      .click()
    await page.getByRole("menuitem", { name: "Manage Users" }).click()
  }
  const addUser = async () => {
    await page.goto("/users")
    await page.getByRole("button", { name: "Add User" }).click()
  }
  const at = await robot(page).boundingBox()
  if (!at) throw new Error("The robot is not shown")

  for (const openDialog of [manageUsers, addUser]) {
    await openDialog()
    await expect(page.getByRole("dialog")).toBeVisible()
    await expect(robot(page)).toHaveCount(0)
    await expect(panel(page)).toHaveCount(0)
    await expect(gap(page)).toHaveCount(0)

    // Nor by pointer: a click where the robot is only closes the dialog
    await page.mouse.click(at.x + at.width / 2, at.y + at.height / 2)
    await expect(page.getByRole("dialog")).toHaveCount(0)
    await expect(robot(page)).toHaveAttribute("aria-expanded", "true")
    await expect(question(page)).toBeVisible()
  }
})

test("The page lays itself out in the room the panel leaves it", async ({
  browser,
}) => {
  const administrator = {
    email: randomEmail(),
    password: randomPassword(),
    is_administrator: true,
  }
  const { id } = await createUser(administrator)
  const workspace = await createWorkspace(`Workspace ${randomEmail()}`, [id])
  const document = await publishDocument(administrator, {
    workspace_id: workspace.id,
    title: "How many days off everyone gets, and when to take them",
    body: "Everyone gets 25 days off.",
  })
  const page = await openPanel(browser, 1024, administrator)
  const documents = page.getByRole("region", { name: "Recent Documents" })
  const workspaces = page.getByRole("region", { name: "Your Workspaces" })
  await expect(documents.getByRole("link").nth(1)).toBeVisible()

  // Home's two columns become one while the panel is open
  const beside = async () => {
    const [left, right] = [
      await documents.boundingBox(),
      await workspaces.boundingBox(),
    ]
    return !!left && !!right && left.x + left.width <= right.x
  }
  await expect.poll(beside).toBe(false)
  await robot(page).click()
  await expect.poll(beside).toBe(true)
  await robot(page).click()

  await gap(page).press("End")
  await expect.poll(async () => (await box(page, "main")).width).toBe(400)
  for (const path of [
    "/",
    "/documents",
    "/documents/new",
    `/documents/${document.id}`,
    `/documents/${document.id}/edit`,
    "/workspaces",
    "/users",
    "/settings",
  ]) {
    await page.goto(path)
    const main = page.getByRole("main")
    await expect(main.getByRole("heading").first()).toBeVisible()
    // Nothing of the page is under the panel, nor a word to a line beside
    // its actions
    expect(
      await main.evaluate((element) => element.scrollWidth),
      path,
    ).toBeLessThanOrEqual(400)
    const heading = await main.getByRole("heading").first().boundingBox()
    if (path !== "/") expect(heading?.width, path).toBeGreaterThan(300)
  }
})
