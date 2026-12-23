import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { UserMinus } from "lucide-react"
import { useState } from "react"

import {
  type UserPublic,
  type WorkspacePublic,
  WorkspacesService,
} from "@/client"
import { CenteredMessage } from "@/components/Common/CenteredMessage"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { readAllPages } from "@/utils/readAllPages"
import { readAllUsers } from "@/utils/readAllUsers"

interface WorkspaceUsersProps {
  workspace: WorkspacePublic
  open: boolean
  onOpenChange: (open: boolean) => void
}

const userLabel = (user: UserPublic) =>
  user.full_name ? `${user.email} (${user.full_name})` : user.email

const WorkspaceUsers = ({
  workspace,
  open,
  onOpenChange,
}: WorkspaceUsersProps) => {
  const [selected, setSelected] = useState("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const inWorkspaceKey = ["workspaces", workspace.id, "users"]

  const inWorkspace = useQuery({
    queryKey: inWorkspaceKey,
    queryFn: () =>
      readAllPages(async (skip, limit) => {
        const { data: page } = await WorkspacesService.readWorkspaceUsers({
          path: { workspace_id: workspace.id },
          query: { skip, limit },
        })
        return page
      }),
    enabled: open,
  })
  const users = useQuery({
    queryKey: ["users"],
    queryFn: readAllUsers,
    enabled: open,
  })

  const inWorkspaceIds = new Set(inWorkspace.data?.data.map((user) => user.id))
  const candidates =
    users.data?.data.filter((user) => !inWorkspaceIds.has(user.id)) ?? []

  const onSettled = () =>
    queryClient.invalidateQueries({ queryKey: inWorkspaceKey })

  const add = useMutation({
    mutationFn: (userId: string) =>
      WorkspacesService.addUserToWorkspace({
        path: { workspace_id: workspace.id, user_id: userId },
      }),
    onSuccess: () => {
      showSuccessToast("User added to the Workspace")
      setSelected("")
    },
    onError: handleError.bind(showErrorToast),
    onSettled,
  })

  const remove = useMutation({
    mutationFn: (userId: string) =>
      WorkspacesService.removeUserFromWorkspace({
        path: { workspace_id: workspace.id, user_id: userId },
      }),
    onSuccess: () => showSuccessToast("User removed from the Workspace"),
    onError: handleError.bind(showErrorToast),
    onSettled,
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="grid-cols-1 sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Users in {workspace.name}</DialogTitle>
          <DialogDescription>
            Choose which Users belong to this Workspace.
          </DialogDescription>
        </DialogHeader>

        {users.isError && !users.data ? (
          <LoadFailed
            message="The Users to add could not be loaded."
            onRetry={() => users.refetch()}
          />
        ) : (
          <div className="flex gap-2">
            <Select value={selected} onValueChange={setSelected}>
              <SelectTrigger aria-label="User" className="flex-1 min-w-0">
                <SelectValue
                  placeholder={
                    users.isSuccess && candidates.length === 0
                      ? "Every User already belongs"
                      : "Choose a User"
                  }
                />
              </SelectTrigger>
              <SelectContent>
                {candidates.map((user) => (
                  <SelectItem key={user.id} value={user.id}>
                    {userLabel(user)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <LoadingButton
              loading={add.isPending}
              disabled={!selected}
              onClick={() => add.mutate(selected)}
            >
              Add
            </LoadingButton>
          </div>
        )}

        {inWorkspace.isPending ? (
          <div className="flex flex-col gap-2">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : !inWorkspace.data ? (
          <LoadFailed
            message="The Users in this Workspace could not be loaded."
            onRetry={() => inWorkspace.refetch()}
          />
        ) : inWorkspace.data.data.length ? (
          <ul className="max-h-80 divide-y overflow-y-auto rounded-lg border bg-card">
            {inWorkspace.data.data.map((user) => (
              <li
                key={user.id}
                className="flex items-center justify-between gap-2 px-4 py-2"
              >
                <span className="truncate">{userLabel(user)}</span>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Remove ${user.email}`}
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(user.id)}
                >
                  <UserMinus />
                  Remove
                </Button>
              </li>
            ))}
          </ul>
        ) : (
          <CenteredMessage>
            No User belongs to this Workspace yet.
          </CenteredMessage>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default WorkspaceUsers
