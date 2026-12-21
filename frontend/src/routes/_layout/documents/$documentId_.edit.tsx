import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { ArrowLeft } from "lucide-react"
import { useForm } from "react-hook-form"
import type { z } from "zod"

import { type DocumentPublic, DocumentsService } from "@/client"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { PageHeader } from "@/components/Common/PageHeader"
import {
  DocumentFields,
  documentFieldsSchema,
} from "@/components/Documents/DocumentFields"
import { EditUploadForm } from "@/components/Documents/EditUploadForm"
import { isNotFound, useDocument } from "@/components/Documents/useDocument"
import { Button } from "@/components/ui/button"
import { Form } from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export const Route = createFileRoute("/_layout/documents/$documentId_/edit")({
  component: EditDocumentPage,
  head: () => ({
    meta: [{ title: "Edit Document - Knowledge Library" }],
  }),
})

function EditDocumentPage() {
  const { documentId } = Route.useParams()
  const { data: document, error, refetch } = useDocument(documentId)

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-8">
      <Link
        to="/documents/$documentId"
        params={{ documentId }}
        className="flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-primary hover:underline"
      >
        <ArrowLeft className="size-4" />
        Back to the Document
      </Link>
      <PageHeader title="Edit Document" />
      {error && isNotFound(error) ? (
        <p className="py-12 text-center text-muted-foreground">
          Document not found
        </p>
      ) : error && !document ? (
        <LoadFailed
          message="The Document could not be loaded."
          onRetry={() => refetch()}
        />
      ) : !document ? (
        <Skeleton className="h-64 w-full" />
      ) : !document.can_change ? (
        <p className="py-12 text-center text-muted-foreground">
          Only its publisher or an Administrator can edit this Document.
        </p>
      ) : document.original ? (
        // An upload is retitled or replaced, never edited in place
        <EditUploadForm document={document} original={document.original} />
      ) : (
        <EditDocumentForm document={document} body={document.body ?? ""} />
      )}
    </div>
  )
}

type FormData = z.infer<typeof documentFieldsSchema>

function EditDocumentForm({
  document,
  body,
}: {
  document: DocumentPublic
  body: string
}) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(documentFieldsSchema),
    // Not onBlur: an error appearing as Save is pressed would move the button
    // from under the pointer and lose the click
    mode: "onSubmit",
    defaultValues: { title: document.title, body },
  })

  const change = useMutation({
    mutationFn: (data: FormData) =>
      DocumentsService.changeDocument({
        path: { document_id: document.id },
        body: data,
      }),
    onSuccess: ({ data: changed }) => {
      showSuccessToast("Document saved")
      queryClient.setQueryData(["documents", changed.id], changed)
      queryClient.invalidateQueries({ queryKey: ["documents"] })
      navigate({
        to: "/documents/$documentId",
        params: { documentId: changed.id },
      })
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <Form {...form}>
      <form
        onSubmit={form.handleSubmit((data) => change.mutate(data))}
        className="flex max-w-xl flex-col gap-6"
      >
        <p className="text-sm text-muted-foreground">
          In <span className="text-foreground">{document.workspace_name}</span>,
          where it stays.
        </p>
        <DocumentFields />
        <div className="flex justify-end gap-2">
          <Button variant="outline" asChild disabled={change.isPending}>
            <Link
              to="/documents/$documentId"
              params={{ documentId: document.id }}
            >
              Cancel
            </Link>
          </Button>
          <LoadingButton type="submit" loading={change.isPending}>
            Save
          </LoadingButton>
        </div>
      </form>
    </Form>
  )
}
