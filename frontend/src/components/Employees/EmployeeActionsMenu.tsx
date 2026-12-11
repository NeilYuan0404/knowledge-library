import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  EllipsisVertical,
  ShieldMinus,
  ShieldPlus,
  UserCheck,
  UserX,
} from "lucide-react"
import { useState } from "react"

import { type EmployeePublic, EmployeesService } from "@/client"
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
import EditEmployee from "./EditEmployee"

interface EmployeeActionsMenuProps {
  employee: EmployeePublic
}

type AccountChange = { is_active: boolean } | { is_administrator: boolean }

const successMessage = (change: AccountChange): string => {
  if ("is_active" in change) {
    return change.is_active ? "Employee re-enabled" : "Employee disabled"
  }
  return change.is_administrator
    ? "Employee appointed as Administrator"
    : "Administrator dismissed"
}

export const EmployeeActionsMenu = ({ employee }: EmployeeActionsMenuProps) => {
  const [open, setOpen] = useState(false)
  const { employee: currentEmployee } = useAuth()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: (change: AccountChange) =>
      EmployeesService.updateEmployee({
        path: { employee_id: employee.id },
        body: change,
      }),
    onSuccess: (_, change) => showSuccessToast(successMessage(change)),
    // The server explains why it refused, e.g. the last Administrator
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["employees"] }),
  })

  // Nobody can disable or dismiss themself, so offer nothing for one's own row
  if (employee.id === currentEmployee?.id) {
    return null
  }

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="Employee actions">
          <EllipsisVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <EditEmployee employee={employee} onSuccess={() => setOpen(false)} />
        <DropdownMenuSeparator />
        {employee.is_administrator ? (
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
        {employee.is_active ? (
          <DropdownMenuItem
            variant="destructive"
            disabled={mutation.isPending}
            onSelect={() => mutation.mutate({ is_active: false })}
          >
            <UserX />
            Disable Employee
          </DropdownMenuItem>
        ) : (
          <DropdownMenuItem
            disabled={mutation.isPending}
            onSelect={() => mutation.mutate({ is_active: true })}
          >
            <UserCheck />
            Re-enable Employee
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
