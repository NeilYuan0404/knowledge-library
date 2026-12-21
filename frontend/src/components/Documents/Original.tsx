import { useMutation } from "@tanstack/react-query"
import { Download, FileText } from "lucide-react"

import { type DocumentOriginal, DocumentsService } from "@/client"
import { isNotFound } from "@/components/Documents/useDocument"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"

function describeSize(bytes: number) {
  if (bytes < 1024) return `${bytes} bytes`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/** The file an uploaded Document was published from, to open as it was. */
export function Original({
  documentId,
  original,
}: {
  documentId: string
  original: DocumentOriginal
}) {
  const { showErrorToast } = useCustomToast()

  // Fetched rather than linked to, since a link would not carry the session
  const open = useMutation({
    mutationFn: async () =>
      (
        await DocumentsService.openOriginal({
          path: { document_id: documentId },
        })
      ).data as Blob,
    onSuccess: (blob) => {
      const url = URL.createObjectURL(blob)
      const link = document.createElement("a")
      link.href = url
      link.download = original.filename
      link.click()
      // Once the browser has taken the download over
      setTimeout(() => URL.revokeObjectURL(url), 10_000)
    },
    // The error body arrives as a Blob too, so it is told apart by status
    onError: (error) =>
      showErrorToast(
        isNotFound(error)
          ? "Document not found"
          : "The original could not be opened.",
      ),
  })

  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-card px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex min-w-0 items-center gap-3">
        <FileText className="size-8 shrink-0 text-muted-foreground" />
        <div className="flex min-w-0 flex-col">
          <span className="font-medium break-words">{original.filename}</span>
          <span className="text-sm text-muted-foreground">
            {describeSize(original.size)}
          </span>
        </div>
      </div>
      <LoadingButton
        variant="outline"
        loading={open.isPending}
        onClick={() => open.mutate()}
      >
        <Download />
        Download original
      </LoadingButton>
    </div>
  )
}
