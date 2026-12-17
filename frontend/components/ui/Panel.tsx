import type { ReactNode } from 'react';

interface PanelProps {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  noPadding?: boolean;
  compact?: boolean;
}

export function Panel({
  title,
  subtitle,
  action,
  children,
  className = '',
  noPadding = false,
  compact = false,
}: PanelProps) {
  return (
    <section
      className={`rounded-xl border border-slate-200 bg-white shadow-xs dark:border-slate-800/90 dark:bg-[#101827] dark:shadow-none transition-colors duration-150 ${className}`}
    >
      {(title || subtitle || action) && (
        <header
          className={`flex flex-col gap-2 border-b border-slate-200 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800/80 ${
            compact ? 'px-4 py-2.5' : 'px-4 py-3.5 sm:px-5'
          }`}
        >
          <div className="min-w-0">
            {title && (
              <h2 className="text-sm font-semibold tracking-tight text-slate-900 dark:text-slate-100">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
                {subtitle}
              </p>
            )}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </header>
      )}
      <div className={noPadding ? '' : compact ? 'p-3.5 sm:p-4' : 'p-4 sm:p-5'}>
        {children}
      </div>
    </section>
  );
}
