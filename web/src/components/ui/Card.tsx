import type { HTMLAttributes, ReactNode } from 'react'

export interface CardProps extends HTMLAttributes<HTMLElement> {
  children: ReactNode
}

export interface CardSectionProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode
}

export function Card({ className = '', children, ...props }: CardProps) {
  return (
    <section
      className={`card rounded-card border border-ink-100 bg-surface shadow-card${className ? ` ${className}` : ''}`}
      {...props}
    >
      {children}
    </section>
  )
}

export function CardHeader({
  className = '',
  children,
  ...props
}: CardSectionProps) {
  return (
    <header
      className={`card-header${className ? ` ${className}` : ''}`}
      {...props}
    >
      {children}
    </header>
  )
}

export function CardContent({
  className = '',
  children,
  ...props
}: CardSectionProps) {
  return (
    <div
      className={`card-content${className ? ` ${className}` : ''}`}
      {...props}
    >
      {children}
    </div>
  )
}
