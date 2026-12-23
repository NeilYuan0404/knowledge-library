// List routes send at most one page at a time and refuse a larger page, so
// every page is asked for until the whole list is in hand.
export const LIST_PAGE_SIZE = 100

export async function readAllPages<T>(
  fetchPage: (
    skip: number,
    limit: number,
  ) => Promise<{ data: T[]; count: number }>,
): Promise<{ data: T[]; count: number }> {
  const first = await fetchPage(0, LIST_PAGE_SIZE)
  const data = [...first.data]
  const count = first.count
  if (data.length === 0 || data.length >= count) {
    return { data, count }
  }

  const skips: number[] = []
  for (let skip = data.length; skip < count; skip += LIST_PAGE_SIZE) {
    skips.push(skip)
  }
  const pages = await Promise.all(
    skips.map((skip) => fetchPage(skip, LIST_PAGE_SIZE)),
  )
  for (const page of pages) {
    data.push(...page.data)
  }
  return { data, count }
}
