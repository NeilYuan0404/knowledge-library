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
import { readAllPages } from "@/utils/readAllPages"

interface WorkspaceEmployeesProps {
  workspace: WorkspacePublic
  open: boolean
  onOpenChange: (open: boolean) => void
}

const employeeLabel = (employee: EmployeePublic) =>
  employee.full_name
    ? `${employee.email} (${employee.full_name})`
    : employee.email

const WorkspaceEmployees = ({
  workspace,
  open,
  onOpenChange,
}: WorkspaceEmployeesProps) => {
  const [selected, setSelected] = useState("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const inWorkspaceKey = ["workspaces", workspace.id, "employees"]

  const inWorkspace = useQuery({
    queryKey: inWorkspaceKey,
    queryFn: () =>
      readAllPages(async (skip, limit) => {
        const { data: page } = await WorkspacesService.readWorkspaceEmployees({
          path: { workspace_id: workspace.id },
          query: { skip, limit },
        })
        return page
      }),
    enabled: open,
  })
  const employees = useQuery({
    queryKey: ["employees"],
    queryFn: () =>
      readAllPages(async (skip, limit) => {
        const { data: page } = await EmployeesService.readEmployees({
          query: { skip, limit },
        })
        return page
      }),
    enabled: open,
  })

  const inWorkspaceIds = new Set(
    inWorkspace.data?.data.map((employee) => employee.id),
  )
  const candidates =
    employees.data?.data.filter(
      (employee) => !inWorkspaceIds.has(employee.id),
    ) ?? []

  const onSettled = () =>
    queryClient.invalidateQueries({ queryKey: inWorkspaceKey })

  const add = useMutation({
    mutationFn: (employeeId: string) =>
      WorkspacesService.addEmployeeToWorkspace({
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
      WorkspacesService.removeEmployeeFromWorkspace({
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
          <DialogTitle>Employees in {workspace.name}</DialogTitle>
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

        {inWorkspace.isPending ? (
          <div className="flex flex-col gap-2">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : inWorkspace.data?.data.length ? (
          <ul className="flex flex-col divide-y max-h-80 overflow-y-auto">
            {inWorkspace.data.data.map((employee) => (
              <li
                key={employee.id}
                className="flex items-center justify-between gap-2 py-2"
              >
                <span className="truncate">{employeeLabel(employee)}</span>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Remove ${employee.email}`}
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(employee.id)}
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

export default WorkspaceEmployees
