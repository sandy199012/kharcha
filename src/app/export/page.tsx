"use client";

import { useEffect, useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Download, FileSpreadsheet } from "lucide-react";
import * as XLSX from "xlsx";
import { formatCurrency, getCurrentMonthKey } from "@/lib/utils";

export default function ExportPage() {
  const [loading, setLoading] = useState(false);
  const [userId, setUserId] = useState<string | null>(null);
  const router = useRouter();
  const supabase = createClient();

  useEffect(() => {
    supabase.auth.getUser().then(({ data: { user } }) => {
      if (!user) router.push("/login");
      else setUserId(user.id);
    });
  }, []);

  const generateExcel = async () => {
    if (!userId) return;
    setLoading(true);

    try {
      const { data: expenses } = await supabase
        .from("expenses")
        .select("*")
        .eq("user_id", userId)
        .order("expense_date", { ascending: false });

      const { data: udhar } = await supabase
        .from("udhar_transactions")
        .select("*, person:udhar_persons(name)")
        .eq("user_id", userId);

      const exp = expenses || [];
      const ud = udhar || [];

      // ===== Dashboard sheet data =====
      const allTimeTotal = exp.reduce((s, e) => s + Number(e.amount), 0);
      const currentMonth = getCurrentMonthKey();
      const monthExp = exp.filter((e) => e.month_key === currentMonth);
      const monthTotal = monthExp.reduce((s, e) => s + Number(e.amount), 0);

      const totalDiya = ud.filter((t) => t.type === "Diya").reduce((s, t) => s + Number(t.amount), 0);
      const totalMila = ud.filter((t) => t.type === "Wapas Mila").reduce((s, t) => s + Number(t.amount), 0);
      const netLena = totalDiya - totalMila;

      // Category breakdown
      const catMap = new Map<string, number>();
      monthExp.forEach((e) => {
        catMap.set(e.category, (catMap.get(e.category) || 0) + Number(e.amount));
      });

      // Build workbook
      const wb = XLSX.utils.book_new();

      // --- Dashboard ---
      const dashData = [
        ["Personal Expense & Len-Den (Udhar) Dashboard"],
        ["Generated from Kharcha App"],
        [],
        ["TOTAL EXPENSES (ALL TIME)", allTimeTotal],
        ["SELECTED MONTH EXPENSES", monthTotal, currentMonth],
        ["TOTAL GIVEN (DIYA)", totalDiya],
        ["TOTAL RECEIVED (WAPAS MILA)", totalMila],
        ["NET TO RECEIVE (LENA HAI)", netLena],
        [],
        ["Category-wise Expense Breakdown (" + currentMonth + ")"],
        ["Category", "Total Spent (₹)"],
        ...Array.from(catMap.entries()).map(([c, t]) => [c, t]),
      ];
      const wsDash = XLSX.utils.aoa_to_sheet(dashData);
      XLSX.utils.book_append_sheet(wb, wsDash, "Dashboard");

      // --- Expense Log (fixed) ---
      const fixed = exp.filter((e) => e.type === "fixed");
      const fixedRows = [
        ["Date", "Month", "Category", "Description", "Payment Mode", "Amount (₹)"],
        ...fixed.map((e) => [
          e.expense_date,
          e.month_key,
          e.category,
          e.description || "",
          e.payment_mode || "",
          Number(e.amount),
        ]),
      ];
      XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(fixedRows), "Expense Log");

      // --- Daily Kharcha ---
      const daily = exp.filter((e) => e.type === "daily");
      const dailyRows = [
        ["Date", "Month", "Category", "Description", "Payment Mode", "Amount (₹)"],
        ...daily.map((e) => [
          e.expense_date,
          e.month_key,
          e.category,
          e.description || "",
          e.payment_mode || "",
          Number(e.amount),
        ]),
      ];
      XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(dailyRows), "Daily Kharcha");

      // --- Grocery ---
      const grocery = exp.filter((e) => e.type === "grocery");
      const groceryRows = [
        ["Date", "Month", "Item / Description", "Quantity", "Unit", "Amount (₹)", "Notes"],
        ...grocery.map((e) => [
          e.expense_date,
          e.month_key,
          e.description || "",
          e.quantity || "",
          e.unit || "",
          Number(e.amount),
          e.notes || "",
        ]),
      ];
      XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(groceryRows), "Grocery List");

      // --- Len-Den ---
      const udharRows = [
        ["Date", "Person", "Type", "Amount (₹)", "Payment Mode", "Notes"],
        ...ud.map((t) => [
          t.transaction_date,
          t.person?.name || "",
          t.type,
          Number(t.amount),
          t.payment_mode || "",
          t.notes || "",
        ]),
      ];
      XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(udharRows), "Len-Den");

      // Download
      XLSX.writeFile(wb, `Kharcha_Report_${currentMonth}.xlsx`);
    } catch (err) {
      console.error(err);
      alert("Export failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="bg-primary-700 text-white px-4 py-3 flex items-center gap-3">
        <Link href="/">
          <ArrowLeft size={22} />
        </Link>
        <h1 className="text-lg font-bold">Excel Report</h1>
      </header>

      <main className="max-w-lg mx-auto p-6 text-center space-y-6">
        <div className="card py-10">
          <FileSpreadsheet size={48} className="mx-auto text-primary-600 mb-4" />
          <h2 className="text-xl font-bold text-slate-800 mb-2">
            Download Full Report
          </h2>
          <p className="text-slate-500 text-sm mb-6">
            Excel file with Dashboard, Expense Log, Daily Kharcha, Grocery List
            and Len-Den sheets — same structure as your original file.
          </p>
          <button
            onClick={generateExcel}
            disabled={loading}
            className="btn-primary inline-flex items-center gap-2"
          >
            <Download size={18} />
            {loading ? "Generating..." : "Download Excel"}
          </button>
        </div>
      </main>
    </div>
  );
}