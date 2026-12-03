import type { ReactNode } from 'react'

export interface EmptyStateProps {
  icon?: ReactNode
  title: string
  description: string
  action?: ReactNode
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: EmptyStateProps) {
  return (
    <section className="empty-state" aria-label={title}>
      {icon && <span className="empty-state-icon">{icon}</span>}
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </section>
  )
}
