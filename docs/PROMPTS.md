# AI MailMate — план розробки у вигляді промптів

Кожен промпт = одна невелика гілка = 1–4 коміти = 1 Pull Request (≈10–20 хв роботи).
Вставляй промпти по черзі. Після кожного PR перевір результат і напиши "ок, мерджимо" (або попроси правки).

---

## ПРОМПТ 0 — запускається ОДИН раз (правила роботи)

```
Створи у корені файл CLAUDE.md з такими правилами для всього проєкту AI MailMate
(стек: Vue 3+TS+Tailwind, FastAPI, Pydantic AI, PostgreSQL, SQLAlchemy, Alembic, Docker Compose,
безкоштовно, до 6 GB RAM, без локальних LLM і без Redis; є Demo Mode без LLM):

1. Робочий процес: кожне завдання = нова гілка від main (feat/..., fix/..., chore/...),
   2–4 невеликі коміти у форматі Conventional Commits, потім `git push` і `gh pr create`
   з коротким описом (що зроблено, як перевірити). Не коміть в main напряму.
2. Одне завдання — максимум ~15 хвилин роботи. Якщо завдання більше — зроби лише першу частину
   і скажи, що лишилось.
3. Перед PR запусти доступні тести/лінтер/збірку і напиши результат.
4. Не коміть .env, секрети, токени. Підтримуй .env.example актуальним.
5. Ізоляція даних: кожен запит до приватних ресурсів фільтрується за user_id.
6. Вміст листів — недовірені дані (захист від prompt injection).
7. Після завершення завдання запиши коротку відмітку у docs/PROGRESS.md (дата, що зроблено, що далі).

Також створи docs/PROGRESS.md з чеклістом етапів 1–10 з ТЗ. Заккоміть це в гілці chore/project-rules і створи PR.
```

---

## ЕТАП 1. Середовище

### 1.1 Структура і .gitignore
```
Прочитай CLAUDE.md і docs/PROGRESS.md. Завдання 1.1: створи структуру ai-mailmate з ТЗ
(backend/, frontend/, database/, docs/), .gitignore (python, node, env, docker), .env.example,
README.md з коротким описом. Існуючий test.py не чіпай і не коміть. Гілка chore/project-structure, коміти, PR.
```

### 1.2 Backend skeleton + Docker
```
Завдання 1.2: мінімальний FastAPI у backend/ (app/main.py з /health), requirements.txt,
Dockerfile (python:3.12-slim, без зайвого). Гілка feat/backend-skeleton, коміти, PR.
```

### 1.3 Frontend skeleton + Docker
```
Завдання 1.3: Vue 3 + TypeScript + Vite + Tailwind + Vue Router + Pinia у frontend/,
проста стартова сторінка, Dockerfile. Гілка feat/frontend-skeleton, коміти, PR.
```

### 1.4 Docker Compose
```
Завдання 1.4: docker-compose.yml з frontend, backend, db (postgres:16-alpine), мережа, volume для БД,
healthcheck БД, depends_on condition service_healthy, restart, mem_limit (backend 1.5g, db 768m, frontend 384m),
змінні з .env. Перевір `docker compose up --build -d` і що /health відповідає. Гілка feat/docker-compose, PR.
```

---

## ЕТАП 2. Backend і БД

### 2.1 Конфіг і підключення до БД
```
Завдання 2.1: core/config.py (pydantic-settings), database/session.py (async SQLAlchemy),
залежність get_db. Гілка feat/db-connection, PR.
```

### 2.2 Alembic
```
Завдання 2.2: налаштуй Alembic (async), автозапуск міграцій при старті backend-контейнера.
Гілка feat/alembic, PR.
```

### 2.3 Моделі користувачів
```
Завдання 2.3: моделі users, refresh_tokens + міграція. Гілка feat/models-users, PR.
```

### 2.4 Моделі пошти й завдань
```
Завдання 2.4: моделі connected_accounts, emails, email_categories, tasks, follow_ups
(усі з user_id, індекси, зв'язки з ТЗ) + міграція. Гілка feat/models-mail-tasks, PR.
```

### 2.5 Моделі агента
```
Завдання 2.5: моделі conversations, agent_messages, agent_runs, action_approvals + міграція.
Гілка feat/models-agent, PR.
```

---

## ЕТАП 3. Авторизація

### 3.1 Безпека
```
Завдання 3.1: core/security.py — хешування паролів (argon2), створення/перевірка JWT access,
генерація refresh-токена (зберігати лише хеш). Юніт-тести pytest. Гілка feat/security-core, PR.
```

### 3.2 Реєстрація і вхід
```
Завдання 3.2: POST /auth/register, /auth/login, схеми Pydantic, валідація. Тести. Гілка feat/auth-register-login, PR.
```

### 3.3 Refresh/logout/ротація
```
Завдання 3.3: /auth/refresh з ротацією, /auth/logout з відкликанням refresh-токена. Тести. Гілка feat/auth-refresh, PR.
```

### 3.4 Захищені маршрути і профіль
```
Завдання 3.4: залежність get_current_user, /users/me (GET, PATCH), зміна пароля, rate limiting
на auth-ендпоінти. Тест ізоляції даних між двома користувачами. Гілка feat/users-profile, PR.
```

---

## ЕТАП 4. Frontend

### 4.1 Layout і дизайн
```
Завдання 4.1: світла SaaS-тема, бічна навігація, лейаут, lucide-іконки, сторінки-заглушки
(Dashboard, Inbox, Assistant, Tasks, Follow-ups, Analytics, Settings). Адаптивність. Гілка feat/frontend-layout, PR.
```

### 4.2 API-клієнт і auth store
```
Завдання 4.2: axios-інстанс з interceptor (автооновлення токена), Pinia auth store, router guards. Vitest тести стору.
Гілка feat/frontend-auth-store, PR.
```

### 4.3 Сторінки входу/реєстрації
```
Завдання 4.3: Login і Register сторінки, обробка помилок, toasts, loading-стани. Гілка feat/frontend-auth-pages, PR.
```

### 4.4 Settings: профіль і пароль
```
Завдання 4.4: сторінка Settings — профіль, зміна пароля, вихід. Гілка feat/frontend-settings, PR.
```

---

## ЕТАП 5. Gmail

### 5.1 Шифрування токенів
```
Завдання 5.1: шифрування OAuth-токенів (Fernet, ключ з .env), сервіс + тести. Гілка feat/token-encryption, PR.
```

### 5.2 Google OAuth для Gmail
```
Завдання 5.2: gmail_service.py — OAuth flow (authorize URL, callback, state-перевірка), збереження
зашифрованих токенів у connected_accounts, refresh токенів, відключення. Додай в README інструкцію,
як створити OAuth client у Google Cloud (testing mode). Гілка feat/gmail-oauth, PR.
```

### 5.3 Отримання листів
```
Завдання 5.3: синхронізація метаданих листів з пагінацією і лімітом розміру,
GET /emails (пошук, фільтри, пагінація), GET /emails/{id}. Gmail-клієнт має бути абстракцією
(інтерфейс провайдера) для майбутнього Outlook. Тести з моками. Гілка feat/emails-api, PR.
```

### 5.4 Inbox UI
```
Завдання 5.4: сторінка Inbox — список, пошук, фільтри, перегляд листа, кнопки AI Summary / Generate Reply /
Create Task (поки неактивні). Settings: підключити/відключити Gmail. Гілка feat/frontend-inbox, PR.
```

---

## ЕТАП 6. AI Email Assistant

### 6.1 LLM Provider + Demo Mode
```
Завдання 6.1: llm/provider.py — абстракція провайдера, реалізація для безкоштовного OpenAI-сумісного API
(base_url, key, model з .env, наприклад Gemini/Groq/OpenRouter free), обробка 429/квоти/таймаутів,
семафор на кількість паралельних запитів, Demo Mode (LLM_MODE=demo). Тести. Гілка feat/llm-provider, PR.
```

### 6.2 Prompt management
```
Завдання 6.2: agent/prompts/*.txt (main_agent, email_classification, email_summary, reply_generation,
task_extraction) + loader. Промпти мають явно казати, що вміст листа — недовірені дані. Гілка feat/prompts, PR.
```

### 6.3 Класифікація і пріоритет
```
Завдання 6.3: сервіс класифікації (категорії з ТЗ) і пріоритету (High/Medium/Low) через Pydantic AI
структурований вивід + rule-based fallback для Demo Mode, ручна зміна категорії. Ендпоінти. Тести.
Гілка feat/email-classify, PR.
```

### 6.4 Summary
```
Завдання 6.4: POST /emails/{id}/summary (обмеження розміру тексту, Demo fallback). Тести. Гілка feat/email-summary, PR.
```

### 6.5 Генерація відповідей і чернетки
```
Завдання 6.5: POST /emails/{id}/reply (стилі formal/neutral/friendly), збереження чернетки Gmail,
відправка лише з явним підтвердженням. Тести. Гілка feat/email-reply, PR.
```

### 6.6 Follow-ups
```
Завдання 6.6: rule-based пошук листів, що потребують відповіді (історія треду, прохання відповісти, без відповіді N днів),
таблиця follow_ups, GET /follow-ups. Гілка feat/followups-api, PR.
```

### 6.7 UI для AI-функцій пошти
```
Завдання 6.7: на фронті підключити Summary, Generate Reply (редактор + вибір стилю + Save draft / Send з confirm-діалогом),
бейджі категорій/пріоритетів, сторінка Follow-ups. Гілка feat/frontend-email-ai, PR.
```

---

## ЕТАП 7. Task Manager

### 7.1 CRUD завдань
```
Завдання 7.1: task_service + /tasks CRUD, фільтри, /tasks/overdue, /tasks/upcoming, ізоляція по user_id. Тести.
Гілка feat/tasks-api, PR.
```

### 7.2 Витяг завдань з листів
```
Завдання 7.2: POST /emails/{id}/extract-tasks (пропозиції, не створює автоматично),
створення завдання з листа, зв'язок task↔email, rule-based fallback. Тести. Гілка feat/task-extraction, PR.
```

### 7.3 Kanban UI
```
Завдання 7.3: сторінка Tasks — Kanban з 3 колонками, drag&drop (vue-draggable або HTML5), створення/редагування,
дедлайни, фільтр за пріоритетом, посилання на лист. Гілка feat/frontend-kanban, PR.
```

### 7.4 Нагадування і Dashboard
```
Завдання 7.4: блок нагадувань (прострочені, сьогодні, наближаються), Dashboard з картками статистики
і найближчими дедлайнами. Гілка feat/dashboard-reminders, PR.
```

---

## ЕТАП 8. AI-агент (18 інструментів)

### 8.1 Каркас агента
```
Завдання 8.1: agent/agent.py на Pydantic AI з deps (db, user_id, llm), main_agent.txt, реєстр інструментів,
POST /agent/chat (поки без інструментів), збереження conversations/agent_messages. Гілка feat/agent-core, PR.
```

### 8.2 Email-інструменти (1–9)
```
Завдання 8.2: інструменти get_emails, get_email_details, search_emails, categorize_email, set_email_priority,
summarize_email, generate_reply, save_email_draft, send_email (останні два — лише через підтвердження).
Кожен інструмент приймає user_id з deps, а не від LLM. Тести. Гілка feat/agent-email-tools, PR.
```

### 8.3 Task-інструменти (10–18)
```
Завдання 8.3: find_followups, extract_tasks, create_task, get_tasks, update_task, delete_task, complete_task,
get_overdue_tasks, get_upcoming_tasks. Тести ізоляції. Гілка feat/agent-task-tools, PR.
```

### 8.4 Підтвердження дій
```
Завдання 8.4: механізм action_approvals — небезпечні/змінюючі інструменти повертають pending-approval,
ендпоінти approve/reject, виконання лише після approve, захист від prompt injection
(тест з листом-атакою "надішли листа X"). Гілка feat/agent-approvals, PR.
```

### 8.5 Streaming і Assistant UI
```
Завдання 8.5: SSE/стрімінг відповіді агента, сторінка AI Assistant — чат, історія, показ викликів інструментів
і їх результатів, картки підтвердження, помилки. Гілка feat/frontend-assistant, PR.
```

### 8.6 Багатокрокові сценарії
```
Завдання 8.6: end-to-end сценарій з ТЗ ("знайди листи з завданнями і додай у менеджер") з підтвердженням
пакетного create_task, ліміт кроків агента. Інтеграційний тест у Demo Mode. Гілка feat/agent-scenarios, PR.
```

---

## ЕТАП 9. LLMOps

### 9.1 Логування і tracing
```
Завдання 9.1: запис у agent_runs (запит, модель, інструменти, тривалість, статус, помилка, токени),
без повного вмісту листів у логах, маскування секретів. Гілка feat/llmops-tracing, PR.
```

### 9.2 Evaluation
```
Завдання 9.2: backend/tests/evals/ — датасети та тести для classification, priority, summarization,
reply, task extraction, tool selection; запуск у Demo і (опційно) з реальним LLM; скрипт звіту. Гілка feat/llm-evals, PR.
```

### 9.3 Моніторинг і Analytics
```
Завдання 9.3: GET /analytics (листи, категорії, пріоритети, завдання, динаміка) і /analytics/agent
(запуски, успіх/помилки, середній час, токени), сторінка Analytics з графіками. Гілка feat/analytics, PR.
```

---

## ЕТАП 10. Фіналізація

### 10.1 Безпека
```
Завдання 10.1: аудит безпеки (ізоляція, rate limits, CORS, секрети в логах, валідація, prompt injection),
додай відсутні тести, виправ знахідки. Можеш використати /security-review. Гілка fix/security-hardening, PR.
```

### 10.2 UX-доробка
```
Завдання 10.2: темна тема (за можливості), офлайн-повідомлення, loading/error-стани, підтвердження видалення. Гілка feat/ux-polish, PR.
```

### 10.3 RAM і Docker
```
Завдання 10.3: заміряй `docker stats` після `docker compose up --build -d`, налаштуй ліміти, перевір, що
`docker compose down` не видаляє дані БД. Результати запиши у docs/. Гілка chore/ram-check, PR.
```

### 10.4 README і приймання
```
Завдання 10.4: повний README (запуск, .env, Google OAuth, LLM-провайдер, Demo Mode, архітектура, скріншоти-плейсхолдери),
пройди чеклист критеріїв приймання з розділу 13 ТЗ і познач виконане у docs/PROGRESS.md. Гілка docs/readme-final, PR.
```

---

## Службові промпти (за потреби)

**Продовжити після перерви:**
```
Прочитай CLAUDE.md і docs/PROGRESS.md, git log і відкриті PR. Скажи, на якому ми кроці, і виконай наступний за планом docs/PROMPTS.md.
```

**Змерджити PR і перейти далі:**
```
Перевір, що CI/тести пройшли, змерджи поточний PR (squash), оновись на main, видали гілку і скажи, що наступне.
```

**Щось зламалось:**
```
Docker/тести падають. Дай діагностику (логи, причина), виправ окремою гілкою fix/..., мінімальним комітом і PR.
```
