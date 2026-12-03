import type { ReactNode } from 'react'
import { Sparkles } from 'lucide-react'

export interface MessageBubbleProps {
  role: 'assistant' | 'user'
  name: string
  timestamp: string
  children: ReactNode
}

export function MessageBubble({
  role,
  name,
  timestamp,
  children,
}: MessageBubbleProps) {
  return (
    <article
      className={`message-bubble message-bubble-${role}`}
      aria-label={`${name} message`}
    >
      <span className="message-avatar" aria-hidden="true">
        {role === 'assistant' ? <Sparkles size={15} /> : 'AM'}
      </span>
      <div className="message-content">
        <div className="message-meta">
          <strong>{name}</strong>
          <time>{timestamp}</time>
        </div>
        <div className="message-text">{children}</div>
      </div>
    </article>
  )
}
