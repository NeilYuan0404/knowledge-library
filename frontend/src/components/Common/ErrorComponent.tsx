import { Link } from "@tanstack/react-router"
import { Button } from "@/components/ui/button"

const ErrorComponent = () => {
  return (
    <main
      className="flex min-h-svh flex-col items-center justify-center gap-6 px-4 text-center"
      data-testid="error-component"
    >
      <div className="flex flex-col gap-1">
        <p className="text-sm font-medium text-muted-foreground">Error</p>
        <h1 className="text-3xl font-semibold tracking-tight">Oops!</h1>
        <p className="text-muted-foreground">
          Something went wrong. Please try again.
        </p>
      </div>
      <Button asChild>
        <Link to="/">Go Home</Link>
      </Button>
    </main>
  )
}

export default ErrorComponent
