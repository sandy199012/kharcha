# Kharcha – Personal Expense & Udhar Tracker

Complete mobile-first web app (PWA – installable on Android) with Supabase backend and Excel export.

Matches your original Excel dashboard:
- Dashboard (totals, month filter, category breakdown, source split)
- Expense Log (Fixed bills)
- Daily Kharcha
- Grocery List
- Udhar / Len-Den
- Monthly Budget (salary + category limits)
- Full Excel report download

---

## Quick Start (Live in ~15 minutes)

### 1. Supabase (Database + Auth)

1. Go to https://supabase.com → **New Project**
2. Wait for project to be ready
3. Open **SQL Editor** → New query
4. Copy **entire** content of `supabase/schema.sql` → Paste → **Run**
5. Go to **Project Settings → API**
   - Copy **Project URL**
   - Copy **anon public** key

### 2. GitHub

1. Create a new repository on GitHub
2. Upload / push the entire `kharcha` folder contents

### 3. Render (Hosting)

1. Go to https://render.com → **New → Web Service**
2. Connect your GitHub repo
3. Settings:
   - **Name**: kharcha (or any)
   - **Runtime**: Node
   - **Build Command**: `npm install && npm run build`
   - **Start Command**: `npm start`
4. **Environment Variables** (add these two):
   ```
   NEXT_PUBLIC_SUPABASE_URL = <your Project URL>
   NEXT_PUBLIC_SUPABASE_ANON_KEY = <your anon key>
   ```
5. Click **Create Web Service** → Wait for deploy
6. You will get a live URL (e.g. `https://kharcha-xxxx.onrender.com`)

### 4. Use on Phone (Android)

1. Open the live URL in **Chrome**
2. Menu (⋮) → **Add to Home screen** / **Install app**
3. App icon appears on home screen – works like a native app

---

## Local Development (optional)

```bash
cd kharcha
cp .env.example .env.local
# Paste your Supabase URL + anon key

npm install
npm run dev
```

Open http://localhost:3000

---

## Features Checklist

| Feature                    | Status |
|---------------------------|--------|
| Login / Signup            | ✅     |
| Dashboard + Month filter  | ✅     |
| Add Fixed / Daily / Grocery | ✅   |
| Udhar (Len-Den) tracking  | ✅     |
| Monthly Budget + limits   | ✅     |
| Excel full report         | ✅     |
| PWA (Android install)     | ✅     |
| Auth protection           | ✅     |
| Multi-user (private data) | ✅     |

---

## Project Structure

```
kharcha/
├── supabase/schema.sql          ← Run once in Supabase
├── src/
│   ├── app/
│   │   ├── page.tsx             ← Dashboard
│   │   ├── login/
│   │   ├── add-expense/
│   │   ├── udhar/
│   │   ├── budget/
│   │   └── export/
│   ├── middleware.ts            ← Auth guard
│   ├── lib/
│   └── types/
├── public/manifest.json         ← PWA
├── package.json
└── README.md
```

---

## Notes

- First time → Sign Up with email + password
- Data is private per user (Row Level Security)
- Excel export matches your original sheet structure
- After deploy just open the URL and start using

If any error comes during Supabase SQL or Render deploy, send the error message and I will fix it.
