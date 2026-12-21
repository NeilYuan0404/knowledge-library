import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { Suspense } from "react"

import { type UserPublic, UsersService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import PendingUsers from "@/components/Pending/PendingUsers"
import AddUser from "@/components/Users/AddUser"
import { columns, type UserTableData } from "@/components/Users/columns"
import useAuth from "@/hooks/useAuth"
import { readAllPages } from "@/utils/readAllPages"

function getUsersQueryOptions() {
  return {
    queryFn: () =>
      readAllPages(async (skip, limit) => {
        const { data: page } = await UsersService.readUsers({
          query: { skip, limit },
        })
        return page
      }),
    queryKey: ["users"],
  }
}

export const Route = createFileRoute("/_layout/users")({
  component: Users,
  beforeLoad: async () => {
    const { data: user } = await UsersService.readUserMe()
    if (!user.is_administrator) {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Users - Knowledge Library",
      },
    ],
  }),
})

function UsersTableContent() {
  const { user: currentUser } = useAuth()
  const { data: users } = useSuspenseQuery(getUsersQueryOptions())

  const tableData: UserTableData[] = users.data.map((user: UserPublic) => ({
    ...user,
    isCurrentUser: currentUser?.id === user.id,
  }))

  return <DataTable columns={columns} data={tableData} />
}

function UsersTable() {
  return (
    <Suspense fallback={<PendingUsers />}>
      <UsersTableContent />
    </Suspense>
  )
}

function Users() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Users</h1>
          <p className="text-muted-foreground">
            Manage User accounts and permissions
          </p>
        </div>
        <AddUser />
      </div>
      <UsersTable />
    </div>
  )
}
