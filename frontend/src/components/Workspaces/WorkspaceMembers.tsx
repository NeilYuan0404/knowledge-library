import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { UserMinus } from "lucide-react"
import { useState } from "react"

import {
  type EmployeePublic,
  EmployeesService,
  type WorkspacePublic,
  WorkspacesService,
} from "@/client"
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

interface WorkspaceMembersProps {
  workspace: WorkspacePublic
  open: boolean
  onOpenChange: (open: boolean) => void
}

const employeeLabel = (employee: EmployeePublic) =>
  employee.full_name
    ? `${employee.email} (${employee.full_name})`
    : employee.email

const WorkspaceMembers = ({
  workspace,
  open,
  onOpenChange,
}: WorkspaceMembersProps) => {
  const [selected, setSelected] = useState("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const membersKey = ["workspaces", workspace.id, "members"]

  const members = useQuery({
    queryKey: membersKey,
    queryFn: async () =>
      (
        await WorkspacesService.readWorkspaceMembers({
          path: { workspace_id: workspace.id },
          query: { skip: 0, limit: 100 },
        })
      ).data,
    enabled: open,
  })
  const employees = useQuery({
    queryKey: ["employees"],
    queryFn: async () =>
      (await EmployeesService.readEmployees({ query: { skip: 0, limit: 100 } }))
        .data,
    enabled: open,
  })

  const memberIds = new Set(members.data?.data.map((member) => member.id))
  const candidates =
    employees.data?.data.filter((employee) => !memberIds.has(employee.id)) ?? []

  const onSettled = () =>
    queryClient.invalidateQueries({ queryKey: membersKey })

  const add = useMutation({
    mutationFn: (employeeId: string) =>
      WorkspacesService.addWorkspaceMember({
        path: { workspace_id: workspace.id, employee_id: employeeId },
      }),
    onSuccess: () => {
      showSuccessToast("Employee added to the Workspace")
      setSelected("")
    },
    onError: handleError.bind(showErrorToast),
    onSettled,
  })

  const remove = useMutation({
    mutationFn: (employeeId: string) =>
      WorkspacesService.removeWorkspaceMember({
        path: { workspace_id: workspace.id, employee_id: employeeId },
      }),
    onSuccess: () => showSuccessToast("Employee removed from the Workspace"),
    onError: handleError.bind(showErrorToast),
    onSettled,
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Members of {workspace.name}</DialogTitle>
          <DialogDescription>
            Choose which Employees belong to this Workspace.
          </DialogDescription>
        </DialogHeader>

        <div className="flex gap-2">
          <Select value={selected} onValueChange={setSelected}>
            <SelectTrigger aria-label="Employee" className="flex-1 min-w-0">
              <SelectValue
                placeholder={
                  employees.isSuccess && candidates.length === 0
                    ? "Every Employee already belongs"
                    : "Choose an Employee"
                }
              />
            </SelectTrigger>
            <SelectContent>
              {candidates.map((employee) => (
                <SelectItem key={employee.id} value={employee.id}>
                  {employeeLabel(employee)}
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

        {members.isPending ? (
          <div className="flex flex-col gap-2">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : members.data?.data.length ? (
          <ul className="flex flex-col divide-y max-h-80 overflow-y-auto">
            {members.data.data.map((member) => (
              <li
                key={member.id}
                className="flex items-center justify-between gap-2 py-2"
              >
                <span className="truncate">{employeeLabel(member)}</span>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Remove ${member.email}`}
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(member.id)}
                >
                  <UserMinus />
                  Remove
                </Button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground text-sm py-2">
            No Employee belongs to this Workspace yet.
          </p>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default WorkspaceMembers
