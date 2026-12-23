import { createLink } from "@tanstack/react-router"
import { ArrowLeft } from "lucide-react"

/** Leads from a page to the one it belongs under. */
export const BackLink = createLink(
  ({ children, ...props }: React.ComponentProps<"a">) => (
    <a
      {...props}
      className="flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-primary hover:underline"
    >
      <ArrowLeft className="size-4" />
      {children}
    </a>
  ),
)
