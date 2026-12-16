import { useSuspenseInfiniteQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { Plus } from "lucide-react"
import { Suspense } from "react"

import { DocumentsService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import { columns } from "@/components/Documents/columns"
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

function DocumentsTableContent() {
  // The server sends at most a page at a time, so later pages load on demand
  const { data, hasNextPage, fetchNextPage, isFetchingNextPage } =
    useSuspenseInfiniteQuery({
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
    })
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
      <DataTable columns={columns} data={documents} />
      {hasNextPage && (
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
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Documents</h1>
          <p className="text-muted-foreground">
            Documents published in the Workspaces you can read
          </p>
        </div>
        <Button asChild className="my-4">
          <Link to="/documents/new">
            <Plus className="mr-2" />
            Publish Document
          </Link>
        </Button>
      </div>
      <Suspense fallback={<Skeleton className="h-40 w-full" />}>
        <DocumentsTableContent />
      </Suspense>
    </div>
  )
}
