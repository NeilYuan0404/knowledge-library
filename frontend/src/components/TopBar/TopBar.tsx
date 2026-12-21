import { Link } from "@tanstack/react-router"

import { Appearance } from "@/components/Common/Appearance"
import { Wordmark } from "@/components/Common/Wordmark"
import useAuth from "@/hooks/useAuth"
import { Destinations, DestinationsMenu } from "./Destinations"
import { UserMenu } from "./UserMenu"

export function TopBar() {
  const { user: currentUser } = useAuth()
  const isAdministrator = currentUser?.is_administrator ?? false

  return (
    <header className="sticky top-0 z-10 border-b bg-background">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-2 px-4 md:gap-6 md:px-8">
        <DestinationsMenu isAdministrator={isAdministrator} />
        <Link to="/">
          <Wordmark />
        </Link>
        <Destinations isAdministrator={isAdministrator} />
        <div className="ml-auto flex min-w-0 items-center gap-1">
          <Appearance />
          {currentUser && <UserMenu user={currentUser} />}
        </div>
      </div>
    </header>
  )
}
