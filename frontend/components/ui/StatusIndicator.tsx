import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Cpu,
} from 'lucide-react';

export type IndicatorTone = 'nominal' | 'pending' | 'warning' | 'offline';

interface StatusIndicatorProps {
  tone: IndicatorTone;
  label: string;
}

const TONE_STYLES: Record<
  IndicatorTone,
  { text: string; Icon: typeof CheckCircle2 }
> = {
  nominal: {
    text: 'text-cyan-700 dark:text-cyan-400',
    Icon: CheckCircle2,
  },
  pending: {
    text: 'text-violet-700 dark:text-violet-400',
    Icon: Clock,
  },
  warning: {
    text: 'text-amber-700 dark:text-amber-400',
    Icon: Cpu,
  },
  offline: {
    text: 'text-rose-700 dark:text-rose-400',
    Icon: AlertCircle,
  },
};

export function StatusIndicator({ tone, label }: StatusIndicatorProps) {
  const { text, Icon } = TONE_STYLES[tone];

  return (
    <span
      className={`inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap shrink-0 ${text}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
