import { Link } from "@tanstack/react-router"
import { Button } from "@/components/ui/button"

const NotFound = () => {
  return (
    <main
      className="flex min-h-svh flex-col items-center justify-center gap-6 px-4 text-center"
      data-testid="not-found"
    >
      <div className="flex flex-col gap-1">
        <p className="text-sm font-medium text-muted-foreground">404</p>
        <h1 className="text-3xl font-semibold tracking-tight">Oops!</h1>
        <p className="text-muted-foreground">
          The page you are looking for was not found.
        </p>
      </div>
      <Button asChild>
        <Link to="/">Go Back</Link>
      </Button>
    </main>
  )
}

export default NotFound
