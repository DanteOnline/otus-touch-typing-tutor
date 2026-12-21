# Отчёт об уязвимостях

Защитный обзор фронтенда Next.js и бэкенда Django.

Классического XSS в разметке не видно: React экранирует вывод, `dangerouslySetInnerHTML` в проекте нет. Основные риски — секреты, модель доверия BFF↔API, права администратора и отсутствие защиты входа.

Уязвимости отсортированы по критичности: сначала самые критичные.

---

## Critical

### 1. Внутренний API доверяет общему секрету и заголовку `X-User-Id`

**Где:** `backend/core/authentication.py`, `lib/django-client.ts`

Django не проверяет пользовательский пароль на внутренних маршрутах. Достаточно общего `INTERNAL_API_SECRET` и UUID пользователя. Кто знает секрет и id, действует от имени этого пользователя: прогресс, waitlist, аналитика, а для админа — метрики.

Секрет один на всех, без ротации и без привязки к конкретному сервису. Сравнение через `!=`, не constant-time.

**Почему critical:** это полный обход пользовательской аутентификации на стороне API. Риск резко растёт, если Django доступен не только из внутренней сети Next.

**Статус:** принята компенсирующая мера. Схема `INTERNAL_API_SECRET` + `X-User-Id` не менялась. Django не публикуется наружу: локально слушает `127.0.0.1:8000`, в production доступен только во внутренней Docker-сети. Деплой проверяет, что контейнер `touch-typing-django` не публикует порты на хост.

**Что сделать при ужесточении модели:** заменить схему на короткоживущие подписанные токены; сравнивать секреты constant-time. Не публиковать Django наружу.

### 2. Секреты по умолчанию зашиты в код и в `.env.example`

**Где:** `backend/config/settings.py`, `.env.example`

Если переменные не заданы, Django берёт известные значения:

- `DJANGO_SECRET_KEY=dev-insecure-secret-change-in-production`
- `INTERNAL_API_SECRET=dev-internal-secret-change-in-production`
- `DJANGO_DEBUG` по умолчанию `"1"`

Эти строки лежат в репозитории. Для локальной разработки это ожидаемо, для любого доступного извне стенда — компрометация.

**Что сделать:** в production падать при старте, если секреты пустые или совпадают с dev-значениями. Не оставлять fallback в `settings.py`.

### 3. Деплой не передаёт ключевые production-секреты

**Где:** `scripts/deploy-vps.py`, `scripts/deploy-vps.mjs`, `docker-compose.prod.yml`

Скрипты пишут на сервер `.env.production` только с `AUTH_SECRET`, `ADMIN_EMAIL`, `AUTH_URL`. В compose при этом ожидаются `DJANGO_SECRET_KEY` и `INTERNAL_API_SECRET`. Их в production-файле нет.

Итог: Django может подняться на пустых или дефолтных секретах, а связка Next↔Django — на непредсказуемой конфигурации. Плюс `AUTH_URL` собирается как `http://...`, без HTTPS.

**Что сделать:** генерировать и записывать все секреты при деплое; не стартовать контейнеры без них; публиковать приложение только по HTTPS.

---

## High

### 4. Роль ADMIN выдаётся по email при регистрации

**Где:** `backend/accounts/roles.py`, `backend/accounts/serializers.py`

Кто первым регистрируется с `ADMIN_EMAIL`, получает роль `ADMIN`. Подтверждения почты нет. В `.env.example` указан `admin@example.com`. Скрипт деплоя прямо пишет: админский вход — зарегистрироваться этим email.

Если админский ящик ещё не занят, любой может забрать админку.

**Что сделать:** создавать администратора отдельно, не через публичную регистрацию; подтверждать email; не использовать предсказуемый `ADMIN_EMAIL`.

### 5. Нет защиты от перебора пароля и слабая политика паролей

**Где:** `backend/accounts/views.py`, `lib/validation.ts`, `backend/config/settings.py`

Нет rate limit, lockout и CAPTCHA на login/register. Пароль — минимум 6 символов. В Django не заданы `AUTH_PASSWORD_VALIDATORS`.

Публичные `POST /api/v1/auth/login/` и `/api/register` можно долбить без ограничений.

**Что сделать:** лимит попыток, более длинный пароль, стандартные валидаторы Django.

### 6. Open redirect после входа

**Где:** `components/auth/LoginForm.tsx`

После успешного `signIn` форма делает `router.push(callbackUrl)`, где `callbackUrl` берётся из query без проверки, что это внутренний путь приложения.

Это классический open redirect: после логина пользователя можно увести на чужой URL. Часто используется в фишинге.

**Что сделать:** принимать только относительные пути своего origin, иначе редирект на `/trainer`.

### 7. Production-бэкенд запускается через `runserver` и может остаться в DEBUG

**Где:** `backend/Dockerfile`, `backend/config/settings.py`

Образ Django слушает `0.0.0.0:8000` командой `runserver` — это dev-сервер. `DEBUG` выключается только если в окружении явно задано `DJANGO_DEBUG=0`. Compose это делает, но сам Django по умолчанию в DEBUG.

При `DEBUG=1` наружу могут уйти трассировки и настройки. `runserver` не рассчитан на production.

**Что сделать:** gunicorn/uvicorn, `DEBUG=False` без fallback, не публиковать порт Django.

### 8. Небезопасный деплой по SSH

**Где:** `scripts/deploy-vps.py`, `scripts/deploy-vps.mjs`, `.env.example`

- вход root по паролю;
- Python-скрипт принимает любой host key (`AutoAddPolicy`);
- в `.env.example` указан реальный на вид IP и пароль-заглушка;
- приложение публикуется по HTTP.

Это риск перехвата деплоя и учётных данных сервера.

**Что сделать:** SSH-ключи, проверка host key, не хранить пароль VPS в `.env`, TLS перед приложением.

---

## Medium

### 9. Роль администратора на фронте берётся из JWT и не обновляется

**Где:** `lib/auth.ts`, `app/admin/page.tsx`, `lib/admin.ts`

BFF и страница `/admin` смотрят `session.user.role` из JWT. Django для метрик проверяет роль в БД — это хорошо. Но UI и BFF могут считать пользователя админом, пока жив токен, даже если роль уже сняли. Наоборот, `sync_user_role` срабатывает на login/`/me`, а не на каждом admin-запросе BFF.

Реальные метрики Django всё ещё закрывает `IsAdminRole`. Риск — рассинхрон прав и лишний доступ к админскому UI.

**Что сделать:** на admin-маршрутах заново читать роль из Django `/me`.

### 10. CSRF для cookie-сессии Next.js закрыт не полностью

**Где:** BFF-роуты `app/api/progress/route.ts`, `app/api/waitlist/route.ts`, `app/api/analytics/events/route.ts`

Сессия Auth.js — cookie. Отдельных CSRF-токенов на этих POST/PATCH нет. SameSite=Lax у современных браузеров снижает риск, но это не явная защита приложения. Django CSRF middleware для DRF API фактически не является основным барьером: API опирается на Bearer, не на session cookie.

**Что сделать:** проверять Origin/Referer на мутациях BFF или требовать CSRF-токен.

### 11. Перечисление пользователей при регистрации

**Где:** `backend/accounts/views.py`, `app/api/register/route.ts`

Если email занят, API отвечает `409` и текстом «Пользователь с таким email уже существует». Логин при этом отвечает одинаково. По регистрации можно проверять, есть ли аккаунт.

**Что сделать:** единый нейтральный ответ либо подтверждение email.

### 12. Нет security-заголовков на Next.js

**Где:** `next.config.ts`, `app/layout.tsx`

Нет CSP, `X-Frame-Options`/`frame-ancestors`, `Referrer-Policy`, HSTS. Django ставит `XFrameOptionsMiddleware`, фронтенд — нет. Страницы можно встроить в чужой iframe (clickjacking). Без CSP любая будущая XSS будет опаснее.

**Что сделать:** задать заголовки в `next.config.ts` или на reverse proxy.

### 13. `trustHost: true` у Auth.js

**Где:** `lib/auth.ts`

Auth.js доверяет Host из запроса. За reverse proxy с неверной конфигурацией это влияет на callback URL и cookie host.

**Что сделать:** явно задать `AUTH_URL` и не полагаться на произвольный Host.

### 14. Клиент может накрутить прогресс и аналитику

**Где:** `backend/training/views.py`, `backend/analytics/views.py`

Авторизованный пользователь сам присылает `currentLevel` и `markCourseCompleted`. Сервер только clamp'ит уровень, но не проверяет, что упражнения реально пройдены. События аналитики тоже принимает с клиента, без серверной проверки сценария. Можно исказить воронку и метрики fake door.

**Что сделать:** серверная фиксация прохождения уровня; не доверять клиентским событиям как источнику истины для бизнес-решений.

### 15. CORS и публичный Django API

**Где:** `backend/config/settings.py`

CORS разрешает `localhost:3000`. Само по себе это нормально для локальной связки. Если порт 8000 доступен извне, публичные login/register открыты напрямую, в обход Next. Внутренние методы всё ещё требуют секрет.

В `docker-compose.prod.yml` порт Django наружу не опубликован — это правильное ограничение, его нельзя ослаблять.

---

## Low

### 16. Сравнение internal secret не constant-time

**Где:** `backend/core/authentication.py`

Теоретический timing side-channel. На практике важнее сам факт общего секрета, но сравнение лучше делать через `hmac.compare_digest`.

### 17. Нет подтверждения email и восстановления пароля

Регистрация сразу создаёт рабочий аккаунт. Нет verify/reset. Это упрощает захват чужого или админского email и усложняет реакцию на компрометацию.

### 18. В `.env.example` светятся детали инфраструктуры

IP, SSH user `root`, порт деплоя. Даже без настоящего пароля это разведданные.

### 19. Зависимости npm

Ранее `npm install` показал набор advisory в дереве пакетов. Имеет смысл регулярно смотреть `npm audit` и обновлять Next/Auth/eslint. Конкретные CVE в этом обзоре не перепроверялись.

---

## Что выглядит нормально

- Пароли хешируются через Django `set_password`.
- BFF-роуты прогресса, waitlist, analytics и metrics проверяют сессию; metrics ещё и роль ADMIN.
- Django `AdminMetricsView` дополнительно проверяет `IsAdminRole`.
- SQL через ORM, сырых запросов нет.
- Секреты BFF (`INTERNAL_API_SECRET`, `AUTH_SECRET`) не читаются в клиентских компонентах.
- `.dockerignore` исключает `.env`.
- В production compose Django не проброшен на хост, наружу смотрит только Next.

---

## Приоритет исправлений

1. Не публиковать Django наружу (компенсирующая мера для п.1). Секреты по умолчанию убраны из runtime Django; деплой по-прежнему должен передавать уникальные production-секреты.
2. Закрыть выдачу ADMIN через публичную регистрацию.
3. Rate limit на login/register и более строгий пароль.
4. Валидировать `callbackUrl`.
5. Production: gunicorn, `DEBUG=False`, HTTPS, security headers.
6. Пересмотреть модель `INTERNAL_API_SECRET` + `X-User-Id`.
