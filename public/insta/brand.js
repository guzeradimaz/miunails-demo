/* Brand data for the direct-automation emulator (insta/index.html).
   Miu Nails: nail studio, Minsk, Makayonka 12V, basement floor. Prices are placeholders («от», примерно), same as bot/config.json. */
window.BRAND = {
  name: 'Miu Nails',
  handle: 'miunails_studio',
  initials: 'M',
  category: 'Ногтевая студия',
  city: 'Макаёнка',
  address: 'Минск, ул. Макаёнка 12В, цокольный этаж (вход с торца)',
  phone: '+375 29 210-39-49',
  phoneTel: '+375292103949',
  rating: '81 отзыв на Яндекс Картах',
  // real opening hours are unknown: open:0/close:24 keeps the emulator out of "night" mode
  hours: { text: 'по записи', open: 0, close: 24 },
  masters: ['мастер'],
  masterOnDuty: 'Мастер',
  currency: 'BYN',
  priceNote: 'Цены примерные, «от».',

  links: {
    booking: '../site/#price',
    bot: '../bot/',
    back: '../'
  },

  classes: [
    { t: 'Стандарт', short: 'Цена от', keys: ['стандарт', 'обычн', 'классик'] }
  ],

  services: [
    { id: 'mani', name: 'Маникюр с покрытием гель-лак', short: 'Маникюр', keys: ['маник', 'ногт', 'покрыт', 'гель', 'лак'], p: [50], dur: '~2 часа' },
    { id: 'mani0', name: 'Маникюр без покрытия', short: 'Без покрытия', keys: ['без покрыт', 'гигиен'], p: [30], dur: '~1 час' },
    { id: 'ext', name: 'Наращивание', short: 'Наращивание', keys: ['наращ', 'удлин'], p: [80], dur: '~3 часа' },
    { id: 'corr', name: 'Коррекция наращивания', short: 'Коррекция', keys: ['коррекц', 'перекрыт'], p: [65], dur: '~2,5 часа' },
    { id: 'pedi', name: 'Педикюр с покрытием', short: 'Педикюр', keys: ['педик', 'стоп'], p: [65], dur: '~1,5 часа' }
  ],

  times: ['10:00', '12:00', '14:00', '16:00', '18:00', '20:00'],

  quick: ['Сколько стоит маникюр?', 'Как вас найти?', 'Есть окно в субботу?', 'Фото работ'],

  text: {
    priceAll: 'Цены «от», примерно 👇',
    priceDepends: ', точнее у мастера',
    priceBook: 'Записать? Подберу время.',
    hoursWho: 'Студия работает ',
    photosChip: 'Фото работ',
    photosIntro: 'Наши работы 👇',
    photosOutro: 'Больше работ в профиле.',
    bookAsk: 'Что делаем? 💅',
    clsAsk: 'Какой вариант?',
    clsLabel: 'Вариант',
    btnSite: 'Цены, работы и как найти',
    btnBot: 'Клуб в Viber: карта визитов',
    afterBook: 'Маршрут до двери по фото придёт в Viber. Мы в цоколе, вход с торца.',
    commentAsk: 'Подскажу цену и свободное время 👇',
    leadsTitle: 'Заявок за вечер',
    onDuty: 'мастер ответит между клиентками',
    confirmHello: ', здравствуйте!',
    pricePrefix: 'от ',
    clsLower: false,
    asideH1: '«Сколько стоит?» и «где вы?» - ответ за 3 секунды',
    asideLead: 'Цена, вход с торца и запись - пока мастер с клиенткой.',
    asideList: '<li><b>Ответ</b> с ценой за 3 секунды</li><li><b>Маршрут</b> до двери в цоколе</li><li><b>Заявка</b> сразу у мастера</li>',
    asideHint: 'Нажмите «Смотреть сценарий». Демо, цены примерные.'
  },

  works: [
    { src: '../img/art.jpg', cap: 'Сюда - фото из Instagram (пока фото-пример)' },
    { src: '../img/hero.jpg', cap: 'Сюда - фото из Instagram (пока фото-пример)' },
    { src: '../img/polish.jpg', cap: 'Сюда - фото из Instagram (пока фото-пример)' }
  ],

  story: {
    img: '../img/hero.jpg',
    text: 'Матовое покрытие · есть окна на неделе',
    service: 'mani',
    reply: 'А в субботу есть окно?',
    cls: 0
  },

  post: {
    img: '../img/art.jpg',
    caption: 'Маникюр и педикюр на Макаёнка 12В. Цена и свободное время - в директ за пару секунд.',
    likes: 52,
    comments: [{ u: 'demo.client', t: 'Какая красота 😍' }],
    comment: 'цена?',
    service: 'mani'
  },

  demo: {
    start: '21:47',
    client: { name: 'Клиентка', handle: 'client.demo', initials: 'К', phone: '+375 29 000-00-01' }
  },

  // demo leads (placeholders, for the master tab)
  leads: [
    { name: 'Клиентка 1 (демо)', handle: 'client1.demo', initials: '1', src: 'direct', time: '21:12', svc: 'mani', cls: 0, day: 1, at: '18:00',
      phone: '+375 29 000-00-02', status: 'new', quote: 'А есть окно в субботу?' },
    { name: 'Клиентка 2 (демо)', handle: 'client2.demo', initials: '2', src: 'comment', time: '20:16', svc: 'ext', cls: 0,
      status: 'new', quote: 'цена?', note: 'Получила прайс в директ, пока без записи' },
    { name: 'Клиентка 3 (демо)', handle: 'client3.demo', initials: '3', src: 'story', time: '19:34', svc: 'pedi', cls: 0, day: 2, at: '12:00',
      phone: '+375 44 000-00-03', status: 'ok', quote: 'Педикюр на четверг можно?' },
    { name: 'Клиентка 4 (демо)', handle: 'client4.demo', initials: '4', src: 'direct', time: '19:08', svc: 'corr', cls: 0, day: 1, at: '20:00',
      phone: '+375 33 000-00-04', status: 'no', quote: 'Коррекцию завтра вечером?', note: 'Перенесла на следующую неделю' }
  ]
};
