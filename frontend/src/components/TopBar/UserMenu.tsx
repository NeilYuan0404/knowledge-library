import { Link } from "@tanstack/react-router"
import { CircleUserRound, LogOut, Settings } from "lucide-react"

import type { UserPublic } from "@/client"
import { IconControl } from "@/components/Common/IconControl"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useAuth from "@/hooks/useAuth"

function NameAndEmail({ user }: { user: UserPublic }) {
  return (
    <>
      {user.full_name && (
        <span className="block truncate text-sm font-medium">
          {user.full_name}
        </span>
      )}
      <span className="block truncate text-xs font-normal text-muted-foreground">
        {user.email}
      </span>
    </>
  )
}

export function UserMenu({ user }: { user: UserPublic }) {
  const { logout } = useAuth()

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <IconControl icon={CircleUserRound} name="Account" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="max-w-72 min-w-56">
        <DropdownMenuLabel>
          <NameAndEmail user={user} />
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/settings">
            <Settings />
            User Settings
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem onClick={logout}>
          <LogOut />
          Log Out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
