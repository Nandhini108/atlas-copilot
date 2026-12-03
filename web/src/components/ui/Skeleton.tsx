import type { HTMLAttributes } from 'react'

export interface SkeletonProps extends HTMLAttributes<HTMLSpanElement> {
  width?: string
  height?: string
}

export function Skeleton({
  width = '100%',
  height = '12px',
  className = '',
  style,
  ...props
}: SkeletonProps) {
  return (
    <span
      aria-hidden="true"
      className={`skeleton${className ? ` ${className}` : ''}`}
      style={{ width, height, ...style }}
      {...props}
    />
  )
}
