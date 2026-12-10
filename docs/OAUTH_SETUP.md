# Google OAuth Setup для AI MailMate

Інструкція для налаштування Google OAuth у Google Cloud Console у режимі тестування.

## Крок 1: Відкрити Google Cloud Console

1. Перейти на https://console.cloud.google.com
2. Увійти в обліковий запис Google (або створити новий проєкт)

## Крок 2: Створити новий проєкт

1. У верхньому лівому кутку натиснути "Select a Project"
2. Натиснути "New Project"
3. Ввести назву (наприклад, "AI MailMate")
4. Натиснути "Create"
5. Дочекатися створення проєкту ( 1-2 хвилини)

## Крок 3: Увімкнути Google Gmail API

1. У пошуку вгорі ввести "Gmail API"
2. Натиснути на результат "Gmail API"
3. Натиснути "Enable"
4. Дочекатися активації

## Крок 4: Створити OAuth 2.0 Consent Screen

1. У меню зліва перейти на "APIs & Services" → "OAuth consent screen"
2. Вибрати "External" (режим тестування)
3. Натиснути "Create"
4. Заповнити форму:
   - **App name**: "AI MailMate"
   - **User support email**: ваш email
   - **Developer contact**: ваш email
5. Натиснути "Save and Continue"
6. На сторінці "Scopes" натиснути "Save and Continue"
7. На сторінці "Test users" натиснути "Add users"
   - Додати свій email як тестовий користувач
   - Натиснути "Save and Continue"
8. Натиснути "Back to Dashboard"

## Крок 5: Створити OAuth 2.0 Credentials

1. У меню зліва перейти на "APIs & Services" → "Credentials"
2. Натиснути "Create Credentials" → "OAuth 2.0 Client IDs"
3. Якщо з'явиться повідомлення про налаштування OAuth consent screen, натиснути "Configure Consent Screen" і повернути назад
4. Вибрати тип застосунку: "Web application"
5. Заповнити форму:
   - **Name**: "AI MailMate Local"
   - **Authorized redirect URIs**: додати `http://localhost:8000/api/gmail/callback`
6. Натиснути "Create"
7. У вікні з усім інформацією скопіювати:
   - **Client ID**
   - **Client Secret**

## Крок 6: Оновити `.env`

```bash
GOOGLE_CLIENT_ID=<скопійований Client ID>
GOOGLE_CLIENT_SECRET=<скопійований Client Secret>
GOOGLE_REDIRECT_URI=http://localhost:8000/api/gmail/callback
FRONTEND_URL=http://localhost:5173
```

## Крок 7: Запустити застосунок

```bash
docker compose up --build -d
```

## Тестування

1. Відкрити `http://localhost:5173/settings` у браузері
2. Натиснути "Connect Gmail Account"
3. Авторизуватися з тим email, який ви додали як тестовий користувач
4. Дозволити доступ до Gmail
5. Перенаправлення на Settings з повідомленням `gmail=connected`

## Примітки

- **Режим тестування**: додавай нових користувачів у Google Cloud Console, щоб вони могли авторизуватися.
- **Перехід в Production**: коли будеш готова, у Google Cloud Console змінити режим з "External" на "Internal" або подати на верифікацію для публічного використання.
- **Redirect URI**: мусить точно відповідати в Google Cloud та у `.env`.
- **Scopes**: `openid`, `email`, `gmail.readonly`, `gmail.compose`. Якщо змінювати, оновити в `backend/app/services/gmail.py`.
