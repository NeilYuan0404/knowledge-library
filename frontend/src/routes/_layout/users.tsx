import { useQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"

import { type UserPublic, UsersService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { PageHeader } from "@/components/Common/PageHeader"
import PendingUsers from "@/components/Pending/PendingUsers"
import AddUser from "@/components/Users/AddUser"
import { columns, type UserTableData } from "@/components/Users/columns"
import useAuth from "@/hooks/useAuth"
import { readAllUsers } from "@/utils/readAllUsers"

function getUsersQueryOptions() {
  return {
    queryFn: readAllUsers,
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

function UsersTable() {
  const { user: currentUser } = useAuth()
  const { data: users, isPending, refetch } = useQuery(getUsersQueryOptions())

  if (isPending) return <PendingUsers />
  if (!users) {
    return (
      <LoadFailed
        message="Users could not be loaded."
        onRetry={() => refetch()}
      />
    )
  }

  const tableData: UserTableData[] = users.data.map((user: UserPublic) => ({
    ...user,
    isCurrentUser: currentUser?.id === user.id,
  }))

  return <DataTable columns={columns} data={tableData} />
}

function Users() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title="Users"
        description="Manage User accounts and permissions"
        actions={<AddUser />}
      />
      <UsersTable />
    </div>
  )
}
