import { useEffect } from 'react';
import { Home, X } from 'lucide-react';

import { WORKSPACE_NAV_ITEMS } from '../../config/platform';
import type { WorkspaceSectionId } from '../../types/api';
import { BrandLogoMark, SECTION_ICONS } from './Sidebar';

interface MobileDrawerProps {
  open: boolean;
  onClose: () => void;
  activeSection: Exclude<WorkspaceSectionId, 'welcome'>;
  onSelectSection: (section: WorkspaceSectionId) => void;
}

export function MobileDrawer({
  open,
  onClose,
  activeSection,
  onSelectSection,
}: MobileDrawerProps) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex lg:hidden"
      role="dialog"
      aria-modal="true"
      aria-label="Mobile Navigation"
    >
      <div
        className="fixed inset-0 bg-slate-950/65 backdrop-blur-[2px]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="relative z-10 flex w-72 max-w-[85vw] flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-[#0B1120]">
        <div className="flex h-14 items-center justify-between border-b border-slate-200 px-4 dark:border-slate-800">
          <button
            type="button"
            onClick={() => {
              onSelectSection('welcome');
              onClose();
            }}
            className="flex items-center gap-2.5 text-left"
          >
            <BrandLogoMark />
            <span className="text-sm font-bold tracking-tight text-slate-900 dark:text-slate-50">
              ArabicSpellBench
            </span>
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          {WORKSPACE_NAV_ITEMS.map((item) => {
            const Icon = SECTION_ICONS[item.id];
            const isActive = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectSection(item.id);
                  onClose();
                }}
                aria-current={isActive ? 'page' : undefined}
                className={`flex w-full min-h-[44px] items-center gap-3 rounded-lg px-3.5 py-2.5 text-left text-sm font-medium transition-colors duration-150 ${
                  isActive
                    ? 'bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-cyan-300'
                    : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-[#101827]'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-3 dark:border-slate-800">
          <button
            type="button"
            onClick={() => {
              onSelectSection('welcome');
              onClose();
            }}
            className="flex w-full min-h-[42px] items-center gap-2.5 rounded-lg px-3 text-xs font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-[#101827]"
          >
            <Home className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Welcome Page</span>
          </button>
        </div>
      </div>
    </div>
  );
}
