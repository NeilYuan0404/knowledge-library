import { useMutation, useQueryClient } from "@tanstack/react-query"
import { EllipsisVertical, Pencil, Trash2, Users } from "lucide-react"
import { useState } from "react"

import { type WorkspacePublic, WorkspacesService } from "@/client"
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
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import WorkspaceEmployees from "./WorkspaceEmployees"
import WorkspaceNameDialog, {
  type WorkspaceNameFormData,
} from "./WorkspaceNameDialog"

type OpenDialog = "rename" | "employees" | "delete" | null

export const WorkspaceActionsMenu = ({
  workspace,
}: {
  workspace: WorkspacePublic
}) => {
  const [dialog, setDialog] = useState<OpenDialog>(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const onOpenChange = (open: boolean) => {
    if (!open) setDialog(null)
  }
  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ["workspaces"] })

  const rename = useMutation({
    mutationFn: (data: WorkspaceNameFormData) =>
      WorkspacesService.renameWorkspace({
        path: { workspace_id: workspace.id },
        body: data,
      }),
    onSuccess: () => {
      showSuccessToast("Workspace renamed successfully")
      setDialog(null)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const remove = useMutation({
    mutationFn: () =>
      WorkspacesService.deleteWorkspace({
        path: { workspace_id: workspace.id },
      }),
    onSuccess: () => {
      showSuccessToast("Workspace deleted successfully")
      setDialog(null)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  // The dialogs live outside the menu, so closing the menu does not close them
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label="Workspace actions">
            <EllipsisVertical />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setDialog("employees")}>
            <Users />
            Manage Employees
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => setDialog("rename")}>
            <Pencil />
            Rename Workspace
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem
            variant="destructive"
            onSelect={() => setDialog("delete")}
          >
            <Trash2 />
            Delete Workspace
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      <WorkspaceNameDialog
        open={dialog === "rename"}
        onOpenChange={onOpenChange}
        title="Rename Workspace"
        description="No two Workspaces can share a name."
        initialName={workspace.name}
        pending={rename.isPending}
        onSubmit={(data) => rename.mutate(data)}
      />

      <WorkspaceEmployees
        workspace={workspace}
        open={dialog === "employees"}
        onOpenChange={onOpenChange}
      />

      <Dialog open={dialog === "delete"} onOpenChange={onOpenChange}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Delete Workspace</DialogTitle>
            <DialogDescription>
              Delete <strong>{workspace.name}</strong>? Every Employee in it
              stops belonging to it. A Workspace that contains Documents cannot
              be deleted. This cannot be undone.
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
