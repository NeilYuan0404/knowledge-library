import { useQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"

import { UsersService, WorkspacesService } from "@/client"
import { CenteredMessage } from "@/components/Common/CenteredMessage"
import { DataTable } from "@/components/Common/DataTable"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { PageHeader } from "@/components/Common/PageHeader"
import { Skeleton } from "@/components/ui/skeleton"
import AddWorkspace from "@/components/Workspaces/AddWorkspace"
import { columns } from "@/components/Workspaces/columns"
import { readAllPages } from "@/utils/readAllPages"

function getWorkspacesQueryOptions() {
  return {
    queryFn: () =>
      readAllPages(async (skip, limit) => {
        const { data: page } = await WorkspacesService.readWorkspaces({
          query: { skip, limit },
        })
        return page
      }),
    queryKey: ["workspaces"],
  }
}

export const Route = createFileRoute("/_layout/workspaces")({
  component: Workspaces,
  beforeLoad: async () => {
    const { data: user } = await UsersService.readUserMe()
    if (!user.is_administrator) {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Workspaces - Knowledge Library",
      },
    ],
  }),
})

function WorkspacesTable() {
  const {
    data: workspaces,
    isPending,
    refetch,
  } = useQuery(getWorkspacesQueryOptions())

  if (isPending) return <Skeleton className="h-40 w-full" />
  if (!workspaces) {
    return (
      <LoadFailed
        message="Workspaces could not be loaded."
        onRetry={() => refetch()}
      />
    )
  }
  if (workspaces.data.length === 0) {
    return (
      <CenteredMessage>
        There are no Workspaces yet. Add one to start organizing the library.
      </CenteredMessage>
    )
  }
  return <DataTable columns={columns} data={workspaces.data} />
}

function Workspaces() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title="Workspaces"
        description="Manage Workspaces and which Users belong to each"
        actions={<AddWorkspace />}
      />
      <WorkspacesTable />
    </div>
  )
}
