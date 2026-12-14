import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { FileText, FolderKanban } from "lucide-react"

import { WorkspacesService } from "@/client"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({
    meta: [
      {
        title: "Dashboard - Knowledge Library",
      },
    ],
  }),
})

function MyWorkspaces() {
  const { data, isPending } = useQuery({
    queryKey: ["workspaces", "mine"],
    queryFn: async () =>
      (
        await WorkspacesService.readMyWorkspaces({
          query: { skip: 0, limit: 100 },
        })
      ).data,
  })

  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">Your Workspaces</h2>
      {isPending ? (
        <Skeleton className="h-10 w-64" />
      ) : data?.data.length ? (
        <ul className="flex flex-wrap gap-2">
          {data.data.map((workspace) => (
            <li
              key={workspace.id}
              className="flex items-center gap-2 rounded-md border px-3 py-2"
            >
              <FolderKanban className="size-4 text-muted-foreground" />
              {workspace.name}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground">
          You belong to no Workspace yet. An Administrator can add you to one.
        </p>
      )}
    </section>
  )
}

function Dashboard() {
  const { employee: currentEmployee } = useAuth()

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl truncate max-w-sm">
          Hi, {currentEmployee?.full_name || currentEmployee?.email} 👋
        </h1>
        <p className="text-muted-foreground">
          Welcome back, nice to see you again!!!
        </p>
      </div>
      <MyWorkspaces />
      <div className="flex flex-col items-center justify-center text-center py-12">
        <div className="rounded-full bg-muted p-4 mb-4">
          <FileText className="size-8 text-muted-foreground" />
        </div>
        <h2 className="text-lg font-semibold">
          There are no Documents to read yet
        </h2>
        <p className="text-muted-foreground">
          Documents published in your Workspaces will appear here
        </p>
      </div>
    </div>
  )
}
