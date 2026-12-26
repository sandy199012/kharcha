# Batua

Expense, daily kharcha, grocery and udhar (len-den) tracker. Har user ka apna alag batua.
Ek hi code dono jagah chalta hai:

* **Cloud (Render ya Vercel)** – mobile + laptop dono se kahin se bhi. Data PostgreSQL mein.
* **Local (Windows)** – `Start_Kharcha_Software.bat` double-click. Data `data/kharcha_local.db` (SQLite) mein.

## Phone pe app ki tarah install (Android / iPhone)

* **Android (Chrome):** site kholein → login → upar **Install app** (phone: More menu mein), ya Chrome menu ⋮ → *Add to Home screen*.
* **iPhone (Safari):** site kholein → Share button → *Add to Home Screen*.

Home screen pe Batua ka icon aa jayega aur full-screen app ki tarah khulega.

## Users aur admin

* **Admin** (pehla account): username `sandy`, password `APP_PASSWORD`. Profiles se pehle ka saara data isi account mein hai.
* **Naya user:** login page par *Apna batua banayein* → admin **Sabke batue** mein Approve kare. Ya admin wahin se seedha user bana de.
* Har user ko sirf apna data dikhta hai. Admin sabka data dekh sakta hai, badal nahi sakta. Admin login band kar sakta hai aur naya password de sakta hai.
* Admin apna password bhool jaye to database ki `users` table mein `id = 1` ka `password_hash` khaali (`''`) kar dein, phir `APP_PASSWORD` se login hoga.
* Purane database apne aap upgrade hote hain. Purani tables (`app_settings`, `expense_categories`, ...) waise hi rehti hain, bas use nahi hotin.

## Render settings

`render.yaml` mein sab likha hai (Python, free plan, Singapore). Environment variables:

| Key | Kya hai |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string (Neon / Render Postgres / Supabase) |
| `APP_PASSWORD` | Admin ka pehla password. Zaroori hai, warna app bina login ke khul jayega. Admin app mein apna password badal de to yeh kaam nahi karta |
| `OWNER_USERNAME`, `OWNER_NAME` | Admin ka username aur naam, sirf pehli baar account bante waqt (default `sandy`, `Sandy`) |
| `APP_TIMEZONE` | Default `Asia/Kolkata` |

Start command: `python app.py` · Health check: `/healthz`

## Vercel settings

`vercel.json` mein sab likha hai (free Hobby plan, Singapore). `api/index.py` wahi `app.py` Vercel Function ki tarah chalata hai, aur sirf `main` branch deploy hoti hai.

1. Vercel mein **Add New → Project** se yeh repo import karein.
2. **Environment Variables** mein `DATABASE_URL` aur `APP_PASSWORD` daalein (upar wali table). Render wala hi `DATABASE_URL` dene par data wahi rahega.
3. **Deploy** dabayein. Baad mein koi variable badle to **Redeploy** karna padta hai.

Ek upload lagbhag 3 MB tak ka ho sakta hai (Vercel ki 4.5 MB request limit). Vercel par app khulne par startup backup nahi banta, har badlav wala auto backup banta hai.

## Purana data laana

App mein **Lists & Backup** tab → purani `.json` backup, `.db` file ya Excel `.xlsx` upload karke Restore.

## Backups

Har add/edit/delete pe ek auto backup database ki `app_backups` table mein banta hai (har user ke last 40 auto + saare manual).
"Backup Now" se manual backup, aur JSON/Excel download bhi kar sakte hain.

> Personal data (backups, `.db`, `.json` exports) kabhi bhi is repo mein commit na karein.
