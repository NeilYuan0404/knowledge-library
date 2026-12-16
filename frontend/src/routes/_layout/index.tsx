import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { FileText, FolderKanban } from "lucide-react"

import { DocumentsService, WorkspacesService } from "@/client"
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

function RecentDocuments() {
  const { data, isPending } = useQuery({
    queryKey: ["documents", "recent"],
    queryFn: async () =>
      (await DocumentsService.readDocuments({ query: { skip: 0, limit: 5 } }))
        .data,
  })

  if (isPending) return <Skeleton className="h-24 w-full" />
  if (!data?.data.length) {
    return (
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
    )
  }
  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between">
        <h2 className="text-lg font-semibold">Recent Documents</h2>
        <Link to="/documents" className="text-sm hover:underline">
          All Documents
        </Link>
      </div>
      <ul className="flex flex-col divide-y rounded-md border">
        {data.data.map((document) => (
          <li key={document.id} className="flex items-center gap-3 px-3 py-2">
            <FileText className="size-4 shrink-0 text-muted-foreground" />
            <Link
              to="/documents/$documentId"
              params={{ documentId: document.id }}
              className="truncate font-medium hover:underline"
            >
              {document.title}
            </Link>
            <span className="ml-auto shrink-0 text-sm text-muted-foreground">
              {document.workspace_name} · {document.publisher}
            </span>
          </li>
        ))}
      </ul>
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
      <RecentDocuments />
    </div>
  )
}
