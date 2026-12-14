import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { useState } from "react"

import { WorkspacesService } from "@/client"
import { Button } from "@/components/ui/button"
import { DialogTrigger } from "@/components/ui/dialog"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import WorkspaceNameDialog, {
  type WorkspaceNameFormData,
} from "./WorkspaceNameDialog"

const AddWorkspace = () => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: (data: WorkspaceNameFormData) =>
      WorkspacesService.createWorkspace({ body: data }),
    onSuccess: () => {
      showSuccessToast("Workspace created successfully")
      setIsOpen(false)
    },
    // The server explains why it refused, e.g. a name already in use
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: ["workspaces"] }),
  })

  return (
    <WorkspaceNameDialog
      open={isOpen}
      onOpenChange={setIsOpen}
      trigger={
        <DialogTrigger asChild>
          <Button className="my-4">
            <Plus className="mr-2" />
            Add Workspace
          </Button>
        </DialogTrigger>
      }
      title="Add Workspace"
      description="No two Workspaces can share a name."
      initialName=""
      pending={mutation.isPending}
      onSubmit={(data) => mutation.mutate(data)}
    />
  )
}

export default AddWorkspace
