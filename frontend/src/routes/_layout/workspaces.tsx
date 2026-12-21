import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { Suspense } from "react"

import { EmployeesService, WorkspacesService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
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
    const { data: employee } = await EmployeesService.readEmployeeMe()
    if (!employee.is_administrator) {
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

function WorkspacesTableContent() {
  const { data: workspaces } = useSuspenseQuery(getWorkspacesQueryOptions())
  if (workspaces.data.length === 0) {
    return (
      <p className="text-muted-foreground py-12 text-center">
        There are no Workspaces yet. Add one to start organizing the library.
      </p>
    )
  }
  return <DataTable columns={columns} data={workspaces.data} />
}

function Workspaces() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Workspaces</h1>
          <p className="text-muted-foreground">
            Manage Workspaces and which Employees belong to each
          </p>
        </div>
        <AddWorkspace />
      </div>
      <Suspense fallback={<Skeleton className="h-40 w-full" />}>
        <WorkspacesTableContent />
      </Suspense>
    </div>
  )
}
