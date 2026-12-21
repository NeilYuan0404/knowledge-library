import { useMutation, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { ArrowLeft, Pencil, SearchX, Trash2 } from "lucide-react"
import { useState } from "react"

import { type DocumentPublic, DocumentsService } from "@/client"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { PageHeader } from "@/components/Common/PageHeader"
import { Markdown } from "@/components/Documents/Markdown"
import { Original } from "@/components/Documents/Original"
import { isNotFound, useDocument } from "@/components/Documents/useDocument"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export const Route = createFileRoute("/_layout/documents/$documentId")({
  component: DocumentPage,
  head: () => ({
    meta: [{ title: "Document - Knowledge Library" }],
  }),
})

function DocumentPage() {
  const { documentId } = Route.useParams()
  const { data: document, error, refetch } = useDocument(documentId)

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-8">
      <Link
        to="/documents"
        className="flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-primary hover:underline"
      >
        <ArrowLeft className="size-4" />
        Documents
      </Link>
      {error && isNotFound(error) ? (
        // The same whether it never existed, was deleted, or is unreadable
        <p className="py-12 text-center text-muted-foreground">
          Document not found. It may have been deleted, or you can no longer
          read it.
        </p>
      ) : error && !document ? (
        <LoadFailed
          message="The Document could not be loaded."
          onRetry={() => refetch()}
        />
      ) : !document ? (
        <Skeleton className="h-64 w-full" />
      ) : (
        <>
          <PageHeader
            title={document.title}
            description={
              <>
                <p>
                  Published by{" "}
                  <span className="text-foreground">{document.publisher}</span>{" "}
                  in{" "}
                  <span className="text-foreground">
                    {document.workspace_name}
                  </span>
                  {document.created_at &&
                    ` on ${new Date(document.created_at).toLocaleDateString()}`}
                </p>
                {document.changed_by_administrator && (
                  <p>
                    Changed by Administrator{" "}
                    <span className="text-foreground">
                      {document.changed_by_administrator}
                    </span>
                  </p>
                )}
              </>
            }
            // Only its publisher, while they can read it, or an Administrator
            actions={
              document.can_change && <DocumentActions document={document} />
            }
          />
          {/* Unknown until it is first indexed, so only a known lack is shown */}
          {document.searchable === false && (
            <Alert>
              <SearchX />
              <AlertTitle>Not searchable</AlertTitle>
              <AlertDescription>
                No text could be read from this Document, so Conversations
                cannot answer from it. A scanned file, for one, has only images
                of its text.
              </AlertDescription>
            </Alert>
          )}
          {document.original ? (
            <Original documentId={document.id} original={document.original} />
          ) : (
            <Markdown>{document.body ?? ""}</Markdown>
          )}
        </>
      )}
    </div>
  )
}

function DocumentActions({ document }: { document: DocumentPublic }) {
  const [confirming, setConfirming] = useState(false)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const remove = useMutation({
    mutationFn: () =>
      DocumentsService.deleteDocument({ path: { document_id: document.id } }),
    onSuccess: async () => {
      showSuccessToast("Document deleted")
      await navigate({ to: "/documents" })
      queryClient.removeQueries({ queryKey: ["documents", document.id] })
      queryClient.invalidateQueries({ queryKey: ["documents"] })
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <>
      {/* Markdown is edited in place; an upload is retitled or replaced */}
      <Button variant="outline" asChild>
        <Link
          to="/documents/$documentId/edit"
          params={{ documentId: document.id }}
        >
          <Pencil />
          Edit
        </Link>
      </Button>
      <Button variant="outline" onClick={() => setConfirming(true)}>
        <Trash2 />
        Delete
      </Button>

      <Dialog open={confirming} onOpenChange={setConfirming}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Delete Document</DialogTitle>
            <DialogDescription>
              Delete <strong>{document.title}</strong> from{" "}
              {document.workspace_name}? No one will be able to read it again.
              This cannot be undone.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" disabled={remove.isPending}>
                Cancel
              </Button>
            </DialogClose>
            <LoadingButton
              variant="destructive"
              loading={remove.isPending}
              onClick={() => remove.mutate()}
            >
              Delete
            </LoadingButton>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
