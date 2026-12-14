import type { Role, Screen } from "./model";
const ru = {
  screens: {
    overview: "Обзор",
    products: "Товары",
    stock: "Склады",
    orders: "Заказы",
    purchases: "Закупки",
    sync: "Интеграции",
    finance: "Финансы",
    reconcile: "Сверка",
  } satisfies Record<Screen, string>,
  roles: {
    admin: "Администратор",
    operator: "Оператор",
    viewer: "Наблюдатель",
  } satisfies Record<Role, string>,
  statuses: {
    new: "Новый",
    reserved: "В резерве",
    shipped: "Отгружен",
    returned: "Возвращён",
    cancelled: "Отменён",
    exception: "Дефицит",
    pending: "Ожидается",
    paid: "Оплачен",
    refunded: "Возврат денег",
    draft: "На согласовании",
    approved: "Согласовано",
    received: "Принято",
    mismatch: "Расхождение",
    verified: "Проверено",
    issues: "Есть пропуски",
    done: "Завершено",
    preview: "Предпросмотр",
    queued: "В очереди",
    running: "Обмен",
    retry: "Повтор",
    failed: "Ошибка",
    reviewed: "Проверено вручную",
    owner: "Не владелец",
    version: "Конфликт версии",
    unknown_sku: "Нет связи SKU",
    replay: "Повтор",
    applied: "Применено",
    order_changed: "Заказ изменён",
    closed: "Закрыто",
    open: "Открыто",
  },
  events: {
    import: "Заказ принят",
    receipt: "Приход",
    inventory: "Инвентаризация",
    transfer_in: "Перемещение · приход",
    transfer_out: "Перемещение · расход",
    reserve: "Резерв",
    release: "Снятие резерва",
    cancel: "Отмена",
    ship: "Отгрузка",
    payment: "Оплата",
    refund: "Возврат денег",
    return: "Возврат",
    exception: "Недостаточно товара",
  },
  warehouses: { N: "Северный", S: "Южный" },
  channels: {
    store: "Сайт",
    ozon: "Ozon",
    wb: "Wildberries",
    woo: "WooCommerce",
    erp: "ERP",
    moysklad: "МойСклад",
    oneC: "1С",
    "woo-local": "WooCommerce · Local real",
  },
};
export const locale = "ru-RU";
export const strings = ru;
export function lookup(dictionary: Record<string, string>, key: string) {
  return dictionary[key] ?? key;
}
export const wh = (key: string) => lookup(ru.warehouses, key);
export const channel = (key: string) => lookup(ru.channels, key);
export const statusName = (key: string) => lookup(ru.statuses, key);
export const eventName = (key: string) => lookup(ru.events, key);
export function num(x: number) {
  return x.toLocaleString(locale, { maximumFractionDigits: 2 });
}
export const rub = (x: number) => num(x) + " ₽";
export const fmt = (x: string, clock = true) =>
  new Date(x).toLocaleString(locale, {
    day: "2-digit",
    month: "short",
    ...(clock ? { hour: "2-digit", minute: "2-digit" } : {}),
    timeZone: "Europe/Moscow",
  });
