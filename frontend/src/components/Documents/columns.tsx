import { Link } from "@tanstack/react-router"
import type { ColumnDef } from "@tanstack/react-table"

import type { DocumentSummary } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"

export const columns: ColumnDef<DataTableFeatures, DocumentSummary>[] = [
  {
    accessorKey: "title",
    header: "Title",
    cell: ({ row }) => (
      <Link
        to="/documents/$documentId"
        params={{ documentId: row.original.id }}
        className="font-medium hover:underline"
      >
        {row.original.title}
      </Link>
    ),
  },
  {
    accessorKey: "workspace_name",
    header: "Workspace",
  },
  {
    accessorKey: "publisher",
    header: "Published by",
  },
  {
    accessorKey: "created_at",
    header: "Published",
    cell: ({ row }) => (
      <span className="text-muted-foreground">
        {row.original.created_at
          ? new Date(row.original.created_at).toLocaleDateString()
          : "N/A"}
      </span>
    ),
  },
]
