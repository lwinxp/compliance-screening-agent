import { useCallback, useEffect, useRef, useState } from 'react'

interface UploadState {
  status: 'idle' | 'uploading' | 'running' | 'complete' | 'error'
  tenantId?: string
  step?: string
  progress?: number
  total?: number
  resolved?: number
  failed?: number
  error?: string
}

export function FileUpload({ onComplete, disabled = false }: { onComplete: (tenantId: string) => void; disabled?: boolean }) {
  const [state, setState] = useState<UploadState>({ status: 'idle' })
  const [dragOver, setDragOver] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const pollRef = useRef<ReturnType<typeof setInterval> | undefined>(undefined)

  const upload = useCallback(async (file: File) => {
    setState({ status: 'uploading' })
    try {
      const form = new FormData()
      form.append('file', file)
      const res = await fetch('/api/upload', { method: 'POST', body: form })
      if (!res.ok) {
        const err = await res.json()
        setState({ status: 'error', error: err.detail || 'Upload failed' })
        return
      }
      const data = await res.json()
      if (data.status === 'validation_error') {
        const msgs = (data.warnings || []).map((w: any) => w.message).join('; ')
        setState({ status: 'error', error: msgs || data.message || 'Validation failed' })
        return
      }
      setState({ status: 'running', tenantId: data.tenant_id, step: 'starting', progress: 0, total: 0 })
      onComplete(data.tenant_id)

      pollRef.current = setInterval(async () => {
        try {
          const statusRes = await fetch(`/api/upload/status/${data.tenant_id}`)
          if (!statusRes.ok) return
          const s = await statusRes.json()
          if (s.status === 'complete') {
            clearInterval(pollRef.current)
            setState({ status: 'complete', tenantId: data.tenant_id, resolved: s.resolved, failed: s.failed, total: s.total })
          } else if (s.status === 'error') {
            clearInterval(pollRef.current)
            setState({ status: 'error', error: s.error })
          } else {
            setState((prev) => ({ ...prev, step: s.step, progress: s.progress, total: s.total }))
          }
        } catch { /* poll error, ignore */ }
      }, 1000)
    } catch (e: any) {
      setState({ status: 'error', error: e.message })
    }
  }, [onComplete])

  useEffect(() => {
    return () => { if (pollRef.current) clearInterval(pollRef.current) }
  }, [])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setDragOver(false)
    const file = e.dataTransfer.files[0]
    if (file) upload(file)
  }, [upload])

  const handleSelect = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) upload(file)
  }, [upload])

  if (state.status === 'running') {
    return (
      <div className="border border-blue-200 bg-blue-50 rounded-lg p-4">
        <div className="text-sm font-medium text-blue-800 mb-2">
          Processing: {state.step} {state.progress && state.total ? `(${state.progress}/${state.total})` : ''}
        </div>
        <div className="w-full h-2 bg-blue-100 rounded-full overflow-hidden">
          <div
            className="h-full bg-blue-600 rounded-full transition-all duration-300"
            style={{ width: state.total ? `${((state.progress || 0) / state.total) * 100}%` : '10%' }}
          />
        </div>
      </div>
    )
  }

  if (state.status === 'complete') {
    return (
      <div className="border border-green-200 bg-green-50 rounded-lg p-4 flex items-center justify-between">
        <div className="text-sm font-medium text-green-800">
          Screening complete: {state.resolved} resolved{state.failed ? `, ${state.failed} not found` : ''}
        </div>
        <button
          onClick={() => setState({ status: 'idle' })}
          className="text-xs px-3 py-1.5 rounded border border-green-300 text-green-700 hover:bg-green-100"
        >
          Upload another
        </button>
      </div>
    )
  }

  if (state.status === 'error') {
    return (
      <div className="border border-red-200 bg-red-50 rounded-lg p-4 flex items-center justify-between">
        <div className="text-sm text-red-700">{state.error}</div>
        <button
          onClick={() => setState({ status: 'idle' })}
          className="text-xs px-3 py-1.5 rounded border border-red-300 text-red-700 hover:bg-red-100"
        >
          Try again
        </button>
      </div>
    )
  }

  if (disabled) {
    return (
      <div className="border-2 border-dashed border-gray-200 rounded-lg p-6 text-center bg-gray-50 opacity-60">
        <div className="text-sm text-gray-400">Processing in progress — upload available after completion</div>
      </div>
    )
  }

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
      onDragLeave={() => setDragOver(false)}
      onDrop={handleDrop}
      onClick={() => inputRef.current?.click()}
      className={`border-2 border-dashed rounded-lg p-6 text-center cursor-pointer transition-colors ${
        dragOver ? 'border-blue-500 bg-blue-50' : 'border-gray-300 hover:border-gray-400 hover:bg-gray-50'
      }`}
    >
      <input ref={inputRef} type="file" accept=".csv,.xlsx" onChange={handleSelect} className="hidden" />
      <div className="text-sm text-gray-600">
        <span className="font-medium text-blue-600">Upload a file</span> or drag and drop
      </div>
      <div className="text-xs text-gray-400 mt-1">CSV or XLSX with columns: name, address, country (max 200 rows, 5MB)</div>
    </div>
  )
}
