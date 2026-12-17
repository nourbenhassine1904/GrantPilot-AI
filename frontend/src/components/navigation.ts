import { Bot, GitCompareArrows, LayoutDashboard, Search, type LucideIcon } from 'lucide-react'

export interface NavItem {
  path: string
  label: string
  description: string
  icon: LucideIcon
}

/** Single source of truth for the sidebar, the top bar title and the dashboard shortcuts. */
export const NAV_ITEMS: NavItem[] = [
  {
    path: '/',
    label: 'Dashboard',
    description: 'Overview of the GrantPilot workspace.',
    icon: LayoutDashboard,
  },
  {
    path: '/explorer',
    label: 'Funding Explorer',
    description: 'Search Horizon Europe topics by keyword, domain, action type and deadline.',
    icon: Search,
  },
  {
    path: '/compare',
    label: 'Compare Opportunities',
    description: 'Put topics side by side: dates, budgets, requirements and their source pages.',
    icon: GitCompareArrows,
  },
  {
    path: '/assistant',
    label: 'AI Assistant',
    description: 'Ask the agent (Groq or local Ollama) or replay recorded scenarios, with page citations.',
    icon: Bot,
  },
]
