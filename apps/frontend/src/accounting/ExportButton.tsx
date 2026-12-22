import { useState } from 'react'
import { acc } from './api'
import { Button } from './ui'

/** The export needs a file download, which Telegram's web view can't do. */
export function ExportButton() {
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  if (window.Telegram?.WebApp?.initData) return null
  const run = async () => {
    setBusy(true)
    setFailed(false)
    try {
      const url = URL.createObjectURL(await acc.exportCsv())
      const link = document.createElement('a')
      link.href = url
      link.download = 'bloom-accounting.csv'
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Button disabled={busy} onClick={() => void run()}>
      {failed ? 'Не вышло, повторить' : 'Выгрузить в Excel'}
    </Button>
  )
}
