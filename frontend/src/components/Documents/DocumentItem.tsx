import { Link } from "@tanstack/react-router"

import type { DocumentSummary } from "@/client"

/** A Document in a list, leading to it. */
export function DocumentItem({
  document,
  showDate = false,
}: {
  document: DocumentSummary
  showDate?: boolean
}) {
  return (
    <li className="flex flex-col gap-1 px-4 py-3">
      <Link
        to="/documents/$documentId"
        params={{ documentId: document.id }}
        className="self-start font-medium wrap-anywhere hover:text-primary hover:underline"
      >
        {document.title}
      </Link>
      <p className="text-sm wrap-anywhere text-muted-foreground">
        {document.workspace_name} · {document.publisher}
        {showDate &&
          document.created_at &&
          ` · ${new Date(document.created_at).toLocaleDateString()}`}
      </p>
    </li>
  )
}
