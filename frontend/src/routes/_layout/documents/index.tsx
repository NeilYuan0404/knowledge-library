import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { Plus } from "lucide-react"
import { Suspense } from "react"

import { DocumentsService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import { columns } from "@/components/Documents/columns"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/_layout/documents/")({
  component: Documents,
  head: () => ({
    meta: [{ title: "Documents - Knowledge Library" }],
  }),
})

function DocumentsTableContent() {
  const { data: documents } = useSuspenseQuery({
    queryKey: ["documents"],
    queryFn: async () =>
      (await DocumentsService.readDocuments({ query: { skip: 0, limit: 100 } }))
        .data,
  })
  if (documents.data.length === 0) {
    return (
      <p className="text-muted-foreground py-12 text-center">
        There are no Documents to read yet. Documents published in your
        Workspaces will appear here.
      </p>
    )
  }
  return <DataTable columns={columns} data={documents.data} />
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
