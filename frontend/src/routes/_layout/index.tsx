import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { DocumentsService } from "@/client"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { AskQuestion } from "@/components/Conversations/AskQuestion"
import { Skeleton } from "@/components/ui/skeleton"
import { useMyWorkspaces } from "@/hooks/useMyWorkspaces"

export const Route = createFileRoute("/_layout/")({
  component: Home,
  head: () => ({
    meta: [
      {
        title: "Home - Knowledge Library",
      },
    ],
  }),
})

function MyWorkspaces() {
  const { data, isPending, isError, refetch } = useMyWorkspaces()

  return (
    <section aria-labelledby="your-workspaces" className="flex flex-col gap-3">
      <h2 id="your-workspaces" className="text-xl font-semibold tracking-tight">
        Your Workspaces
      </h2>
      {isPending ? (
        <Skeleton className="h-24 w-full" />
      ) : isError && !data ? (
        <LoadFailed
          message="Your Workspaces could not be loaded."
          onRetry={() => refetch()}
        />
      ) : data?.data.length ? (
        <ul className="divide-y rounded-lg border bg-card">
          {data.data.map((workspace) => (
            <li key={workspace.id} className="px-4 py-3 break-words">
              {workspace.name}
            </li>
          ))}
        </ul>
      ) : (
        <p className="py-6 text-center text-muted-foreground">
          You belong to no Workspace yet. An Administrator can add you to one.
        </p>
      )}
    </section>
  )
}

function RecentDocuments() {
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ["documents", "recent"],
    queryFn: async () =>
      (await DocumentsService.readDocuments({ query: { skip: 0, limit: 5 } }))
        .data,
    retry: 1,
  })

  return (
    <section aria-labelledby="recent-documents" className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between gap-4">
        <h2
          id="recent-documents"
          className="text-xl font-semibold tracking-tight"
        >
          Recent Documents
        </h2>
        <Link
          to="/documents"
          className="shrink-0 text-sm text-primary hover:underline"
        >
          All Documents
        </Link>
      </div>
      {isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : isError && !data ? (
        <LoadFailed
          message="Documents could not be loaded."
          onRetry={() => refetch()}
        />
      ) : data?.data.length ? (
        <ul className="divide-y rounded-lg border bg-card">
          {data.data.map((document) => (
            <li
              key={document.id}
              className="flex flex-col px-4 py-3 break-words"
            >
              <Link
                to="/documents/$documentId"
                params={{ documentId: document.id }}
                className="self-start max-w-full font-medium hover:text-primary hover:underline"
              >
                {document.title}
              </Link>
              <span className="text-sm text-muted-foreground">
                {document.workspace_name} · {document.publisher}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <div className="py-6 text-center text-muted-foreground">
          <h3 className="font-medium">There are no Documents to read yet</h3>
          <p>Documents published in your Workspaces will appear here</p>
        </div>
      )}
    </section>
  )
}

function Home() {
  return (
    <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_20rem] lg:gap-12">
      <div className="flex min-w-0 flex-col gap-8">
        <AskQuestion />
        <RecentDocuments />
      </div>
      <MyWorkspaces />
    </div>
  )
}
