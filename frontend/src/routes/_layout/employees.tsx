import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { Suspense } from "react"

import { type EmployeePublic, EmployeesService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import AddEmployee from "@/components/Employees/AddEmployee"
import { columns, type EmployeeTableData } from "@/components/Employees/columns"
import PendingEmployees from "@/components/Pending/PendingEmployees"
import useAuth from "@/hooks/useAuth"
import { readAllPages } from "@/utils/readAllPages"

function getEmployeesQueryOptions() {
  return {
    queryFn: () =>
      readAllPages(async (skip, limit) => {
        const { data: page } = await EmployeesService.readEmployees({
          query: { skip, limit },
        })
        return page
      }),
    queryKey: ["employees"],
  }
}

export const Route = createFileRoute("/_layout/employees")({
  component: Employees,
  beforeLoad: async () => {
    const { data: employee } = await EmployeesService.readEmployeeMe()
    if (!employee.is_administrator) {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Employees - Knowledge Library",
      },
    ],
  }),
})

function EmployeesTableContent() {
  const { employee: currentEmployee } = useAuth()
  const { data: employees } = useSuspenseQuery(getEmployeesQueryOptions())

  const tableData: EmployeeTableData[] = employees.data.map(
    (employee: EmployeePublic) => ({
      ...employee,
      isCurrentEmployee: currentEmployee?.id === employee.id,
    }),
  )

  return <DataTable columns={columns} data={tableData} />
}

function EmployeesTable() {
  return (
    <Suspense fallback={<PendingEmployees />}>
      <EmployeesTableContent />
    </Suspense>
  )
}

function Employees() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Employees</h1>
          <p className="text-muted-foreground">
            Manage Employee accounts and permissions
          </p>
        </div>
        <AddEmployee />
      </div>
      <EmployeesTable />
    </div>
  )
}
