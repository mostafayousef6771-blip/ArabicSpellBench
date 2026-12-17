import type { ReactNode } from 'react';

interface EmptyStateProps {
  icon: ReactNode;
  title: string;
  description: string;
  hint?: string;
}

export function EmptyState({
  icon,
  title,
  description,
  hint,
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50/60 px-5 py-10 text-center dark:border-slate-800 dark:bg-[#090F1D]">
      <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-slate-200 bg-white text-cyan-600 dark:border-slate-800 dark:bg-[#0E1729] dark:text-cyan-400">
        {icon}
      </div>
      <h3 className="mt-3.5 text-sm font-semibold text-slate-900 dark:text-slate-100">
        {title}
      </h3>
      <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-600 dark:text-slate-400">
        {description}
      </p>
      {hint && (
        <p className="mt-3 font-mono text-[11px] text-slate-500 dark:text-slate-400">
          {hint}
        </p>
      )}
    </div>
  );
}
