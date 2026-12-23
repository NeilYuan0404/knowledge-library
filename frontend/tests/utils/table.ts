import { expect, type Locator, type Page } from "@playwright/test"

const searchTablePages = async (page: Page, text: string) => {
  const rowsPerPage = page.getByRole("combobox", { name: "Rows per page" })
  await expect(rowsPerPage).toBeVisible()
  if ((await rowsPerPage.textContent())?.trim() !== "50") {
    await rowsPerPage.click()
    await page.getByRole("option", { name: "50", exact: true }).click()
    await expect(rowsPerPage).toHaveText("50")
  }

  const first = page.getByRole("button", { name: "Go to first page" })
  if ((await first.count()) > 0 && (await first.isEnabled())) {
    await first.click()
  }

  const row = page.getByRole("row").filter({ hasText: text })
  const next = page.getByRole("button", { name: "Go to next page" })
  const showing = page.getByText(/Showing \d+ to \d+ of \d+ entries/)
  await expect(showing).toBeVisible()

  for (;;) {
    if (await row.isVisible()) {
      await expect(row).toBeVisible()
      return
    }
    const summary = (await showing.textContent()) ?? ""
    const total = Number(summary.match(/of (\d+) entries/)?.[1] ?? "0")
    const end = Number(summary.match(/to (\d+) of/)?.[1] ?? "0")
    if (end >= total) break
    await expect(next).toBeEnabled()
    await next.click()
    await expect(showing).not.toHaveText(summary)
  }
  await expect(row).toBeVisible()
}

export const findRowOnAnyTablePage = async (
  page: Page,
  text: string,
  check?: (row: Locator) => Promise<void>,
) => {
  // A change reads the list again. Until that arrives the table shows the
  // previous list, and rows other tests added since can then move this one to
  // a later page, so keep looking until the row is found as expected.
  await expect(async () => {
    await searchTablePages(page, text)
    await check?.(page.getByRole("row").filter({ hasText: text }))
  }).toPass({ timeout: 15_000 })
}

// The table reads its list again when the browser tab is returned to
export const returnToTab = (page: Page) =>
  page.evaluate(() => window.dispatchEvent(new Event("visibilitychange")))
