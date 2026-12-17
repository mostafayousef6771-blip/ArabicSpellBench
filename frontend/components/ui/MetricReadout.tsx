interface MetricReadoutProps {
  label: string;
  value: string | number;
  unit?: string;
  caption: string;
}

export function MetricReadout({
  label,
  value,
  unit,
  caption,
}: MetricReadoutProps) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800/90 dark:bg-[#101827] dark:shadow-none">
      <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
        {label}
      </p>
      <div className="mt-2 flex items-baseline gap-1.5">
        <span className="font-mono text-2xl font-semibold tracking-tight text-slate-900 tabular-nums dark:text-slate-50">
          {value}
        </span>
        {unit && (
          <span className="font-mono text-xs text-slate-500 dark:text-slate-400">
            {unit}
          </span>
        )}
      </div>
      <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
        {caption}
      </p>
    </div>
  );
}
