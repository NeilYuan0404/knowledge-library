import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { AxiosError } from "axios"
import { ArrowLeft } from "lucide-react"

import { DocumentsService } from "@/client"
import { Markdown } from "@/components/Documents/Markdown"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/_layout/documents/$documentId")({
  component: DocumentPage,
  head: () => ({
    meta: [{ title: "Document - Knowledge Library" }],
  }),
})

const isNotFound = (error: Error) =>
  error instanceof AxiosError && error.response?.status === 404

function DocumentPage() {
  const { documentId } = Route.useParams()
  const { data: document, error } = useQuery({
    queryKey: ["documents", documentId],
    queryFn: async () =>
      (
        await DocumentsService.readDocument({
          path: { document_id: documentId },
        })
      ).data,
    // A Document one cannot read answers 404 every time; asking again is pointless
    retry: (failureCount, error) => !isNotFound(error) && failureCount < 3,
  })

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <Link
        to="/documents"
        className="flex items-center gap-1 text-sm text-muted-foreground hover:underline"
      >
        <ArrowLeft className="size-4" />
        Documents
      </Link>
      {error ? (
        <p className="py-12 text-center text-muted-foreground">
          {isNotFound(error)
            ? "Document not found"
            : "The Document could not be loaded."}
        </p>
      ) : !document ? (
        <Skeleton className="h-64 w-full" />
      ) : (
        <>
          <header className="flex flex-col gap-1 border-b pb-4">
            <h1 className="text-2xl font-bold tracking-tight">
              {document.title}
            </h1>
            <p className="text-sm text-muted-foreground">
              Published by{" "}
              <span className="text-foreground">{document.publisher}</span> in{" "}
              <span className="text-foreground">{document.workspace_name}</span>
              {document.created_at &&
                ` on ${new Date(document.created_at).toLocaleDateString()}`}
            </p>
          </header>
          <Markdown>{document.body}</Markdown>
        </>
      )}
    </div>
  )
}
