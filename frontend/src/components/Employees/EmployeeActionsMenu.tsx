import { EllipsisVertical } from "lucide-react"
import { useState } from "react"

import type { EmployeePublic } from "@/client"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useAuth from "@/hooks/useAuth"
import EditEmployee from "./EditEmployee"

interface EmployeeActionsMenuProps {
  employee: EmployeePublic
}

export const EmployeeActionsMenu = ({ employee }: EmployeeActionsMenuProps) => {
  const [open, setOpen] = useState(false)
  const { employee: currentEmployee } = useAuth()

  if (employee.id === currentEmployee?.id) {
    return null
  }

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon">
          <EllipsisVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <EditEmployee employee={employee} onSuccess={() => setOpen(false)} />
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
