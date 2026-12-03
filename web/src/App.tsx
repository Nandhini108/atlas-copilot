import { useState, type FormEvent } from 'react'
import {
  ArrowUp,
  BookOpen,
  Check,
  ChevronDown,
  CircleHelp,
  Command,
  FileText,
  LayoutDashboard,
  MessageSquareText,
  Plus,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Users,
  Zap,
} from 'lucide-react'
import { Badge, Button, Card, CardContent, CardHeader, MessageBubble, Modal, ToastProvider, useToast } from './components/ui'

const suggestions = [
  { icon: ShieldCheck, title: 'Triage a ticket', detail: 'Find urgency and next steps' },
  { icon: BookOpen, title: 'Search the knowledge base', detail: 'Get answers from your docs' },
  { icon: Users, title: 'Review recent patterns', detail: 'Spot trends across support' },
]

function App() {
  const [dialogOpen, setDialogOpen] = useState(false)
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState<string[]>([])
  const { showToast } = useToast()

  function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmedQuestion = question.trim()
    if (!trimmedQuestion) return

    setMessages((currentMessages) => [...currentMessages, trimmedQuestion])
    setQuestion('')
    showToast('Conversation started', 'Your message is ready for Atlas.')
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="Atlas Copilot home">
          <span className="brand-mark"><Sparkles size={19} strokeWidth={2.2} /></span>
          <span className="brand-name">atlas<span>.</span></span>
        </a>

        <button className="workspace-switcher" type="button" onClick={() => showToast('Workspace', 'You are viewing Acme Support.')}>
          <span className="workspace-avatar">A</span>
          <span className="workspace-copy"><strong>Acme Support</strong><small>Free workspace</small></span>
          <ChevronDown size={16} />
        </button>

        <nav className="primary-nav" aria-label="Main navigation">
          <p className="nav-label">Workspace</p>
          <a className="nav-link active" href="#conversation"><MessageSquareText size={17} /> Conversations <span className="nav-count">4</span></a>
          <a className="nav-link" href="#overview"><LayoutDashboard size={17} /> Overview</a>
          <a className="nav-link" href="#knowledge"><BookOpen size={17} /> Knowledge base</a>
          <a className="nav-link" href="#tickets"><FileText size={17} /> Tickets <Badge tone="violet">New</Badge></a>

          <p className="nav-label nav-label-spaced">Manage</p>
          <a className="nav-link" href="#team"><Users size={17} /> Team</a>
          <a className="nav-link" href="#settings"><Settings size={17} /> Settings</a>
        </nav>

        <div className="sidebar-bottom">
          <div className="plan-card">
            <div className="plan-icon"><Zap size={16} /></div>
            <strong>Make more with Atlas</strong>
            <p>Your copilot gets smarter with every conversation.</p>
            <button type="button" onClick={() => showToast('Coming soon', 'Plan details will be available soon.')}>Explore plans <span>→</span></button>
          </div>
          <button className="profile-button" type="button" onClick={() => showToast('Profile', 'Signed in as Alex Morgan.')}>
            <span className="profile-avatar">AM</span>
            <span className="workspace-copy"><strong>Alex Morgan</strong><small>Support lead</small></span>
            <ChevronDown size={15} />
          </button>
        </div>
      </aside>

      <main className="main-panel" id="conversation">
        <header className="topbar">
          <div className="breadcrumb"><span>Conversations</span><span className="breadcrumb-slash">/</span><strong>New conversation</strong></div>
          <div className="topbar-actions">
            <button className="search-button" type="button" onClick={() => showToast('Search', 'Search is coming in the next Atlas update.')}><Search size={16} /><span>Search</span><kbd><Command size={11} /> K</kbd></button>
            <button className="icon-button help-button" aria-label="Help" type="button" onClick={() => showToast('Help center', 'Your Atlas support resources are on the way.')}><CircleHelp size={18} /></button>
            <span className="topbar-divider" />
            <span className="online-indicator"><i /> All systems operational</span>
          </div>
        </header>

        <div className="content-grid">
          <section className="conversation-column">
            <div className="conversation-heading">
              <div>
                <div className="eyebrow"><span className="eyebrow-dot" /> YOUR AI SUPPORT COPILOT</div>
                <h1>Good morning, Alex <span>✦</span></h1>
                <p>What can I help you figure out today?</p>
              </div>
              <Button variant="secondary" size="sm" onClick={() => setDialogOpen(true)}><Plus size={16} /> New conversation</Button>
            </div>

            {messages.length > 0 ? (
              <div className="message-thread" aria-live="polite">
                {messages.map((message, index) => (
                  <MessageBubble key={`${message}-${index}`} role="user" name="Alex Morgan" timestamp="Just now">
                    {message}
                  </MessageBubble>
                ))}
                <MessageBubble role="assistant" name="Atlas" timestamp="Just now">
                  I’m ready to help. Connect Atlas to your support API to get answers grounded in your workspace.
                </MessageBubble>
              </div>
            ) : (
              <div className="welcome-panel">
                <div className="welcome-icon"><Sparkles size={21} /></div>
                <div className="welcome-copy">
                  <strong>Your support copilot is ready</strong>
                  <span>Ask a question, summarize a ticket, or find the right answer in your knowledge base.</span>
                </div>
                <Badge tone="green"><span className="badge-dot" /> Ready</Badge>
              </div>
            )}

            <div className="suggestion-grid" aria-label="Suggested actions">
              {suggestions.map(({ icon: Icon, title, detail }) => (
                <button className="suggestion-card" key={title} type="button" onClick={() => setQuestion(title)}>
                  <span className="suggestion-icon"><Icon size={17} /></span>
                  <span><strong>{title}</strong><small>{detail}</small></span>
                  <span className="suggestion-arrow">↗</span>
                </button>
              ))}
            </div>

            <form className="composer" onSubmit={submitQuestion}>
              <label className="sr-only" htmlFor="prompt">Message Atlas</label>
              <textarea
                id="prompt"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault()
                    event.currentTarget.form?.requestSubmit()
                  }
                }}
                placeholder="Ask Atlas anything about your support work..."
                rows={2}
              />
              <div className="composer-footer">
                <div className="composer-hint"><Sparkles size={14} /><span>Atlas uses your team’s knowledge to answer</span></div>
                <div className="composer-controls"><span>↵ to send</span><Button variant="primary" size="icon" type="submit" aria-label="Send message" disabled={!question.trim()}><ArrowUp size={17} /></Button></div>
              </div>
            </form>

            <p className="disclaimer">Atlas can make mistakes. Check important information before sharing.</p>
          </section>

          <aside className="insights-column" aria-label="Workspace insights">
            <div className="insight-title"><h2>Today at a glance</h2><button className="icon-button subtle-button" aria-label="More insights" type="button" onClick={() => showToast('Insights', 'Your workspace insights are up to date.')}><span>···</span></button></div>
            <Card className="metric-card">
              <CardContent>
                <div className="metric-topline"><span>Open tickets</span><span className="metric-icon purple"><FileText size={16} /></span></div>
                <div className="metric-number">24 <span className="metric-change">↓ 12%</span></div>
                <p>Compared to yesterday</p>
                <div className="mini-chart" aria-label="Open ticket count trending down">
                  {[48, 62, 51, 72, 59, 78, 64, 87, 67, 55, 72, 46, 60, 38].map((height, index) => <i key={index} style={{ height: `${height}%` }} />)}
                </div>
              </CardContent>
            </Card>

            <Card className="metric-card">
              <CardContent>
                <div className="metric-topline"><span>Avg. first response</span><span className="metric-icon green"><Zap size={16} /></span></div>
                <div className="metric-number">8<span className="metric-unit">m</span> 42<span className="metric-unit">s</span> <span className="metric-change positive">↓ 2m 10s</span></div>
                <p>You’re replying faster this week</p>
              </CardContent>
            </Card>

            <Card className="activity-card">
              <CardHeader><div><h3>Recent activity</h3><span>Latest across your workspace</span></div><button className="text-action" type="button" onClick={() => showToast('Activity', 'You are viewing the latest activity.')}>View all</button></CardHeader>
              <CardContent>
                <div className="activity-list">
                  <div className="activity-item"><span className="activity-avatar violet-avatar">JM</span><div><p><strong>Jamie M.</strong> resolved a ticket</p><span>VPN disconnecting on macOS</span><small>12 min ago</small></div><span className="activity-status resolved"><Check size={12} /></span></div>
                  <div className="activity-item"><span className="activity-avatar blue-avatar">SK</span><div><p><strong>Sam K.</strong> added a note</p><span>Billing portal access issue</span><small>38 min ago</small></div><span className="activity-status note"><MessageSquareText size={12} /></span></div>
                  <div className="activity-item"><span className="activity-avatar amber-avatar">AL</span><div><p><strong>Alex L.</strong> opened a ticket</p><span>Cannot reset MFA device</span><small>1 hr ago</small></div><span className="activity-status open"><Plus size={12} /></span></div>
                </div>
              </CardContent>
            </Card>

            <div className="knowledge-status"><span className="knowledge-status-icon"><BookOpen size={15} /></span><span><strong>Knowledge base synced</strong><small>Last synced 4 minutes ago</small></span><span className="sync-check"><Check size={12} /></span></div>
          </aside>
        </div>
      </main>

      <Modal
        open={dialogOpen}
        title="Start a conversation"
        description="Give this conversation a name so your team can find it later."
        onClose={() => setDialogOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setDialogOpen(false)}>Cancel</Button><Button variant="primary" onClick={() => { setDialogOpen(false); showToast('Conversation created', 'Your new conversation is ready.') }}>Create conversation</Button></>}
      >
        <label className="modal-label" htmlFor="conversation-name">Conversation name</label>
        <input className="modal-input" id="conversation-name" placeholder="e.g. VPN access issue" autoFocus />
      </Modal>
    </div>
  )
}

function AppWithProviders() {
  return (
    <ToastProvider>
      <App />
    </ToastProvider>
  )
}

export default AppWithProviders
