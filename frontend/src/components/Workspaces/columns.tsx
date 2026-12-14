import type { ColumnDef } from "@tanstack/react-table"

import type { WorkspacePublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import { WorkspaceActionsMenu } from "./WorkspaceActionsMenu"

export const columns: ColumnDef<DataTableFeatures, WorkspacePublic>[] = [
  {
    accessorKey: "name",
    header: "Name",
    cell: ({ row }) => <span className="font-medium">{row.original.name}</span>,
  },
  {
    accessorKey: "created_at",
    header: "Created",
    cell: ({ row }) => (
      <span className="text-muted-foreground">
        {row.original.created_at
          ? new Date(row.original.created_at).toLocaleDateString()
          : "N/A"}
      </span>
    ),
  },
  {
    id: "actions",
    header: () => <span className="sr-only">Actions</span>,
    cell: ({ row }) => (
      <div className="flex justify-end">
        <WorkspaceActionsMenu workspace={row.original} />
      </div>
    ),
  },
]
