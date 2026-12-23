export function SkeletonLine({ width = 'w-full', height = 'h-4' }: { width?: string; height?: string }) {
  return <div className={`${width} ${height} bg-gray-200 rounded animate-pulse`} />
}

export function SkeletonBlock({ lines = 3, className = '' }: { lines?: number; className?: string }) {
  return (
    <div className={`space-y-2 ${className}`}>
      {Array.from({ length: lines }).map((_, i) => (
        <SkeletonLine key={i} width={i === lines - 1 ? 'w-2/3' : 'w-full'} />
      ))}
    </div>
  )
}

export function SkeletonCard() {
  return (
    <div className="border border-gray-200 rounded-lg p-5 space-y-3 animate-pulse">
      <div className="flex items-center gap-2">
        <div className="h-5 w-40 bg-gray-200 rounded" />
        <div className="h-5 w-16 bg-gray-200 rounded" />
      </div>
      <div className="grid grid-cols-3 gap-4">
        <div className="h-10 bg-gray-100 rounded" />
        <div className="h-10 bg-gray-100 rounded" />
        <div className="h-10 bg-gray-100 rounded" />
      </div>
      <div className="space-y-2">
        <div className="h-3 w-full bg-gray-200 rounded" />
        <div className="h-3 w-full bg-gray-200 rounded" />
        <div className="h-3 w-5/6 bg-gray-200 rounded" />
        <div className="h-3 w-3/4 bg-gray-200 rounded" />
      </div>
    </div>
  )
}

export function SkeletonStatTiles() {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 animate-pulse">
      {Array.from({ length: 5 }).map((_, i) => (
        <div key={i} className="rounded-lg border border-gray-200 p-4">
          <div className="h-10 w-16 bg-gray-200 rounded mb-2" />
          <div className="h-3 w-20 bg-gray-200 rounded" />
        </div>
      ))}
    </div>
  )
}

export function SkeletonTable({ rows = 5 }: { rows?: number }) {
  return (
    <div className="animate-pulse">
      <div className="flex gap-4 p-2 border-b border-gray-200">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="h-3 bg-gray-200 rounded flex-1" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex gap-4 p-2 border-b border-gray-100">
          {Array.from({ length: 6 }).map((_, j) => (
            <div key={j} className="h-3 bg-gray-100 rounded flex-1" />
          ))}
        </div>
      ))}
    </div>
  )
}

export function SkeletonGraph() {
  return (
    <div className="border border-gray-200 rounded-lg bg-gray-50 h-[500px] flex items-center justify-center animate-pulse">
      <div className="text-center">
        <div className="w-12 h-12 rounded-full bg-gray-200 mx-auto mb-3" />
        <div className="h-3 w-32 bg-gray-200 rounded mx-auto" />
      </div>
    </div>
  )
}

export function SkeletonBriefs({ count = 5 }: { count?: number }) {
  return (
    <div className="space-y-4">
      {Array.from({ length: count }).map((_, i) => (
        <SkeletonCard key={i} />
      ))}
    </div>
  )
}

export function SkeletonExecSummary() {
  return (
    <div className="p-4 bg-blue-50 border border-blue-200 rounded-lg animate-pulse space-y-3">
      <div className="h-4 w-48 bg-blue-200 rounded" />
      <div className="space-y-2">
        <div className="h-3 w-full bg-blue-100 rounded" />
        <div className="h-3 w-full bg-blue-100 rounded" />
        <div className="h-3 w-full bg-blue-100 rounded" />
        <div className="h-3 w-5/6 bg-blue-100 rounded" />
        <div className="h-3 w-3/4 bg-blue-100 rounded" />
      </div>
    </div>
  )
}
