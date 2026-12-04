# Лабораторна робота 4 — Безперервна інтеграція

## Командні репозиторії
- Бекенд (`withlist-api`): https://github.com/ttruna/withlist-api
- Фронтенд (`wishlist-ui`): https://github.com/ttruna/wishlist-ui

## Мій внесок
У межах лабораторної роботи я працювала над бекенд-частиною у репозиторії `withlist-api`:
- Підготувала та оновила `.env.example` для локального запуску сервісів (додано змінні `DB_SSLMODE`, `REDIS_HOST`, `ALGORITHM` та параметри підключення до бази даних і Redis).
- Виправила формування підключення до бази даних у `database.py` з урахуванням `DB_SSLMODE` та усунула конфлікти злиття.
- Перевірила локальний запуск Postgres, Redis та API разом із фронтендом `wishlist-ui` і відкрила Pull Request #2 (`feat/local-setup` -> `main`): https://github.com/ttruna/withlist-api/pull/2.

---

## Інструкція локального запуску

### 1. Клонування репозиторіїв
Створіть робочу директорію та клонуйте обидва репозиторії:

```bash
git clone [https://github.com/ttruna/withlist-api.git](https://github.com/ttruna/withlist-api.git)
git clone https://github.com/ttruna/wishlist-ui
