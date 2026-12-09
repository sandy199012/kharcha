-- Kharcha - Personal Expense & Udhar Tracker
-- Run this in Supabase SQL Editor

-- Enable UUID extension
create extension if not exists "uuid-ossp";

-- ======================
-- PROFILES (extends auth.users)
-- ======================
create table if not exists public.profiles (
  id uuid references auth.users on delete cascade primary key,
  full_name text,
  email text,
  monthly_salary numeric(12,2) default 40000,
  default_budget_limit numeric(12,2) default 25000,
  currency text default 'INR',
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

-- ======================
-- LOOKUP / MASTER TABLES
-- ======================
create table if not exists public.expense_categories (
  id serial primary key,
  name text unique not null,
  is_active boolean default true,
  sort_order int default 0
);

create table if not exists public.payment_modes (
  id serial primary key,
  name text unique not null,
  is_active boolean default true
);

create table if not exists public.grocery_categories (
  id serial primary key,
  name text unique not null
);

create table if not exists public.grocery_items (
  id serial primary key,
  name text not null,
  category_id int references public.grocery_categories(id),
  default_unit text default 'kg',
  is_active boolean default true
);

create table if not exists public.daily_kharcha_items (
  id serial primary key,
  name text not null,
  mapped_category text, -- maps to expense_categories.name
  is_active boolean default true
);

-- ======================
-- CORE TRANSACTIONS
-- ======================

-- Unified expenses table (covers Expense Log + Daily Kharcha + Grocery)
-- type: 'fixed' | 'daily' | 'grocery'
create table if not exists public.expenses (
  id uuid default uuid_generate_v4() primary key,
  user_id uuid references auth.users(id) on delete cascade not null,
  expense_date date not null,
  month_key text not null, -- e.g. 'Dec-2026' for easy filtering
  type text not null check (type in ('fixed', 'daily', 'grocery')),
  category text not null,
  description text,
  payment_mode text,
  amount numeric(12,2) not null default 0,
  -- Grocery specific
  grocery_item_id int references public.grocery_items(id),
  quantity numeric(10,3),
  unit text,
  rate_per_unit numeric(12,2),
  notes text,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create index idx_expenses_user_date on public.expenses(user_id, expense_date);
create index idx_expenses_user_month on public.expenses(user_id, month_key);
create index idx_expenses_type on public.expenses(type);

-- ======================
-- UDHAR / LEN-DEN
-- ======================
create table if not exists public.udhar_persons (
  id uuid default uuid_generate_v4() primary key,
  user_id uuid references auth.users(id) on delete cascade not null,
  name text not null,
  created_at timestamptz default now(),
  unique(user_id, name)
);

create table if not exists public.udhar_transactions (
  id uuid default uuid_generate_v4() primary key,
  user_id uuid references auth.users(id) on delete cascade not null,
  person_id uuid references public.udhar_persons(id) on delete cascade not null,
  transaction_date date not null,
  type text not null check (type in ('Diya', 'Wapas Mila', 'Liya', 'Wapas Diya')),
  amount numeric(12,2) not null,
  payment_mode text,
  expected_return_date date,
  notes text,
  created_at timestamptz default now()
);

create index idx_udhar_user on public.udhar_transactions(user_id);

-- ======================
-- MONTHLY BUDGET
-- ======================
create table if not exists public.monthly_budgets (
  id uuid default uuid_generate_v4() primary key,
  user_id uuid references auth.users(id) on delete cascade not null,
  month_key text not null, -- 'Dec-2026'
  salary numeric(12,2) default 40000,
  budget_limit numeric(12,2) default 25000,
  created_at timestamptz default now(),
  unique(user_id, month_key)
);

create table if not exists public.category_budgets (
  id uuid default uuid_generate_v4() primary key,
  user_id uuid references auth.users(id) on delete cascade not null,
  month_key text not null,
  category text not null,
  budget_limit numeric(12,2) default 0,
  unique(user_id, month_key, category)
);

-- ======================
-- ROW LEVEL SECURITY
-- ======================
alter table public.profiles enable row level security;
alter table public.expenses enable row level security;
alter table public.udhar_persons enable row level security;
alter table public.udhar_transactions enable row level security;
alter table public.monthly_budgets enable row level security;
alter table public.category_budgets enable row level security;

-- Profiles policies
create policy "Users can view own profile" on public.profiles
  for select using (auth.uid() = id);
create policy "Users can update own profile" on public.profiles
  for update using (auth.uid() = id);
create policy "Users can insert own profile" on public.profiles
  for insert with check (auth.uid() = id);

-- Expenses policies
create policy "Users can manage own expenses" on public.expenses
  for all using (auth.uid() = user_id);

-- Udhar policies
create policy "Users can manage own udhar persons" on public.udhar_persons
  for all using (auth.uid() = user_id);
create policy "Users can manage own udhar txns" on public.udhar_transactions
  for all using (auth.uid() = user_id);

-- Budget policies
create policy "Users can manage own monthly budgets" on public.monthly_budgets
  for all using (auth.uid() = user_id);
create policy "Users can manage own category budgets" on public.category_budgets
  for all using (auth.uid() = user_id);

-- Public read for master lists (no RLS needed or simple)
alter table public.expense_categories enable row level security;
create policy "Anyone can read categories" on public.expense_categories for select using (true);

alter table public.payment_modes enable row level security;
create policy "Anyone can read payment modes" on public.payment_modes for select using (true);

alter table public.grocery_categories enable row level security;
create policy "Anyone can read grocery categories" on public.grocery_categories for select using (true);

alter table public.grocery_items enable row level security;
create policy "Anyone can read grocery items" on public.grocery_items for select using (true);

alter table public.daily_kharcha_items enable row level security;
create policy "Anyone can read daily items" on public.daily_kharcha_items for select using (true);

-- ======================
-- TRIGGER: Auto create profile on signup
-- ======================
create or replace function public.handle_new_user()
returns trigger as $$
begin
  insert into public.profiles (id, full_name, email)
  values (new.id, new.raw_user_meta_data->>'full_name', new.email);
  return new;
end;
$$ language plpgsql security definer;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute procedure public.handle_new_user();

-- ======================
-- SEED DATA (from Excel Lists)
-- ======================
insert into public.expense_categories (name, sort_order) values
  ('Room Rent', 1),
  ('WiFi Bill', 2),
  ('Electricity Bill', 3),
  ('Petrol Bill', 4),
  ('Baby School Fees', 5),
  ('Tuition Fees', 6),
  ('Personal Kharcha', 7),
  ('Groceries & Food', 8),
  ('Mobile & Recharge', 9),
  ('Medical & Health', 10),
  ('Other Expenses', 11),
  ('Loan EMI', 12),
  ('Baby School Function', 13),
  ('Flat Mentainace', 14),
  ('Society Maintenance', 15),
  ('Laundry / Ironing', 16)
on conflict (name) do nothing;

insert into public.payment_modes (name) values
  ('UPI'), ('Cash'), ('Credit Card'), ('Debit Card'), ('Bank Transfer'), ('Wallet')
on conflict (name) do nothing;

insert into public.grocery_categories (name) values
  ('Atta, Rice & Dal'),
  ('Oil & Ghee'),
  ('Dairy & Milk'),
  ('Masala & Spices'),
  ('Tea, Sugar & Breakfast'),
  ('Vegetables & Fruits'),
  ('Dry Fruits & Snacks'),
  ('Cleaning & Toiletries'),
  ('Other')
on conflict (name) do nothing;

-- Note: Full grocery_items seed can be added later from Excel Lists sheet.
-- For now core structure is ready.