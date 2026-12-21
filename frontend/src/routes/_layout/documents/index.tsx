import { useInfiniteQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { Plus } from "lucide-react"

import { DocumentsService } from "@/client"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { PageHeader } from "@/components/Common/PageHeader"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/_layout/documents/")({
  component: Documents,
  head: () => ({
    meta: [{ title: "Documents - Knowledge Library" }],
  }),
})

const PAGE_SIZE = 100

function DocumentList() {
  // The server sends at most a page at a time, so later pages load on demand
  const {
    data,
    isPending,
    isError,
    refetch,
    hasNextPage,
    fetchNextPage,
    isFetchingNextPage,
    isFetchNextPageError,
  } = useInfiniteQuery({
    queryKey: ["documents"],
    queryFn: async ({ pageParam }) =>
      (
        await DocumentsService.readDocuments({
          query: { skip: pageParam, limit: PAGE_SIZE },
        })
      ).data,
    initialPageParam: 0,
    getNextPageParam: (lastPage, pages) => {
      const loaded = pages.reduce((n, page) => n + page.data.length, 0)
      return loaded < lastPage.count && lastPage.data.length > 0
        ? loaded
        : undefined
    },
    retry: 1,
  })
  if (isPending) return <Skeleton className="h-40 w-full" />
  if (isError && !data) {
    return (
      <LoadFailed
        message="Documents could not be loaded."
        onRetry={() => refetch()}
      />
    )
  }
  // While the later page is tried again, show that it is loading instead
  const moreFailed = isFetchNextPageError && !isFetchingNextPage
  const documents = data.pages.flatMap((page) => page.data)
  if (documents.length === 0) {
    return (
      <p className="text-muted-foreground py-12 text-center">
        There are no Documents to read yet. Documents published in your
        Workspaces will appear here.
      </p>
    )
  }
  return (
    <div className="flex flex-col gap-4">
      <ul className="divide-y rounded-lg border bg-card">
        {documents.map((document) => (
          <li key={document.id} className="flex flex-col gap-1 px-4 py-3">
            <Link
              to="/documents/$documentId"
              params={{ documentId: document.id }}
              className="self-start font-medium wrap-anywhere hover:text-primary hover:underline"
            >
              {document.title}
            </Link>
            <p className="text-sm wrap-anywhere text-muted-foreground">
              {document.workspace_name} · {document.publisher}
              {document.created_at &&
                ` · ${new Date(document.created_at).toLocaleDateString()}`}
            </p>
          </li>
        ))}
      </ul>
      {moreFailed && (
        <LoadFailed
          message="More Documents could not be loaded."
          onRetry={() => fetchNextPage()}
        />
      )}
      {hasNextPage && !moreFailed && (
        <LoadingButton
          variant="outline"
          className="self-center"
          loading={isFetchingNextPage}
          onClick={() => fetchNextPage()}
        >
          Show more Documents
        </LoadingButton>
      )}
    </div>
  )
}

function Documents() {
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-8">
      <PageHeader
        title="Documents"
        description="Documents published in the Workspaces you can read"
        actions={
          <Button asChild>
            <Link to="/documents/new">
              <Plus />
              Publish Document
            </Link>
          </Button>
        }
      />
      <DocumentList />
    </div>
  )
}
