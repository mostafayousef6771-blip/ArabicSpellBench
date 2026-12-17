import type { ReactElement } from 'react';
import { BarChart3 } from 'lucide-react';
import { ResponsiveContainer } from 'recharts';

import { EmptyState } from '../ui/EmptyState';

interface ChartFrameProps {
  height?: number;
  isLoading?: boolean;
  error?: string | null;
  isEmpty: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
  emptyHint?: string;
  children?: ReactElement;
}

/**
 * Responsive chart shell backed by Recharts ResponsiveContainer.
 * Enforces explicit loading, error, and honest empty states so no synthetic
 * benchmark series are rendered before Phase 02 execution.
 */
export function ChartFrame({
  height = 280,
  isLoading = false,
  error = null,
  isEmpty,
  emptyTitle = 'No Experimental Measurements Recorded',
  emptyDescription = 'Charts will populate automatically once benchmark experiments complete against a registered Arabic dataset.',
  emptyHint = '',
  children,
}: ChartFrameProps) {
  if (isLoading) {
    return (
      <div
        style={{ height }}
        className="w-full animate-pulse rounded-lg border border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-[#111A2E]"
      />
    );
  }

  if (error) {
    return (
      <EmptyState
        icon={<BarChart3 className="h-5 w-5" />}
        title="Chart Data Unavailable"
        description={error}
      />
    );
  }

  if (isEmpty || !children) {
    return (
      <EmptyState
        icon={<BarChart3 className="h-5 w-5" />}
        title={emptyTitle}
        description={emptyDescription}
        hint={emptyHint}
      />
    );
  }

  return (
    <div style={{ height }} className="w-full min-w-0">
      <ResponsiveContainer width="100%" height="100%">
        {children}
      </ResponsiveContainer>
    </div>
  );
}
