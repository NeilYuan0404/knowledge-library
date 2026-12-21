import { useQuery } from "@tanstack/react-query"

import { WorkspacesService } from "@/client"
import { readAllPages } from "@/utils/readAllPages"

async function readMyWorkspaces() {
  return readAllPages(async (skip, limit) => {
    const { data: page } = await WorkspacesService.readMyWorkspaces({
      query: { skip, limit },
    })
    return page
  })
}

/** Every Workspace the current Employee belongs to, not only the first page. */
export function useMyWorkspaces() {
  return useQuery({
    queryKey: ["workspaces", "mine"],
    queryFn: readMyWorkspaces,
    retry: 1,
  })
}
