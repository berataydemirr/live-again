"use client"

import { IconX } from "@tabler/icons-react"

import { cn } from "@workspace/ui/lib/utils"

export function MistPanel({
  title,
  subtitle,
  onClose,
  children,
  footer,
  className,
}: {
  title: string
  subtitle?: string
  onClose: () => void
  children: React.ReactNode
  footer?: React.ReactNode
  className?: string
}) {
  return (
    <section
      role="dialog"
      aria-label={title}
      className={cn(
        "mist-panel pointer-events-auto fixed z-30 flex flex-col",
        "inset-x-3 bottom-3 max-h-[calc(100dvh-5.5rem)]",
        "md:inset-x-auto md:top-20 md:right-5 md:bottom-auto md:max-h-[min(78vh,840px)] md:w-[min(420px,44vw)]",
        className
      )}
    >
      <header className="flex items-start justify-between gap-3 px-6 pt-5 pb-3">
        <div className="min-w-0">
          <h2 className="truncate font-heading text-2xl text-foreground">
            {title}
          </h2>
          {subtitle && (
            <p className="mt-0.5 truncate text-xs text-muted-foreground">
              {subtitle}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Kapat"
          className="grid size-8 shrink-0 place-items-center rounded-full text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
        >
          <IconX className="size-4" />
        </button>
      </header>

      <div className="mist-scroll flex-1 overflow-y-auto px-6 pb-5">
        {children}
      </div>

      {footer && (
        <footer className="border-t border-border/50 px-6 py-3">
          {footer}
        </footer>
      )}
    </section>
  )
}
