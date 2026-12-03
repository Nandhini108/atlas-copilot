import {
  useCallback,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { Check, X } from 'lucide-react'
import { ToastContext } from './ToastContext'

interface ToastMessage {
  id: number
  title: string
  description: string
}

interface ToastProviderProps {
  children: ReactNode
}

export function ToastProvider({ children }: ToastProviderProps) {
  const [toasts, setToasts] = useState<ToastMessage[]>([])

  const dismissToast = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id))
  }, [])

  const showToast = useCallback((title: string, description: string) => {
    const id = Date.now() + Math.random()
    setToasts((current) => [...current, { id, title, description }])
    window.setTimeout(() => {
      setToasts((current) => current.filter((toast) => toast.id !== id))
    }, 4000)
  }, [])

  const contextValue = useMemo(() => ({ showToast }), [showToast])

  return (
    <ToastContext.Provider value={contextValue}>
      {children}
      <div aria-label="Notifications" className="toast-region" role="region">
        {toasts.map((toast) => (
          <div className="toast" key={toast.id} role="status">
            <span className="toast-icon" aria-hidden="true"><Check size={14} /></span>
            <span className="toast-copy">
              <strong>{toast.title}</strong>
              <span>{toast.description}</span>
            </span>
            <button
              aria-label={`Dismiss ${toast.title}`}
              className="toast-close"
              onClick={() => dismissToast(toast.id)}
              type="button"
            >
              <X size={14} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}
