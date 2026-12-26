"""English for server-side texts. Key = the Russian text used in the code (see app/i18n.py)."""

EN: dict[str, str] = {
    "Анонс можно отправить, пока открыта запись": "You can post the announcement while sign-up is open",
    "Группа не подключена. Добавьте в неё бота.": "No group is connected. Add the bot to it.",
    "Telegram не принял анонс. Попробуйте ещё раз.": "Telegram didn't accept the announcement. Please try again.",
    "В турнире нет свободных мест": "The tournament is full",
    "Для старта нужно минимум 4 участника.": "At least 4 players are needed to start.",
    "Для фикс-пар нужно чётное число игроков, сейчас {n}": "Fixed pairs need an even number of players, now {n}",
    "В этом формате результат нельзя исправить: по нему уже составлены следующие матчи": "This format can't have a result corrected: the next matches were drawn from it",
    "Раунд нельзя составить заново": "This round can't be drawn again",
    "В раунде {n} уже внесён счёт, составить его заново нельзя": "Round {n} already has a score, so it can't be drawn again",
    "Счёт команд не сходится. Введите, например, 6-4 и 4-6 или просто 6 и 4": "The two scores don't match. Enter, for example, 6-4 and 4-6, or just 6 and 4",
    "Не получилось прочитать счёт. Введите, например, 6 и 4 или 6-4 и 4-6": "Couldn't read the score. Enter, for example, 6 and 4, or 6-4 and 4-6",
    "Ничья возможна только при равном счёте": "A draw needs an equal score",
    "В этом формате ничьей не бывает, выберите победителя": "This format has no draws, choose the winner",
    "Победитель не совпадает со счётом": "The winner doesn't match the score",
    "⏰ Через 15 минут — ваш матч в турнире «{title}»\nРаунд {round}, матч {match} · {time}": "⏰ Your match in “{title}” starts in 15 minutes\nRound {round}, match {match} · {time}",
    "Открыть турнир": "Open tournament",
    "✅ Новая запись: <b>{name}</b>": "✅ New sign-up: <b>{name}</b>",
    "❌ Запись отменена: <b>{name}</b>": "❌ Dropped out: <b>{name}</b>",
    "⛔ Админ убрал из состава: <b>{name}</b>": "⛔ Removed by an admin: <b>{name}</b>",
    "♻️ Замена: {old} → <b>{new}</b>": "♻️ Swap: {old} → <b>{new}</b>",
    "🎉 Место предложено из листа ожидания: <b>{name}</b>": "🎉 Spot offered from the waitlist: <b>{name}</b>",
    "⏳ В листе ожидания: <b>{name}</b>": "⏳ On the waitlist: <b>{name}</b>",
    "участник": "a player",
    "{day} в {time}": "{day} at {time}",
    "⏰ Скоро игра: <b>{title}</b>": "⏰ Game coming up: <b>{title}</b>",
    "💳 Взнос {amount} AED ещё не оплачен.": "💳 Your {amount} AED fee is not paid yet.",
    "💳 Организатор проверяет вашу оплату.": "💳 The organizer is checking your payment.",
    "Оплатите по кнопке и пришлите сюда скриншот чека. Можно и наличными на месте.":
        "Pay with the button and send a screenshot of the receipt here. Cash on site works too.",
    "У вас скидка. Если на странице оплаты стоит другая сумма, заплатите {amount} AED "
    "наличными на месте.":
        "You have a discount. If the payment page shows another amount, pay {amount} AED in cash on site.",
    "💵 Взнос {amount} AED: вы выбрали наличные на месте.": "💵 {amount} AED fee: you chose cash on site.",
    "Наличными на месте": "Cash on site",
    "Хорошо, {amount} AED наличными на месте. Передумаете, оплатите по ссылке.":
        "OK, {amount} AED in cash on site. If you change your mind, pay by the link.",
    "Оплатить можно на месте.": "You can pay on site.",
    "Подтвердите, что придёте.": "Please confirm you're coming.",
    "Подтверждение уже закрыто": "Confirmation is closed",
    "Вы не записаны на этот турнир": "You're not signed up for this tournament",
    "Вы в листе ожидания, место пока не освободилось": "You're on the waitlist, no spot has opened yet",
    "Не подтвердили участие:": "Haven't confirmed:",
    "Без Telegram, бот их не спрашивал:": "No Telegram, the bot couldn't ask them:",
    "✅ Буду": "✅ I'm coming",
    "❌ Не смогу": "❌ Can't make it",
    "Место за вами, оплата наличными на месте.": "Your spot is held, pay in cash on site.",
    "Бесплатно": "Free",
    "Оплатите в приложении, чтобы занять место.": "Pay in the app to take your spot.",
    "Место уточняется": "Venue to be confirmed",
    "🎾 Вы записались на турнир «{title}»!": "🎾 You're signed up for “{title}”!",
    "✅ Оплачено! Вы в турнире «{title}»": "✅ Paid! You're in “{title}”",
    "Будь первым! 🏆": "Be the first! 🏆",
    "💰 Участие: {price} AED": "💰 Entry: {price} AED",
    "Если передумали — нажмите «Отказаться».": "Changed your mind? Tap “Decline”.",
    "Оплатить": "Pay",
    "🎾 Открыта запись на игру!": "🎾 Sign-up is open!",
    "👥 Участники:": "👥 Players:",
    "‼️ Обязательно запусти бот {bot} для получения уведомлений, оплаты, редактирования профиля (имя, уровень) и управления записями.": "‼️ Be sure to start {bot} to get notifications, pay, edit your profile (name, level) and manage your sign-ups.",
    "👇 Чтобы занять место, нажмите кнопку «Записаться»": "👇 Tap “Sign up” to take a spot",
    "Записаться": "Sign up",
    "Посмотреть детали": "View details",
    "Отказаться": "Decline",
    "Пол уже указан. Чтобы изменить, напишите администратору.": "Your gender is already set. To change it, message an admin.",
    "⏳ Вы в листе ожидания: {title}": "⏳ You're on the waitlist: {title}",
    "📅 {date} {time}\nМесто освободится — пришлём уведомление.": "📅 {date} {time}\nWe'll let you know when a spot opens.",
    "✅ Вы записались на {title}": "✅ You're signed up for {title}",
    "⏳ Вы в листе ожидания: {title}\nМесто освободится — пришлём уведомление.": "⏳ You're on the waitlist: {title}\nWe'll let you know when a spot opens.",
    "✅ Вы записались на {title}!": "✅ You're signed up for {title}!",
    "Открыть": "Open",
    "Если вы оплачивали участие — средства возвращены на баланс в приложении.": "If you paid the entry fee, it has been returned to your in-app balance.",
    "🏆 Турнир создан: {title}": "🏆 Tournament created: {title}",
    "📅 {date} {time}\n🔑 Код: {code}": "📅 {date} {time}\n🔑 Code: {code}",
    "🟢 Открыта регистрация: {title}": "🟢 Registration open: {title}",
    "↩️ Вы вышли из турнира: {title}": "↩️ You left the tournament: {title}",
    "🚀 Турнир начался: {title}": "🚀 Tournament started: {title}",
    "🎾 Проверьте матчи и вносите результаты": "🎾 Check your matches and enter results",
    "🎾 Турнир «{title}» начался!": "🎾 “{title}” has started!",
    "Сетка сформирована. Открой турнир — посмотри свой матч.": "The draw is ready. Open the tournament to see your match.",
    "⛔ Турнир отменен: {title}": "⛔ Tournament cancelled: {title}",
    "У этой игры есть записи в бухгалтерии. Сначала удалите их там.":
        "This game has accounting entries. Delete them there first.",
    "🏁 Турнир завершен: {title}": "🏁 Tournament finished: {title}",
    "Проверьте итоговую таблицу": "Check the final standings",
    "✅ Вы добавлены в турнир: {title}": "✅ You've been added to: {title}",
    "Код: {code}": "Code: {code}",
    "✅ Вы зарегистрированы: {title}": "✅ You're registered: {title}",
    "↩️ Вы отклонили приглашение: {title}": "↩️ You declined the invitation: {title}",
    "🎉 Место освободилось: {title}": "🎉 A spot opened up: {title}",
    "Подтвердите участие в приложении!": "Confirm in the app!",
    "Подтвердить": "Confirm",
    "📅 {date} {time}\nМы уведомим, когда место освободится.": "📅 {date} {time}\nWe'll let you know when a spot opens.",
    "⛔ Вы исключены из турнира: {title}": "⛔ You were removed from: {title}",
    "♻️ Вас заменили в турнире: {title}": "♻️ You were replaced in: {title}",
    "Новый участник: {name}": "New player: {name}",
    "✅ Организатор внес результат матча в турнире {title}": "✅ The organizer entered a match result in {title}",
    "✅ {name} внес(ла) результат матча в турнире {title}": "✅ {name} entered a match result in {title}",
    "✅ Вы в турнире: {title}": "✅ You're in: {title}",
    "📅 {date} {time}\nМесто освободилось, вы переведены из листа ожидания.": "📅 {date} {time}\nA spot opened up and you've moved off the waitlist.",
    "🎉 Место освободилось: {title}!": "🎉 A spot opened up: {title}!",
    "Группы и пары можно менять только до старта турнира": "Groups and pairs can only be changed before the start",
    "Укажите пол в профиле: в этом турнире микс-пары": "Set your gender in your profile: this tournament uses mixed pairs",
    "Места для этого пола заняты (микс-пары)": "All spots for your gender are taken (mixed pairs)",
    "Не распределены по группам: {names}": "Not assigned to a group: {names}",
    "Групп может быть от {a} до {b}": "There can be {a} to {b} groups",
    "Игрок не может быть в двух парах": "A player can't be in two pairs",
    "Пара должна быть из одной группы": "Both players in a pair must be in the same group",
    "Микс-пары: не у всех участников указан пол": "Mixed pairs: not every player has set a gender",
    "Микс-пары: нужно поровну девушек и парней (сейчас {w} и {m}). Выключите микс-пары или дождитесь участников": "Mixed pairs: need equal numbers of women and men (now {w} and {m}). Turn off mixed pairs or wait for more players",
    "Микс-пары: {a} и {b} не могут играть вместе, нужны девушка и парень": "Mixed pairs: {a} and {b} can't play together, each pair needs a woman and a man",
    "Игрок не может быть в двух группах": "A player can't be in two groups",
    "Группа {no}": "Group {no}",
    "{name}: этот формат нельзя выбрать для группы": "{name}: this format can't be used for a group",
    "{name}: выберите хотя бы один корт": "{name}: pick at least one court",
    "Один корт нельзя отдать двум группам": "One court can't go to two groups",
    "В турнире {courts} корт(а/ов), а группам отдано {given}": "The tournament has {courts} court(s), but groups were given {given}",
    "{name}: нужно минимум 4 игрока, сейчас {n}": "{name}: at least 4 players needed, now {n}",
    "{name}: для фикс-пар нужно чётное число игроков, сейчас {n}": "{name}: fixed pairs need an even number of players, now {n}",
    "{name}: количество раундов должно быть от {low} до {high}": "{name}: rounds must be between {low} and {high}",
    "{name}: для «Короля корта» нужно ровно 4 игрока на корт (мест {places}, сейчас {n})": "{name}: King of the court needs exactly 4 players per court ({places} places, now {n})",
    "Картинка больше 2 МБ": "The picture is larger than 2 MB",
    "Нужна картинка в формате JPEG": "The picture must be a JPEG",
    "Учёт этого турнира закрыт, списать взнос нельзя": "The books of this tournament are closed, the fee can't be taken",
    "Взнос этого игрока уже отмечен": "This player's fee is already recorded as paid",
    "Игра отменена, платить за неё не нужно": "The game is cancelled, there is nothing to pay",
    "На балансе не хватает денег": "Not enough money on the balance",
    "Оплата картой зачислена на ваш баланс": "Your card payment is on your balance",
    "{amount} AED на балансе: их можно потратить на следующие игры.": "{amount} AED is on your balance: use it for your next games.",
    "Оплата картой сейчас недоступна": "Card payments are not available right now",
    "За эту игру платить не нужно": "This game is free of charge",
    "Сначала запишитесь на турнир": "Sign up for the tournament first",
    "С баланса списан взнос за турнир «{title}»: {amount} AED.": "The fee for “{title}” was taken from your balance: {amount} AED.",
    "На балансе: {balance} AED.": "Balance: {balance} AED.",
    "Ваш баланс пополнен на {amount} AED.": "Your balance was topped up by {amount} AED.",
    "С вашего баланса списано {amount} AED.": "{amount} AED was taken off your balance.",
    "У вас есть деньги на балансе. Сначала заберите их у организатора.": "You still have money on your balance. Get it back from the organizer first.",
    "Взнос {amount} AED зачислен на ваш баланс.": "The {amount} AED fee was returned to your balance.",
    "Бесплатная игра вернулась к вам, её можно использовать снова.": "Your free game was returned, you can use it again.",
    "Учёт этого турнира закрыт, бесплатную игру использовать нельзя": "The books of this tournament are closed, a free game can't be used",
    "Часть взноса уже оплачена, бесплатная игра закрывает только весь взнос": "Part of the fee is already paid, a free game covers only a whole fee",
    "Нет бесплатных игр, которые действуют на дату этой игры": "There are no free games valid on the date of this game",
    "🎁 Вам начислены бесплатные игры: {n}.": "🎁 You have been given free games: {n}.",
    "Они действуют для игр до {day} включительно.": "They are valid for games up to and including {day}.",
    "Чтобы не платить взнос, нажмите «Использовать бесплатную игру» на странице турнира.":
        "To skip the fee, tap “Use a free game” on the tournament page.",
    "🎁 У вас есть бесплатная игра. Откройте турнир и нажмите «Использовать бесплатную игру».":
        "🎁 You have a free game. Open the tournament and tap “Use a free game”.",
    "Срок бесплатной отмены прошёл, взнос {amount} AED остаётся к оплате.":
        "The free cancellation period is over, the {amount} AED fee is still due.",
    "Вы создавали игры, вместе с аккаунтом они бы стёрлись. Сначала удалите их.":
        "You created games that would be erased with your account. Delete them first.",
    "Вы записаны на игру. Сначала снимитесь с неё.": "You are signed up for a game. Leave it first.",
    "За вами остался неоплаченный взнос. Сначала передайте его организатору.":
        "You still have an unpaid entry fee. Pay the organizer first.",
    "Завершить можно только идущий турнир": "Only a running tournament can be finished",
    "В игре ещё нет ни одного счёта, завершать нечего": "The game has no scores yet, there is nothing to finish",
    "Есть неподтверждённый счёт, сначала внесите его": "There is an unconfirmed score, enter it first",
    "Добавить раунд можно только в начатую игру": "A round can be added only to a started game",
    "Добавить раунд можно только в круговой игре": "A round can be added only to a round robin game",
    "Игра закончилась слишком давно, раунд уже не добавить": "The game ended too long ago to add a round",
    "Такого раунда нет": "There is no such round",
    "Такой группы нет": "There is no such group",
    "В этом формате добавить раунд нельзя": "A round can't be added in this format",
    "Не получилось составить пары для нового раунда": "Couldn't make pairs for the new round",
    "Раунды уже изменились, откройте игру заново": "The rounds have changed, open the game again",
    "Менять пары можно только в идущей игре": "Pairs can be changed only in a running game",
    "В этом формате пары менять нельзя": "Pairs can't be changed in this format",
    "Раунд уже сыгран, пары в нём не поменять": "The round is already played, its pairs can't be changed",
    "Игрок не может играть в двух местах сразу": "A player can't play in two places at once",
    "В раунде могут играть только участники этой игры и группы": "Only players of this game and group can play in the round",
    "В этом формате пары постоянные, менять можно только соперников и корты": "Pairs are fixed in this format, only opponents and courts can be changed",
    "Каждый корт должен быть занят одним матчем": "Every court must have exactly one match",
    "В одном из матчей уже появился счёт, откройте игру заново": "One of the matches already has a score, open the game again",
    "Турнир на выбывание нельзя завершить досрочно": "A knockout tournament cannot be finished early",
    "В турнире ещё нет матчей": "The tournament has no matches yet",
    "В следующих раундах уже есть результаты, завершить после этого раунда нельзя": "Later rounds already have results, so the tournament cannot end after this round",
    "⏱ Последний раунд: {title}": "⏱ Last round: {title}",
    "Организатор завершает турнир после раунда {n}": "The organizer is ending the tournament after round {n}",
    "Место за вами. Оплатите по кнопке и пришлите сюда скриншот чека или нажмите «Я оплатил(а)». Если заплатите наличными, нажмите «Наличными на месте».":
        "Your spot is booked. Pay with the button, then send a screenshot of the receipt here or tap “I've paid”. If you will pay in cash, tap “Cash on site”.",
    "У вас нет игр, за которые нужно прислать чек. Если вы уже заплатили, напишите организатору.":
        "You have no games that need a receipt. If you have already paid, message the organizer.",
    "За какую игру этот чек?":
        "Which game is this receipt for?",
    "Чек не найден":
        "Receipt not found",
    "Этот чек уже обработан":
        "This receipt has already been handled",
    "За эту игру платить уже не нужно":
        "There is nothing left to pay for this game",
    "валюта {got} вместо AED":
        "the currency is {got}, not AED",
    "на чеке {got} AED, а нужно {due} AED":
        "the receipt says {got} AED, the fee is {due} AED",
    "на чеке {got}, а нужно {due} AED":
        "the receipt says {got}, the fee is {due} AED",
    "сумма верная, валюта не читается":
        "the amount is right, the currency can't be read",
    "сумма не читается":
        "the amount can't be read",
    "дата на чеке {day}":
        "the receipt is dated {day}",
    "дата не читается":
        "the date can't be read",
    "на чеке есть слово «{word}»":
        "the receipt says “{word}”",
    "такой чек уже присылали: {name}":
        "this receipt was already sent by {name}",
    "Этот чек уже у организатора на проверке.":
        "The organizer is already checking this receipt.",
    "✅ Чек принят, взнос за «{title}» оплачен.":
        "✅ Receipt accepted, the fee for “{title}” is paid.",
    "Чек получен. Организатор проверит его, и я пришлю ответ.":
        "Receipt received. The organizer will check it and I'll let you know.",
    "Что не сошлось: {list}.":
        "What doesn't match: {list}.",
    "✅ Чек сошёлся, взнос отмечен":
        "✅ Receipt matches, the fee is recorded",
    "🧾 Проверьте чек":
        "🧾 Please check the receipt",
    "Получатель на чеке: {name}": "Paid to, on the receipt: {name}",
    "Не сошлось:":
        "Doesn't match:",
    "Отменить":
        "Undo",
    "Принять":
        "Accept",
    "Отклонить":
        "Reject",
    "Решать по чекам могут только админы":
        "Only admins can decide on receipts",
    "бот":
        "the bot",
    "Чек уже принят: {name}":
        "Already accepted by {name}",
    "Чек уже отклонён: {name}":
        "Already rejected by {name}",
    "Взнос уже отмечен, учёт закрыт или игрок не в игре. Проверьте взносы в бухгалтерии.":
        "The fee is already recorded, the books are closed or the player is not in the game. Check the fees in accounting.",
    "✅ Принял(а) {name}":
        "✅ Accepted by {name}",
    "❌ Отклонил(а) {name}":
        "❌ Rejected by {name}",
    "❌ Организатор не подтвердил оплату за «{title}», взнос не засчитан. Проверьте оплату и пришлите чек ещё раз или напишите организатору.":
        "❌ The organizer did not confirm the payment for “{title}”, the fee is not counted. Check the payment and send the receipt again, or message the organizer.",
    "Учёт этой игры закрыт, сначала откройте его":
        "The books of this game are closed, reopen them first",
    "Этот взнос уже вернули на баланс игрока. Спишите его в разделе «Балансы».":
        "This fee was already returned to the player's balance. Take it off under “Balances”.",
    "Сначала откройте приложение и запишитесь на игру.":
        "First open the app and sign up for a game.",
    "✅ Оплата подтверждена, взнос за «{title}» засчитан.":
        "✅ Payment confirmed, the fee for “{title}” is counted.",
    "Я оплатил(а)":
        "I've paid",
    "не видно, кому заплатили":
        "it's not clear who was paid",
    "получатель «{name}»":
        "it was paid to “{name}”",
    "Организатор уже проверяет вашу оплату.":
        "The organizer is already checking your payment.",
    "Спасибо! Организатор проверит оплату, и я пришлю ответ. Быстрее будет, если прислать сюда скриншот чека.":
        "Thank you! The organizer will check the payment and I'll let you know. It's faster if you send a screenshot of the receipt here.",
    "💬 Игрок нажал «Я оплатил», чека нет. Проверьте в Ziina":
        "💬 The player tapped “I've paid”, no receipt. Please check in Ziina",
}
