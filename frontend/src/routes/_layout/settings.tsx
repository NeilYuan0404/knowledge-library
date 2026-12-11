import { createFileRoute } from "@tanstack/react-router"

import ChangePassword from "@/components/EmployeeSettings/ChangePassword"
import EmployeeInformation from "@/components/EmployeeSettings/EmployeeInformation"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useAuth from "@/hooks/useAuth"

const tabsConfig = [
  { value: "my-profile", title: "My profile", component: EmployeeInformation },
  { value: "password", title: "Password", component: ChangePassword },
]

export const Route = createFileRoute("/_layout/settings")({
  component: EmployeeSettings,
  head: () => ({
    meta: [
      {
        title: "Settings - Knowledge Library",
      },
    ],
  }),
})

function EmployeeSettings() {
  const { employee: currentEmployee } = useAuth()

  if (!currentEmployee) {
    return null
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Employee Settings</h1>
        <p className="text-muted-foreground">
          Manage your account settings and preferences
        </p>
      </div>

      <Tabs defaultValue="my-profile">
        <TabsList>
          {tabsConfig.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.title}
            </TabsTrigger>
          ))}
        </TabsList>
        {tabsConfig.map((tab) => (
          <TabsContent key={tab.value} value={tab.value}>
            <tab.component />
          </TabsContent>
        ))}
      </Tabs>
    </div>
  )
}
