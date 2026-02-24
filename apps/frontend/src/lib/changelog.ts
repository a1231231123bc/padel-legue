export interface ChangelogItem {
  version: string
  date: string
  title: string
  changes: string[]
}

export const CHANGELOG: ChangelogItem[] = [
  {
    version: '1.6.0',
    date: '2026-02-24',
    title: 'Модерация турниров',
    changes: [
      'Добавлены действия организатора: удалить участника из турнира.',
      'Добавлена замена участника по @username или user id.',
      'На экране участников появились кнопки модерации.',
    ],
  },
  {
    version: '1.5.0',
    date: '2026-02-24',
    title: 'Роли и доступы',
    changes: [
      'Добавлены роли user, organizer, admin, superadmin.',
      'Операции управления турниром защищены ролями.',
      'Поддержан список админов через ADMIN_TELEGRAM_IDS.',
    ],
  },
  {
    version: '1.4.0',
    date: '2026-02-24',
    title: 'Стабильность турниров',
    changes: [
      'Исправлен счетчик участников в Telegram-уведомлениях.',
      'Автозавершение турнира после последнего сыгранного матча.',
      'Активные турниры теперь показываются во вкладке "Открытые".',
    ],
  },
  {
    version: '1.3.0',
    date: '2026-02-24',
    title: 'Уведомления и deep links',
    changes: [
      'Добавлен центр уведомлений в приложении.',
      'События турниров отправляются в Telegram и в ленту уведомлений.',
      'Шаринг турнира открывает конкретный турнир по ссылке.',
    ],
  },
]

export const APP_VERSION = import.meta.env.VITE_APP_VERSION ?? CHANGELOG[0]?.version ?? '1.0.0'
