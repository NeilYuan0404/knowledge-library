import { Link, linkOptions } from "@tanstack/react-router"
import { Menu } from "lucide-react"

import { Button } from "@/components/ui/button"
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
    link: linkOptions({ to: "/", activeOptions: { exact: true } }),
  },
  { title: "Documents", link: linkOptions({ to: "/documents" }) },
  { title: "Conversations", link: linkOptions({ to: "/conversations" }) },
]

const administratorDestinations = [
  ...userDestinations,
  { title: "Workspaces", link: linkOptions({ to: "/workspaces" }) },
  { title: "Users", link: linkOptions({ to: "/users" }) },
]

interface DestinationsProps {
  isAdministrator: boolean
}

const destinationsFor = ({ isAdministrator }: DestinationsProps) =>
  isAdministrator ? administratorDestinations : userDestinations

export function Destinations(props: DestinationsProps) {
  return (
    <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
      {destinationsFor(props).map(({ title, link }) => (
        <Link
          key={title}
          {...link}
          className="rounded-md px-2.5 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground aria-[current=page]:bg-primary/10 aria-[current=page]:text-primary"
        >
          {title}
        </Link>
      ))}
    </nav>
  )
}

// The same destinations on a narrow screen
export function DestinationsMenu(props: DestinationsProps) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" className="-ml-2 md:hidden">
          <Menu />
          <span className="sr-only">Menu</span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="min-w-48 md:hidden">
        {destinationsFor(props).map(({ title, link }) => (
          <DropdownMenuItem key={title} asChild>
            <Link
              {...link}
              className="aria-[current=page]:font-medium aria-[current=page]:text-primary"
            >
              {title}
            </Link>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
