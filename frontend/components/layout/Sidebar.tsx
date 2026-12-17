import {
  Activity,
  BarChart2,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  Home,
  LayoutDashboard,
} from 'lucide-react';

import { WORKSPACE_NAV_ITEMS } from '../../config/platform';
import type { WorkspaceSectionId } from '../../types/api';

export const SECTION_ICONS: Record<
  Exclude<WorkspaceSectionId, 'welcome'>,
  typeof LayoutDashboard
> = {
  overview: LayoutDashboard,
  datasets: Database,
  algorithms: Cpu,
  benchmark: Activity,
  results: BarChart2,
};

interface SidebarProps {
  activeSection: Exclude<WorkspaceSectionId, 'welcome'>;
  onSelectSection: (section: WorkspaceSectionId) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

export function BrandLogoMark() {
  return (
    <span
      className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-600/10 text-blue-600 dark:border-cyan-400/30 dark:bg-cyan-500/10 dark:text-cyan-400"
      aria-hidden="true"
    >
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none">
        <path
          d="M4 17L9.5 6L15 17M6.2 13.5H12.8"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="18.5" cy="8.5" r="2.2" stroke="currentColor" strokeWidth="1.8" />
        <path
          d="M16 17.5C17.2 15.5 19.8 15.5 21 17.5"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>
    </span>
  );
}

export function Sidebar({
  activeSection,
  onSelectSection,
  collapsed,
  onToggleCollapse,
}: SidebarProps) {
  return (
    <aside
      aria-label="Primary Workspace Navigation"
      className={`hidden lg:flex lg:flex-col lg:shrink-0 border-r border-slate-200 bg-white dark:border-slate-800/90 dark:bg-[#0B1120] transition-[width] duration-200 ease-out ${
        collapsed ? 'w-[74px]' : 'w-[252px]'
      }`}
    >
      <div className="flex h-14 items-center justify-between border-b border-slate-200 px-3 dark:border-slate-800/90">
        <button
          type="button"
          onClick={() => onSelectSection('welcome')}
          className={`flex min-w-0 items-center gap-2.5 rounded-lg py-1 text-left focus-visible:outline-2 focus-visible:outline-cyan-500 ${
            collapsed ? 'justify-center px-0.5' : 'px-1'
          }`}
          title="Return to Welcome Page"
        >
          <BrandLogoMark />
          {!collapsed && (
            <span className="truncate text-sm font-bold tracking-tight text-slate-900 dark:text-slate-50">
              ArabicSpellBench
            </span>
          )}
        </button>

        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:text-slate-400 dark:hover:bg-slate-800/70 dark:hover:text-slate-100"
        >
          {collapsed ? (
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          ) : (
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-4">
        {WORKSPACE_NAV_ITEMS.map((item) => {
          const Icon = SECTION_ICONS[item.id];
          const isActive = activeSection === item.id;
          return (
            <div key={item.id} className="group relative">
              <button
                type="button"
                onClick={() => onSelectSection(item.id)}
                aria-current={isActive ? 'page' : undefined}
                className={`flex w-full min-h-[40px] items-center gap-3 rounded-lg px-3 py-2 text-left text-xs font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-cyan-500 ${
                  collapsed ? 'justify-center px-0' : ''
                } ${
                  isActive
                    ? 'bg-blue-50 text-blue-700 ring-1 ring-inset ring-blue-500/20 dark:bg-blue-500/15 dark:text-cyan-300 dark:ring-cyan-400/25'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-[#101827] dark:hover:text-slate-100'
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    isActive
                      ? 'text-blue-600 dark:text-cyan-400'
                      : 'text-slate-500 dark:text-slate-400'
                  }`}
                  aria-hidden="true"
                />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </button>

              {collapsed && (
                <div
                  role="tooltip"
                  className="pointer-events-none absolute left-full top-1/2 z-40 ml-2.5 -translate-y-1/2 whitespace-nowrap rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-900 opacity-0 shadow-md transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100 dark:border-slate-700 dark:bg-[#101827] dark:text-slate-100"
                >
                  {item.label}
                </div>
              )}
            </div>
          );
        })}
      </nav>

      <div className="border-t border-slate-200 p-2.5 dark:border-slate-800/90">
        <button
          type="button"
          onClick={() => onSelectSection('welcome')}
          className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:text-slate-400 dark:hover:bg-[#101827] dark:hover:text-slate-100 ${
            collapsed ? 'justify-center px-0' : ''
          }`}
          title="Return to Welcome Page"
        >
          <Home className="h-4 w-4 shrink-0" aria-hidden="true" />
          {!collapsed && <span>Welcome Page</span>}
        </button>
      </div>
    </aside>
  );
}
