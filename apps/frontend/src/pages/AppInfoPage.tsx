import { PageHeader } from '@/components/ui/PageHeader'
import { APP_VERSION, CHANGELOG } from '@/lib/changelog'
import { formatDate } from '@/lib/utils'
import { BRAND_NAME } from '@/lib/theme'
import { tr } from '@/i18n'

export function AppInfoPage() {
  return (
    <div className="pb-6">
      <PageHeader title={tr('О приложении')} backTo="/profile" />

      <div className="px-4">
        <div className="bg-tg-card rounded-tg p-4 mb-4">
          <p className="ui-label mb-1">{tr('Версия')}</p>
          <p className="text-tg-text font-extrabold text-xl">{BRAND_NAME} v{APP_VERSION}</p>
        </div>

        <p className="text-tg-text font-extrabold text-base mb-2">{tr('История изменений')}</p>
        <div className="flex flex-col gap-2">
          {CHANGELOG.map((item) => (
            <div key={item.version} className="bg-tg-card rounded-tg p-3">
              <div className="flex items-center justify-between gap-2 mb-2">
                <p className="text-tg-text font-bold">v{item.version}</p>
                <p className="ui-text-secondary">{formatDate(item.date)}</p>
              </div>
              <p className="text-tg-accent text-sm font-semibold mb-2">{item.title}</p>
              <div className="flex flex-col gap-1">
                {item.changes.map((line) => (
                  <p key={line} className="ui-text-secondary leading-relaxed">
                    • {line}
                  </p>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
