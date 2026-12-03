import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Badge, Button, Card, CardContent, CardHeader, EmptyState, MessageBubble, Modal, Skeleton, ToastProvider, useToast } from '.'

afterEach(cleanup)

describe('shared components', () => {
  it('renders a typed button variant and forwards native props', () => {
    render(<Button variant="secondary" size="sm" disabled>Save</Button>)

    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    expect(screen.getByRole('button')).toHaveClass('button-secondary', 'button-sm')
  })

  it('renders a semantic badge tone', () => {
    render(<Badge tone="green">Ready</Badge>)

    expect(screen.getByText('Ready')).toHaveClass('badge-green')
  })

  it('composes card regions accessibly', () => {
    render(
      <Card aria-label="Ticket summary">
        <CardHeader>Overview</CardHeader>
        <CardContent>Four tickets need attention.</CardContent>
      </Card>,
    )

    expect(screen.getByRole('region', { name: 'Ticket summary' })).toHaveTextContent('Overview')
    expect(screen.getByText('Four tickets need attention.')).toBeInTheDocument()
  })

  it('renders a message with sender and timestamp', () => {
    render(
      <MessageBubble role="assistant" name="Atlas" timestamp="Just now">
        I found the answer.
      </MessageBubble>,
    )

    expect(screen.getByRole('article', { name: 'Atlas message' })).toHaveTextContent('I found the answer.')
    expect(screen.getByText('Just now')).toBeInTheDocument()
  })

  it('renders an empty-state call to action', () => {
    render(
      <EmptyState
        title="No conversations"
        description="Start a conversation to see it here."
        action={<Button>Start one</Button>}
      />,
    )

    expect(screen.getByRole('region', { name: 'No conversations' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start one' })).toBeInTheDocument()
  })

  it('renders skeleton dimensions without exposing them to assistive technology', () => {
    const { container } = render(<Skeleton width="80%" height="16px" />)

    expect(container.firstChild).toHaveAttribute('aria-hidden', 'true')
    expect(container.firstChild).toHaveStyle({ width: '80%', height: '16px' })
  })

  it('opens a modal, closes on escape, and calls the close handler', () => {
    const onClose = vi.fn()
    render(
      <Modal open title="Confirm" onClose={onClose}>
        Are you sure?
      </Modal>,
    )

    expect(screen.getByRole('dialog', { name: 'Confirm' })).toBeInTheDocument()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(onClose).toHaveBeenCalledOnce()
  })

  it('does not render a closed modal', () => {
    render(<Modal open={false} title="Hidden" onClose={vi.fn()}>Hidden content</Modal>)

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('announces and dismisses toasts', () => {
    function ToastTrigger() {
      const { showToast } = useToast()
      return <Button onClick={() => showToast('Saved', 'Your changes are saved.')}>Show notification</Button>
    }

    render(<ToastProvider><ToastTrigger /></ToastProvider>)
    fireEvent.click(screen.getByRole('button', { name: 'Show notification' }))

    expect(screen.getByRole('status')).toHaveTextContent('Your changes are saved.')
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss Saved' }))
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('requires toast consumers to be inside the provider', () => {
    function InvalidConsumer() {
      useToast()
      return null
    }

    expect(() => render(<InvalidConsumer />)).toThrow('useToast must be used within a ToastProvider')
  })
})
