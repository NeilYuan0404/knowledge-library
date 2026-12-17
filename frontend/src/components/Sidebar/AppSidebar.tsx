import {
  FileText,
  FolderKanban,
  Home,
  MessagesSquare,
  Users,
} from "lucide-react"

import { SidebarAppearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
} from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import { Employee } from "./Employee"
import { type Item, Main } from "./Main"

const baseItems: Item[] = [
  { icon: Home, title: "Dashboard", path: "/" },
  { icon: FileText, title: "Documents", path: "/documents" },
  { icon: MessagesSquare, title: "Ask a question", path: "/conversations" },
]

export function AppSidebar() {
  const { employee: currentEmployee } = useAuth()

  const items = currentEmployee?.is_administrator
    ? [
        ...baseItems,
        { icon: FolderKanban, title: "Workspaces", path: "/workspaces" },
        { icon: Users, title: "Employees", path: "/employees" },
      ]
    : baseItems

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="px-4 py-6 group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:items-center">
        <Logo variant="responsive" />
      </SidebarHeader>
      <SidebarContent>
        <Main items={items} />
      </SidebarContent>
      <SidebarFooter>
        <SidebarAppearance />
        <Employee employee={currentEmployee} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
