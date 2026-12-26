# Kharcha & Len-Den

Personal expense, daily kharcha, grocery and udhar (len-den) tracker.
Ek hi code dono jagah chalta hai:

* **Cloud (Render ya Vercel)** – mobile + laptop dono se kahin se bhi. Data PostgreSQL mein.
* **Local (Windows)** – `Start_Kharcha_Software.bat` double-click. Data `data/kharcha_local.db` (SQLite) mein.

## Phone pe app ki tarah install (Android / iPhone)

* **Android (Chrome):** site kholein → login → upar **Install app** (phone: More menu mein), ya Chrome menu ⋮ → *Add to Home screen*.
* **iPhone (Safari):** site kholein → Share button → *Add to Home Screen*.

Home screen pe Kharcha ka icon aa jayega aur full-screen app ki tarah khulega.

## Render settings

`render.yaml` mein sab likha hai (Python, free plan, Singapore). Environment variables:

| Key | Kya hai |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string (Neon / Render Postgres / Supabase) |
| `APP_PASSWORD` | Login password. Ise set karna zaroori hai, warna app bina password ke khul jayega |
| `SECRET_KEY` | Login cookie sign karne ke liye random string (Render khud bana deta hai) |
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

Har add/edit/delete pe ek auto backup database ki `app_backups` table mein banta hai (last 40 auto + saare manual).
"Backup Now" se manual backup, aur JSON/Excel download bhi kar sakte hain.

> Personal data (backups, `.db`, `.json` exports) kabhi bhi is repo mein commit na karein.
