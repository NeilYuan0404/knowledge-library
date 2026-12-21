import { Link } from "@tanstack/react-router"
import { ChevronDown, LogOut, Settings } from "lucide-react"

import type { UserPublic } from "@/client"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useAuth from "@/hooks/useAuth"
import { getInitials } from "@/utils"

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
        <Button
          variant="ghost"
          className="h-10 min-w-0 px-1.5"
          data-testid="user-menu"
        >
          <Avatar className="size-8" aria-hidden>
            <AvatarFallback className="bg-primary/15 text-xs text-primary">
              {getInitials(user.full_name || "User")}
            </AvatarFallback>
          </Avatar>
          {/* Named for a screen reader even where there is no room to show it */}
          <span className="sr-only lg:not-sr-only lg:max-w-44 lg:text-left lg:leading-tight">
            <NameAndEmail user={user} />
          </span>
          <ChevronDown className="hidden text-muted-foreground lg:block" />
        </Button>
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
