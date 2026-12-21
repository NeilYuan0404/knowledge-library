/** Said in place of content there is none of, such as an empty list. */
export function CenteredMessage({ children }: { children: React.ReactNode }) {
  return (
    <div className="py-8 text-center text-muted-foreground">{children}</div>
  )
}
