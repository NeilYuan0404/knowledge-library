import { Appearance } from "@/components/Common/Appearance"
import { Card, CardContent } from "@/components/ui/card"

interface AuthLayoutProps {
  children: React.ReactNode
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="relative flex min-h-svh items-center justify-center px-4 py-16">
      <div className="absolute top-3 right-4">
        <Appearance />
      </div>
      <main className="w-full max-w-sm">
        <Card className="py-8">
          <CardContent>{children}</CardContent>
        </Card>
      </main>
    </div>
  )
}
