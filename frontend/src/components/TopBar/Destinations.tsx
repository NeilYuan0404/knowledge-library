import { Link, linkOptions } from "@tanstack/react-router"
import { FileText, History, House, LayoutGrid, Menu, Users } from "lucide-react"

import { IconControl } from "@/components/Common/IconControl"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

// A link is current on its child routes too, so a Document keeps Documents
// highlighted. Every route is a child of Home, which must match exactly.
const userDestinations = [
  {
    title: "Home",
    icon: House,
    link: linkOptions({ to: "/", activeOptions: { exact: true } }),
  },
  {
    title: "Documents",
    icon: FileText,
    link: linkOptions({ to: "/documents" }),
  },
  {
    title: "Conversations",
    icon: History,
    link: linkOptions({ to: "/conversations" }),
  },
]

const administratorDestinations = [
  ...userDestinations,
  {
    title: "Workspaces",
    icon: LayoutGrid,
    link: linkOptions({ to: "/workspaces" }),
  },
  { title: "Users", icon: Users, link: linkOptions({ to: "/users" }) },
]

interface DestinationsProps {
  isAdministrator: boolean
}

const destinationsFor = ({ isAdministrator }: DestinationsProps) =>
  isAdministrator ? administratorDestinations : userDestinations

export function Destinations(props: DestinationsProps) {
  return (
    <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
      {destinationsFor(props).map(({ title, icon, link }) => (
        <IconControl
          key={title}
          icon={icon}
          name={title}
          link={link}
          className="aria-[current=page]:bg-primary/10 aria-[current=page]:text-primary"
        />
      ))}
    </nav>
  )
}

// The same destinations on a narrow screen, their names always visible
export function DestinationsMenu(props: DestinationsProps) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <IconControl icon={Menu} name="Menu" className="-ml-2 md:hidden" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="min-w-48 md:hidden">
        {destinationsFor(props).map(({ title, icon: Icon, link }) => (
          <DropdownMenuItem key={title} asChild>
            <Link
              {...link}
              className="aria-[current=page]:font-medium aria-[current=page]:text-primary"
            >
              <Icon />
              {title}
            </Link>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
