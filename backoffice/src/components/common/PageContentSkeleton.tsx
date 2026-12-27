import React from 'react';

export const PageContentSkeleton: React.FC = () => (
  <div
    role="status"
    aria-label="Chargement du contenu"
    data-testid="page-content-skeleton"
    className="space-y-6 animate-pulse"
  >
    {/* Header placeholder */}
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
      <div className="space-y-2">
        <div className="h-7 w-52 rounded-xl bg-slate-200 dark:bg-dark-700" />
        <div className="h-4 w-72 max-w-full rounded-lg bg-slate-200/80 dark:bg-dark-700/70" />
      </div>
      <div className="h-10 w-36 rounded-xl bg-slate-200 dark:bg-dark-700" />
    </div>

    {/* KPI grid placeholder */}
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {[0, 1, 2, 3].map((item) => (
        <div
          key={item}
          className="bg-white dark:bg-dark-800 border border-[#E8EFF5] dark:border-dark-600 rounded-2xl p-5 space-y-3"
        >
          <div className="flex items-center justify-between">
            <div className="h-3.5 w-24 rounded bg-slate-200 dark:bg-dark-700" />
            <div className="h-9 w-9 rounded-xl bg-slate-200/80 dark:bg-dark-700/80" />
          </div>
          <div className="h-7 w-28 rounded-lg bg-slate-200 dark:bg-dark-700" />
          <div className="h-3 w-20 rounded bg-slate-200/70 dark:bg-dark-700/60" />
        </div>
      ))}
    </div>

    {/* Table / content card placeholder */}
    <div className="bg-white dark:bg-dark-800 border border-[#E8EFF5] dark:border-dark-600 rounded-2xl p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="h-9 w-64 max-w-full rounded-xl bg-slate-200/80 dark:bg-dark-700/70" />
        <div className="h-9 w-28 rounded-xl bg-slate-200/80 dark:bg-dark-700/70" />
      </div>
      <div className="space-y-3 pt-2">
        {[0, 1, 2, 3, 4].map((row) => (
          <div
            key={row}
            className="h-10 w-full rounded-xl bg-slate-100 dark:bg-dark-700/50"
          />
        ))}
      </div>
    </div>

    <span className="sr-only">Chargement du contenu...</span>
  </div>
);
