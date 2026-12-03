import type { ButtonHTMLAttributes } from 'react'

export type ButtonVariant = 'primary' | 'secondary' | 'ghost'
export type ButtonSize = 'sm' | 'md' | 'lg' | 'icon'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
}

const variantClasses: Record<ButtonVariant, string> = {
  primary: 'bg-atlas-500 text-white hover:bg-atlas-600',
  secondary: 'border border-ink-200 bg-surface text-ink-700 hover:border-atlas-400',
  ghost: 'bg-transparent text-ink-700 hover:bg-atlas-50',
}

const sizeClasses: Record<ButtonSize, string> = {
  sm: 'min-h-8 rounded-lg px-3',
  md: 'min-h-10 rounded-lg px-4',
  lg: 'min-h-11 rounded-xl px-5',
  icon: 'size-9 rounded-lg',
}

export function Button({
  variant = 'primary',
  size = 'md',
  className = '',
  type = 'button',
  ...props
}: ButtonProps) {
  return (
    <button
      className={`button inline-flex items-center justify-center gap-2 font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 button-${variant} button-${size} ${variantClasses[variant]} ${sizeClasses[size]}${className ? ` ${className}` : ''}`}
      type={type}
      {...props}
    />
  )
}
