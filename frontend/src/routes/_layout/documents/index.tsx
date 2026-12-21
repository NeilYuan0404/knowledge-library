import { createFileRoute, Link } from "@tanstack/react-router"
import { Plus } from "lucide-react"

import { DocumentsService } from "@/client"
import { PagedList } from "@/components/Common/PagedList"
import { PageHeader } from "@/components/Common/PageHeader"
import { DocumentItem } from "@/components/Documents/DocumentItem"
import { Button } from "@/components/ui/button"

export const Route = createFileRoute("/_layout/documents/")({
  component: Documents,
  head: () => ({
    meta: [{ title: "Documents - Knowledge Library" }],
  }),
})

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
      <PagedList
        name="Documents"
        queryKey={["documents"]}
        readPage={async (skip, limit) =>
          (await DocumentsService.readDocuments({ query: { skip, limit } }))
            .data
        }
        failedMessage="Documents could not be loaded."
        emptyMessage="There are no Documents to read yet. Documents published in your Workspaces will appear here."
        renderItem={(document) => (
          <DocumentItem key={document.id} document={document} showDate />
        )}
      />
    </div>
  )
}
