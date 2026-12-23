import { Link } from "@tanstack/react-router"
import { Bot } from "lucide-react"

import { Appearance } from "@/components/Common/Appearance"
import { IconControl } from "@/components/Common/IconControl"
import { Wordmark } from "@/components/Common/Wordmark"
import useAuth from "@/hooks/useAuth"
import { Destinations, DestinationsMenu } from "./Destinations"
import { UserMenu } from "./UserMenu"

interface TopBarProps {
  /** Whether the Conversation panel is open */
  panelOpen: boolean
  onTogglePanel: () => void
  /** The control that opens and closes it, to give focus back to */
  robotRef: React.Ref<HTMLButtonElement>
}

export function TopBar({ panelOpen, onTogglePanel, robotRef }: TopBarProps) {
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
        <div className="ml-auto flex min-w-0 items-center md:gap-1">
          {/* Whose panel it is must be known before it can be opened */}
          {currentUser && (
            <IconControl
              ref={robotRef}
              icon={Bot}
              name="Conversation"
              aria-expanded={panelOpen}
              onClick={onTogglePanel}
              className="aria-expanded:bg-primary/10 aria-expanded:text-primary"
            />
          )}
          <Appearance />
          {currentUser && <UserMenu user={currentUser} />}
        </div>
      </div>
    </header>
  )
}
