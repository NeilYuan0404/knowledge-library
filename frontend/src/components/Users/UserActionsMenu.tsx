import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  EllipsisVertical,
  ShieldMinus,
  ShieldPlus,
  UserCheck,
  UserX,
} from "lucide-react"
import { useState } from "react"

import { type UserPublic, UsersService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useAuth from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import EditUser from "./EditUser"

interface UserActionsMenuProps {
  user: UserPublic
}

type AccountChange = { is_active: boolean } | { is_administrator: boolean }

const successMessage = (change: AccountChange): string => {
  if ("is_active" in change) {
    return change.is_active ? "User re-enabled" : "User disabled"
  }
  return change.is_administrator
    ? "User appointed as Administrator"
    : "Administrator dismissed"
}

export const UserActionsMenu = ({ user }: UserActionsMenuProps) => {
  const [open, setOpen] = useState(false)
  const { user: currentUser } = useAuth()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: (change: AccountChange) =>
      UsersService.updateUser({
        path: { user_id: user.id },
        body: change,
      }),
    onSuccess: (_, change) => showSuccessToast(successMessage(change)),
    // The server explains why it refused, e.g. the last Administrator
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["users"] }),
  })

  // Nobody can disable or dismiss themself, so offer nothing for one's own row
  if (user.id === currentUser?.id) {
    return null
  }

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="User actions">
          <EllipsisVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <EditUser user={user} onSuccess={() => setOpen(false)} />
        <DropdownMenuSeparator />
        {user.is_administrator ? (
          <DropdownMenuItem
            disabled={mutation.isPending}
            onSelect={() => mutation.mutate({ is_administrator: false })}
          >
            <ShieldMinus />
            Dismiss as Administrator
          </DropdownMenuItem>
        ) : (
          <DropdownMenuItem
            disabled={mutation.isPending}
            onSelect={() => mutation.mutate({ is_administrator: true })}
          >
            <ShieldPlus />
            Appoint as Administrator
          </DropdownMenuItem>
        )}
        {user.is_active ? (
          <DropdownMenuItem
            variant="destructive"
            disabled={mutation.isPending}
            onSelect={() => mutation.mutate({ is_active: false })}
          >
            <UserX />
            Disable User
          </DropdownMenuItem>
        ) : (
          <DropdownMenuItem
            disabled={mutation.isPending}
            onSelect={() => mutation.mutate({ is_active: true })}
          >
            <UserCheck />
            Re-enable User
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
