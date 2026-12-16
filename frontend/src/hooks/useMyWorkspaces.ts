import { useQuery } from "@tanstack/react-query"

import { type WorkspacePublic, WorkspacesService } from "@/client"

// The list route refuses a larger page, so membership past the first page
// is loaded by asking again until every Workspace is in hand.
const PAGE_SIZE = 100

async function readMyWorkspaces(): Promise<{
  data: WorkspacePublic[]
  count: number
}> {
  const data: WorkspacePublic[] = []
  let count = 0
  let skip = 0
  do {
    const page = (
      await WorkspacesService.readMyWorkspaces({
        query: { skip, limit: PAGE_SIZE },
      })
    ).data
    count = page.count
    data.push(...page.data)
    skip += page.data.length
    if (page.data.length === 0) break
  } while (data.length < count)
  return { data, count }
}

/** Every Workspace the current Employee belongs to, not only the first page. */
export function useMyWorkspaces() {
  return useQuery({
    queryKey: ["workspaces", "mine"],
    queryFn: readMyWorkspaces,
    retry: 1,
  })
}
