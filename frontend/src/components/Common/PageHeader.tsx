interface PageHeaderProps {
  title: string
  description?: React.ReactNode
  /** What can be done from this page, such as publishing */
  actions?: React.ReactNode
}

export function PageHeader({ title, description, actions }: PageHeaderProps) {
  return (
    <header className="flex flex-col gap-4 @2xl:flex-row @2xl:items-start @2xl:justify-between">
      <div className="flex min-w-0 flex-col gap-1">
        <h1 className="text-3xl heading break-words">{title}</h1>
        {description && (
          <div className="text-muted-foreground">{description}</div>
        )}
      </div>
      {actions && <div className="flex shrink-0 gap-2">{actions}</div>}
    </header>
  )
}
