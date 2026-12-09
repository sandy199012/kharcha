"use client";

import { useEffect, useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  formatCurrency,
  formatNumber,
  getCurrentMonthKey,
  getMonthKey,
} from "@/lib/utils";
import {
  Wallet,
  TrendingUp,
  ArrowDownLeft,
  ArrowUpRight,
  Plus,
  FileSpreadsheet,
  LogOut,
  Menu,
  X,
  IndianRupee,
} from "lucide-react";
import type { Expense, UdharTransaction } from "@/types/database";

export default function DashboardPage() {
  const [user, setUser] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [monthKey, setMonthKey] = useState(getCurrentMonthKey());
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [udharTxns, setUdharTxns] = useState<UdharTransaction[]>([]);
  const [menuOpen, setMenuOpen] = useState(false);
  const router = useRouter();
  const supabase = createClient();

  useEffect(() => {
    const checkUser = async () => {
      const { data: { user } } = await supabase.auth.getUser();
      if (!user) {
        router.push("/login");
        return;
      }
      setUser(user);
      await loadData(user.id);
      setLoading(false);
    };
    checkUser();
  }, []);

  const loadData = async (userId: string) => {
    const { data: exp } = await supabase
      .from("expenses")
      .select("*")
      .eq("user_id", userId)
      .order("expense_date", { ascending: false });

    const { data: udhar } = await supabase
      .from("udhar_transactions")
      .select("*, person:udhar_persons(name)")
      .eq("user_id", userId);

    setExpenses(exp || []);
    setUdharTxns(udhar || []);
  };

  const handleLogout = async () => {
    await supabase.auth.signOut();
    router.push("/login");
  };

  // Calculations
  const allTimeTotal = expenses.reduce((s, e) => s + Number(e.amount), 0);
  const monthExpenses = expenses.filter((e) => e.month_key === monthKey);
  const monthTotal = monthExpenses.reduce((s, e) => s + Number(e.amount), 0);

  const totalGiven = udharTxns
    .filter((t) => t.type === "Diya")
    .reduce((s, t) => s + Number(t.amount), 0);
  const totalReceived = udharTxns
    .filter((t) => t.type === "Wapas Mila")
    .reduce((s, t) => s + Number(t.amount), 0);
  const totalBorrowed = udharTxns
    .filter((t) => t.type === "Liya")
    .reduce((s, t) => s + Number(t.amount), 0);
  const totalPaidBack = udharTxns
    .filter((t) => t.type === "Wapas Diya")
    .reduce((s, t) => s + Number(t.amount), 0);

  const netToReceive = totalGiven - totalReceived;
  const netToPay = totalBorrowed - totalPaidBack;

  // Category breakdown for selected month
  const categoryMap = new Map<string, { total: number; count: number }>();
  monthExpenses.forEach((e) => {
    const cur = categoryMap.get(e.category) || { total: 0, count: 0 };
    cur.total += Number(e.amount);
    cur.count += 1;
    categoryMap.set(e.category, cur);
  });
  const categoryBreakdown = Array.from(categoryMap.entries())
    .map(([category, v]) => ({ category, ...v }))
    .sort((a, b) => b.total - a.total);

  // Source split
  const fixedTotal = monthExpenses
    .filter((e) => e.type === "fixed")
    .reduce((s, e) => s + Number(e.amount), 0);
  const dailyTotal = monthExpenses
    .filter((e) => e.type === "daily")
    .reduce((s, e) => s + Number(e.amount), 0);
  const groceryTotal = monthExpenses
    .filter((e) => e.type === "grocery")
    .reduce((s, e) => s + Number(e.amount), 0);

  // Available months
  const months = Array.from(new Set(expenses.map((e) => e.month_key))).sort().reverse();
  if (!months.includes(getCurrentMonthKey())) {
    months.unshift(getCurrentMonthKey());
  }

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-slate-500">Loading Kharcha...</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 pb-20">
      {/* Header */}
      <header className="bg-primary-700 text-white sticky top-0 z-40 shadow-md">
        <div className="max-w-5xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <IndianRupee className="w-6 h-6" />
            <h1 className="text-lg font-bold">Kharcha</h1>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={monthKey}
              onChange={(e) => setMonthKey(e.target.value)}
              className="bg-primary-600 text-white text-sm rounded-lg px-2 py-1.5 border-0 focus:ring-2 focus:ring-white/50"
            >
              <option value="All">All Time</option>
              {months.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
            <button
              onClick={() => setMenuOpen(!menuOpen)}
              className="p-2 rounded-lg hover:bg-primary-600"
            >
              {menuOpen ? <X size={20} /> : <Menu size={20} />}
            </button>
          </div>
        </div>

        {/* Mobile menu */}
        {menuOpen && (
          <div className="bg-primary-800 border-t border-primary-600 px-4 py-3 space-y-2">
            <Link href="/add-expense" className="block py-2" onClick={() => setMenuOpen(false)}>
              + Add Expense
            </Link>
            <Link href="/udhar" className="block py-2" onClick={() => setMenuOpen(false)}>
              Udhar / Len-Den
            </Link>
            <Link href="/budget" className="block py-2" onClick={() => setMenuOpen(false)}>
              Monthly Budget
            </Link>
            <Link href="/export" className="block py-2" onClick={() => setMenuOpen(false)}>
              Excel Export
            </Link>
            <button onClick={handleLogout} className="flex items-center gap-2 py-2 text-red-200">
              <LogOut size={16} /> Logout
            </button>
          </div>
        )}
      </header>

      <main className="max-w-5xl mx-auto px-4 py-5 space-y-5">
        {/* Summary Cards */}
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          <div className="stat-card">
            <div className="flex items-center gap-2 text-slate-500 text-xs">
              <Wallet size={14} /> Total Expenses
            </div>
            <div className="text-xl font-bold text-slate-900">
              {formatCurrency(monthKey === "All" ? allTimeTotal : monthTotal)}
            </div>
            <div className="text-xs text-slate-400">
              {monthKey === "All" ? "All time" : monthKey}
            </div>
          </div>

          <div className="stat-card">
            <div className="flex items-center gap-2 text-slate-500 text-xs">
              <TrendingUp size={14} /> This Month
            </div>
            <div className="text-xl font-bold text-primary-600">
              {formatCurrency(monthTotal)}
            </div>
            <div className="text-xs text-slate-400">{monthKey}</div>
          </div>

          <div className="stat-card">
            <div className="flex items-center gap-2 text-green-600 text-xs">
              <ArrowUpRight size={14} /> Total Diya
            </div>
            <div className="text-xl font-bold text-green-700">
              {formatCurrency(totalGiven)}
            </div>
            <div className="text-xs text-slate-400">Lent out</div>
          </div>

          <div className="stat-card">
            <div className="flex items-center gap-2 text-blue-600 text-xs">
              <ArrowDownLeft size={14} /> Wapas Mila
            </div>
            <div className="text-xl font-bold text-blue-700">
              {formatCurrency(totalReceived)}
            </div>
            <div className="text-xs text-slate-400">Recovered</div>
          </div>

          <div className="stat-card col-span-2 md:col-span-1">
            <div className="flex items-center gap-2 text-amber-600 text-xs">
              Net Lena Hai
            </div>
            <div className="text-xl font-bold text-amber-700">
              {formatCurrency(netToReceive)}
            </div>
            <div className="text-xs text-slate-400">
              Dena Hai: {formatCurrency(netToPay)}
            </div>
          </div>
        </div>

        {/* Source Split */}
        <div className="card">
          <h2 className="font-semibold text-slate-800 mb-3">Expense Source Split ({monthKey})</h2>
          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="bg-slate-50 rounded-lg p-3">
              <div className="text-xs text-slate-500">Fixed Bills</div>
              <div className="font-bold text-slate-800">{formatNumber(fixedTotal)}</div>
            </div>
            <div className="bg-slate-50 rounded-lg p-3">
              <div className="text-xs text-slate-500">Daily Kharcha</div>
              <div className="font-bold text-slate-800">{formatNumber(dailyTotal)}</div>
            </div>
            <div className="bg-slate-50 rounded-lg p-3">
              <div className="text-xs text-slate-500">Grocery</div>
              <div className="font-bold text-slate-800">{formatNumber(groceryTotal)}</div>
            </div>
          </div>
        </div>

        {/* Category Breakdown */}
        <div className="card">
          <h2 className="font-semibold text-slate-800 mb-3">
            Category Breakdown ({monthKey})
          </h2>
          {categoryBreakdown.length === 0 ? (
            <p className="text-slate-400 text-sm">No expenses this month yet.</p>
          ) : (
            <div className="space-y-2">
              {categoryBreakdown.map((c) => {
                const pct = monthTotal > 0 ? (c.total / monthTotal) * 100 : 0;
                return (
                  <div key={c.category}>
                    <div className="flex justify-between text-sm mb-0.5">
                      <span className="text-slate-700">{c.category}</span>
                      <span className="font-medium">{formatNumber(c.total)}</span>
                    </div>
                    <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-primary-500 rounded-full"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Recent Expenses */}
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold text-slate-800">Recent Entries</h2>
            <Link href="/add-expense" className="text-primary-600 text-sm font-medium">
              + Add
            </Link>
          </div>
          <div className="space-y-2">
            {(monthKey === "All" ? expenses : monthExpenses).slice(0, 8).map((e) => (
              <div
                key={e.id}
                className="flex items-center justify-between py-2 border-b border-slate-100 last:border-0"
              >
                <div>
                  <div className="text-sm font-medium text-slate-800">{e.category}</div>
                  <div className="text-xs text-slate-400">
                    {e.expense_date} · {e.type} · {e.payment_mode || "—"}
                  </div>
                </div>
                <div className="font-semibold text-slate-900">
                  {formatCurrency(Number(e.amount))}
                </div>
              </div>
            ))}
            {expenses.length === 0 && (
              <p className="text-slate-400 text-sm py-4 text-center">
                No expenses yet. Tap + to add your first entry.
              </p>
            )}
          </div>
        </div>
      </main>

      {/* Bottom Nav (mobile) */}
      <nav className="fixed bottom-0 left-0 right-0 bg-white border-t border-slate-200 px-2 py-2 flex justify-around z-40">
        <Link href="/" className="flex flex-col items-center text-primary-600 text-xs">
          <Wallet size={20} />
          <span>Home</span>
        </Link>
        <Link href="/add-expense" className="flex flex-col items-center text-slate-500 text-xs">
          <Plus size={20} />
          <span>Add</span>
        </Link>
        <Link href="/udhar" className="flex flex-col items-center text-slate-500 text-xs">
          <ArrowUpRight size={20} />
          <span>Udhar</span>
        </Link>
        <Link href="/budget" className="flex flex-col items-center text-slate-500 text-xs">
          <TrendingUp size={20} />
          <span>Budget</span>
        </Link>
        <Link href="/export" className="flex flex-col items-center text-slate-500 text-xs">
          <FileSpreadsheet size={20} />
          <span>Excel</span>
        </Link>
      </nav>
    </div>
  );
}