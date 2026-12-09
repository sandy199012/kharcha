"use client";

import { useEffect, useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  formatCurrency,
  formatNumber,
  getCurrentMonthKey,
  EXPENSE_CATEGORIES,
} from "@/lib/utils";
import { ArrowLeft, Save } from "lucide-react";

interface CatBudget {
  category: string;
  budget_limit: number;
  actual: number;
}

export default function BudgetPage() {
  const [userId, setUserId] = useState<string | null>(null);
  const [monthKey, setMonthKey] = useState(getCurrentMonthKey());
  const [salary, setSalary] = useState(40000);
  const [budgetLimit, setBudgetLimit] = useState(25000);
  const [catBudgets, setCatBudgets] = useState<CatBudget[]>([]);
  const [months, setMonths] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const router = useRouter();
  const supabase = createClient();

  useEffect(() => {
    supabase.auth.getUser().then(async ({ data: { user } }) => {
      if (!user) {
        router.push("/login");
        return;
      }
      setUserId(user.id);
      await load(user.id, monthKey);
    });
  }, []);

  const load = async (uid: string, mk: string) => {
    setLoading(true);

    // Get all months from expenses
    const { data: allExp } = await supabase
      .from("expenses")
      .select("month_key, category, amount")
      .eq("user_id", uid);

    const exp = allExp || [];
    const uniqueMonths = Array.from(new Set(exp.map((e) => e.month_key))).sort().reverse();
    if (!uniqueMonths.includes(getCurrentMonthKey())) {
      uniqueMonths.unshift(getCurrentMonthKey());
    }
    setMonths(uniqueMonths);

    // Monthly budget
    const { data: mb } = await supabase
      .from("monthly_budgets")
      .select("*")
      .eq("user_id", uid)
      .eq("month_key", mk)
      .maybeSingle();

    if (mb) {
      setSalary(Number(mb.salary));
      setBudgetLimit(Number(mb.budget_limit));
    } else {
      // defaults from profile
      const { data: profile } = await supabase
        .from("profiles")
        .select("monthly_salary, default_budget_limit")
        .eq("id", uid)
        .maybeSingle();
      if (profile) {
        setSalary(Number(profile.monthly_salary) || 40000);
        setBudgetLimit(Number(profile.default_budget_limit) || 25000);
      }
    }

    // Category budgets
    const { data: cbs } = await supabase
      .from("category_budgets")
      .select("*")
      .eq("user_id", uid)
      .eq("month_key", mk);

    const catMap = new Map<string, number>();
    (cbs || []).forEach((c) => catMap.set(c.category, Number(c.budget_limit)));

    // Actual spend for this month
    const monthExp = exp.filter((e) => e.month_key === mk);
    const actualMap = new Map<string, number>();
    monthExp.forEach((e) => {
      actualMap.set(e.category, (actualMap.get(e.category) || 0) + Number(e.amount));
    });

    const cats: CatBudget[] = EXPENSE_CATEGORIES.map((cat) => ({
      category: cat,
      budget_limit: catMap.get(cat) ?? getDefaultLimit(cat),
      actual: actualMap.get(cat) || 0,
    }));

    setCatBudgets(cats);
    setLoading(false);
  };

  function getDefaultLimit(cat: string): number {
    const defaults: Record<string, number> = {
      "Room Rent": 6000,
      "WiFi Bill": 500,
      "Electricity Bill": 1500,
      "Petrol Bill": 1500,
      "Baby School Fees": 1800,
      "Tuition Fees": 1000,
      "Personal Kharcha": 1000,
      "Groceries & Food": 5600,
      "Mobile & Recharge": 500,
      "Medical & Health": 500,
      "Other Expenses": 0,
      "Loan EMI": 0,
      "Baby School Function": 500,
      "Flat Mentainace": 500,
      "Society Maintenance": 300,
      "Laundry / Ironing": 500,
    };
    return defaults[cat] ?? 0;
  }

  const handleMonthChange = async (mk: string) => {
    setMonthKey(mk);
    if (userId) await load(userId, mk);
  };

  const updateCatLimit = (category: string, value: number) => {
    setCatBudgets((prev) =>
      prev.map((c) => (c.category === category ? { ...c, budget_limit: value } : c))
    );
  };

  const totalCatBudget = catBudgets.reduce((s, c) => s + c.budget_limit, 0);
  const totalActual = catBudgets.reduce((s, c) => s + c.actual, 0);
  const remaining = budgetLimit - totalActual;
  const projectedSavings = salary - totalActual;

  const handleSave = async () => {
    if (!userId) return;
    setSaving(true);
    setMsg("");

    // Upsert monthly budget
    await supabase.from("monthly_budgets").upsert(
      {
        user_id: userId,
        month_key: monthKey,
        salary,
        budget_limit: budgetLimit,
      },
      { onConflict: "user_id,month_key" }
    );

    // Upsert category budgets
    for (const c of catBudgets) {
      await supabase.from("category_budgets").upsert(
        {
          user_id: userId,
          month_key: monthKey,
          category: c.category,
          budget_limit: c.budget_limit,
        },
        { onConflict: "user_id,month_key,category" }
      );
    }

    setSaving(false);
    setMsg("Budget saved!");
    setTimeout(() => setMsg(""), 2000);
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-500">
        Loading budget...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 pb-20">
      <header className="bg-primary-700 text-white px-4 py-3 flex items-center justify-between sticky top-0 z-30">
        <div className="flex items-center gap-3">
          <Link href="/">
            <ArrowLeft size={22} />
          </Link>
          <h1 className="text-lg font-bold">Monthly Budget</h1>
        </div>
        <select
          value={monthKey}
          onChange={(e) => handleMonthChange(e.target.value)}
          className="bg-primary-600 text-white text-sm rounded-lg px-2 py-1.5 border-0"
        >
          {months.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      </header>

      <main className="max-w-lg mx-auto p-4 space-y-4">
        {/* Summary cards */}
        <div className="grid grid-cols-2 gap-3">
          <div className="stat-card">
            <div className="text-xs text-slate-500">Monthly Salary</div>
            <input
              type="number"
              className="w-full text-lg font-bold text-slate-900 bg-transparent border-b border-slate-200 focus:outline-none focus:border-primary-500"
              value={salary}
              onChange={(e) => setSalary(Number(e.target.value))}
            />
          </div>
          <div className="stat-card">
            <div className="text-xs text-slate-500">Budget Limit</div>
            <input
              type="number"
              className="w-full text-lg font-bold text-slate-900 bg-transparent border-b border-slate-200 focus:outline-none focus:border-primary-500"
              value={budgetLimit}
              onChange={(e) => setBudgetLimit(Number(e.target.value))}
            />
          </div>
          <div className="stat-card">
            <div className="text-xs text-slate-500">Actual Spent</div>
            <div className="text-lg font-bold text-primary-600">
              {formatCurrency(totalActual)}
            </div>
          </div>
          <div className="stat-card">
            <div className="text-xs text-slate-500">Remaining</div>
            <div
              className={`text-lg font-bold ${
                remaining >= 0 ? "text-green-600" : "text-red-600"
              }`}
            >
              {formatCurrency(remaining)}
            </div>
          </div>
        </div>

        <div className="card flex justify-between items-center">
          <div>
            <div className="text-xs text-slate-500">Projected Savings</div>
            <div className="text-xl font-bold text-slate-800">
              {formatCurrency(projectedSavings)}
            </div>
          </div>
          <div
            className={`px-3 py-1 rounded-full text-sm font-medium ${
              totalActual <= budgetLimit
                ? "bg-green-100 text-green-700"
                : "bg-red-100 text-red-700"
            }`}
          >
            {totalActual <= budgetLimit ? "Under Limit" : "Over Limit"}
          </div>
        </div>

        {/* Category budgets */}
        <div className="card">
          <h2 className="font-semibold text-slate-800 mb-3">
            Category Budgets ({monthKey})
          </h2>
          <div className="space-y-3">
            {catBudgets.map((c) => {
              const pct = c.budget_limit > 0 ? (c.actual / c.budget_limit) * 100 : 0;
              const over = c.actual > c.budget_limit && c.budget_limit > 0;
              return (
                <div key={c.category}>
                  <div className="flex justify-between items-center text-sm mb-1">
                    <span className="text-slate-700 font-medium truncate max-w-[45%]">
                      {c.category}
                    </span>
                    <div className="flex items-center gap-2">
                      <span className="text-slate-500 text-xs">
                        {formatNumber(c.actual)} /
                      </span>
                      <input
                        type="number"
                        className="w-20 text-right text-sm border border-slate-200 rounded px-1.5 py-0.5 focus:outline-none focus:border-primary-500"
                        value={c.budget_limit}
                        onChange={(e) =>
                          updateCatLimit(c.category, Number(e.target.value))
                        }
                      />
                    </div>
                  </div>
                  <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        over ? "bg-red-500" : "bg-primary-500"
                      }`}
                      style={{ width: `${Math.min(pct, 100)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
          <div className="mt-3 pt-3 border-t border-slate-100 flex justify-between text-sm font-medium">
            <span>Total Category Budget</span>
            <span>{formatCurrency(totalCatBudget)}</span>
          </div>
        </div>

        {msg && <p className="text-green-600 text-sm text-center">{msg}</p>}

        <button
          onClick={handleSave}
          disabled={saving}
          className="btn-primary w-full flex items-center justify-center gap-2"
        >
          <Save size={18} />
          {saving ? "Saving..." : "Save Budget"}
        </button>
      </main>
    </div>
  );
}