import { useState, type ReactNode } from 'react';
import { X } from 'lucide-react';

import { useApp } from '../../context/AppContext';
import { DocumentationPage } from '../../pages/DocumentationPage';
import { SettingsPage } from '../../pages/SettingsPage';
import { MobileDrawer } from './MobileDrawer';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';

export function AppShell({ children }: { children: ReactNode }) {
  const {
    activeSection,
    navigateTo,
    preferences,
    preferencesOpen,
    setPreferencesOpen,
    docsOpen,
    closeDocs,
  } = useApp();
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(
    preferences.sidebarDefaultCollapsed,
  );
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const navSection =
    activeSection === 'welcome' ? 'overview' : activeSection;

  return (
    <div className="flex min-h-screen w-full overflow-x-hidden bg-slate-50 text-slate-900 dark:bg-[#070B14] dark:text-slate-100">
      <Sidebar
        activeSection={navSection}
        onSelectSection={(sec) => navigateTo(sec)}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
      />

      <MobileDrawer
        open={mobileMenuOpen}
        onClose={() => setMobileMenuOpen(false)}
        activeSection={navSection}
        onSelectSection={(sec) => navigateTo(sec)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onOpenMobileMenu={() => setMobileMenuOpen(true)} />

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
          {children}
        </main>
      </div>

      {preferencesOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/65 p-4 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
          aria-label="Workspace Preferences and Diagnostics"
          onClick={() => setPreferencesOpen(false)}
        >
          <div
            className="max-h-[90vh] w-full max-w-5xl overflow-y-auto rounded-2xl border border-slate-200 bg-slate-50 p-5 shadow-2xl sm:p-6 dark:border-slate-800 dark:bg-[#070B14]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-4 flex items-center justify-end">
              <button
                type="button"
                onClick={() => setPreferencesOpen(false)}
                aria-label="Close preferences dialog"
                className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-100 dark:border-slate-800 dark:bg-[#101827] dark:text-slate-300"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <SettingsPage />
          </div>
        </div>
      )}

      {docsOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/65 p-4 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
          aria-label="Research Documentation"
          onClick={closeDocs}
        >
          <div
            className="max-h-[90vh] w-full max-w-5xl overflow-y-auto rounded-2xl border border-slate-200 bg-slate-50 p-5 shadow-2xl sm:p-6 dark:border-slate-800 dark:bg-[#070B14]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-4 flex items-center justify-end">
              <button
                type="button"
                onClick={closeDocs}
                aria-label="Close documentation dialog"
                className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-100 dark:border-slate-800 dark:bg-[#101827] dark:text-slate-300"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <DocumentationPage />
          </div>
        </div>
      )}
    </div>
  );
}
