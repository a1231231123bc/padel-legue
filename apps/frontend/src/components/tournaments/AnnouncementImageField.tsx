import { useRef, useState } from 'react'
import { ImagePlus, X } from 'lucide-react'
import { Spinner } from '@/components/ui/Spinner'
import { tournamentsApi } from '@/lib/api'
import { announcementImageUrl } from '@/lib/apiClient'
import { tr } from '@/i18n'

const MAX_SIDE = 1600

/** Any picture the phone can open → JPEG, at most MAX_SIDE px on the long side. */
async function toJpeg(file: File): Promise<Blob> {
  const url = URL.createObjectURL(file)
  try {
    const img = new Image()
    img.src = url
    await img.decode()
    const scale = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(img.naturalWidth * scale)
    canvas.height = Math.round(img.naturalHeight * scale)
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('canvas is not available')
    // JPEG has no transparency: put transparent pictures on white.
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    return await new Promise((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('cannot encode'))), 'image/jpeg', 0.85),
    )
  } finally {
    URL.revokeObjectURL(url)
  }
}

export function AnnouncementImageField({
  token,
  onChange,
  onUploadingChange,
}: {
  token: string | null
  onChange: (token: string | null) => void
  onUploadingChange: (uploading: boolean) => void
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [isUploading, setIsUploading] = useState(false)
  const [failed, setFailed] = useState(false)

  async function handleFile(file: File | undefined) {
    if (!file) return
    setFailed(false)
    setIsUploading(true)
    onUploadingChange(true)
    try {
      onChange(await tournamentsApi.uploadAnnouncementImage(await toJpeg(file)))
    } catch {
      setFailed(true)
    } finally {
      setIsUploading(false)
      onUploadingChange(false)
    }
  }

  return (
    <div className="mt-3">
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        className="hidden"
        aria-label={tr('Картинка для анонса')}
        onChange={(e) => {
          void handleFile(e.target.files?.[0])
          e.target.value = '' // let the same file be picked again
        }}
      />
      {token && (
        <div className="relative mb-2">
          <img
            src={announcementImageUrl(token)}
            alt={tr('Картинка анонса')}
            className="w-full max-h-72 object-contain rounded-tg-sm border border-tg-border bg-tg-secondary"
          />
          <button
            type="button"
            aria-label={tr('Убрать картинку')}
            onClick={() => onChange(null)}
            className="absolute top-2 right-2 w-9 h-9 rounded-full bg-black/60 text-white flex items-center justify-center active:opacity-70"
          >
            <X className="h-4 w-4" strokeWidth={2} />
          </button>
        </div>
      )}
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        disabled={isUploading}
        className="w-full border border-dashed border-tg-border rounded-tg-sm py-3 text-tg-text text-sm font-semibold inline-flex items-center justify-center gap-2 active:opacity-70 disabled:opacity-60"
      >
        {isUploading ? <Spinner className="w-4 h-4" /> : <ImagePlus className="h-4 w-4" strokeWidth={2} />}
        {token ? tr('Заменить картинку') : tr('Добавить картинку')}
      </button>
      {failed && <p className="text-red-400 text-xs mt-1">{tr('Не удалось загрузить картинку. Попробуйте другую.')}</p>}
    </div>
  )
}
