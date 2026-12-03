import type { HTMLAttributes, ReactNode } from 'react'

export type BadgeTone = 'violet' | 'green' | 'blue' | 'amber' | 'neutral'

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone
  children: ReactNode
}

const toneClasses: Record<BadgeTone, string> = {
  violet: 'bg-atlas-100 text-atlas-600',
  green: 'bg-success-100 text-success-600',
  blue: 'bg-info-100 text-info-600',
  amber: 'bg-warning-100 text-warning-600',
  neutral: 'bg-ink-100 text-ink-700',
}

export function Badge({
  tone = 'neutral',
  className = '',
  children,
  ...props
}: BadgeProps) {
  return (
    <span
      className={`badge inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold badge-${tone} ${toneClasses[tone]}${className ? ` ${className}` : ''}`}
      {...props}
    >
      {children}
    </span>
  )
}
