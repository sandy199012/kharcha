"use client";

import { useState, useEffect } from "react";
import { createClient } from "@/lib/supabase/client";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  EXPENSE_CATEGORIES,
  PAYMENT_MODES,
  getMonthKey,
} from "@/lib/utils";
import { ArrowLeft } from "lucide-react";

export default function AddExpensePage() {
  const [userId, setUserId] = useState<string | null>(null);
  const [type, setType] = useState<"fixed" | "daily" | "grocery">("fixed");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [category, setCategory] = useState(EXPENSE_CATEGORIES[0]);
  const [description, setDescription] = useState("");
  const [paymentMode, setPaymentMode] = useState("UPI");
  const [amount, setAmount] = useState("");
  const [notes, setNotes] = useState("");
  // Grocery extras
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState("kg");
  const [loading, setLoading] = useState(false);
  const [msg, setMsg] = useState("");
  const router = useRouter();
  const supabase = createClient();

  useEffect(() => {
    supabase.auth.getUser().then(({ data: { user } }) => {
      if (!user) router.push("/login");
      else setUserId(user.id);
    });
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!userId || !amount) return;
    setLoading(true);
    setMsg("");

    const payload: any = {
      user_id: userId,
      expense_date: date,
      month_key: getMonthKey(date),
      type,
      category: type === "grocery" ? "Groceries & Food" : category,
      description: description || null,
      payment_mode: paymentMode,
      amount: parseFloat(amount),
      notes: notes || null,
    };

    if (type === "grocery") {
      payload.quantity = quantity ? parseFloat(quantity) : null;
      payload.unit = unit;
      if (quantity && amount) {
        payload.rate_per_unit = parseFloat(amount) / parseFloat(quantity);
      }
    }

    const { error } = await supabase.from("expenses").insert(payload);
    setLoading(false);

    if (error) {
      setMsg(error.message);
    } else {
      setMsg("Saved successfully!");
      setAmount("");
      setDescription("");
      setNotes("");
      setQuantity("");
      setTimeout(() => router.push("/"), 800);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-10">
      <header className="bg-primary-700 text-white px-4 py-3 flex items-center gap-3">
        <Link href="/" className="p-1">
          <ArrowLeft size={22} />
        </Link>
        <h1 className="text-lg font-bold">Add Expense</h1>
      </header>

      <form onSubmit={handleSubmit} className="max-w-lg mx-auto p-4 space-y-4">
        {/* Type selector */}
        <div className="flex gap-2">
          {(["fixed", "daily", "grocery"] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setType(t)}
              className={`flex-1 py-2.5 rounded-lg text-sm font-medium capitalize ${
                type === t
                  ? "bg-primary-600 text-white"
                  : "bg-white border border-slate-200 text-slate-600"
              }`}
            >
              {t === "fixed" ? "Fixed / Bill" : t === "daily" ? "Daily Kharcha" : "Grocery"}
            </button>
          ))}
        </div>

        <div>
          <label className="label">Date</label>
          <input
            type="date"
            className="input"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            required
          />
        </div>

        {type !== "grocery" && (
          <div>
            <label className="label">Category</label>
            <select
              className="input"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              {EXPENSE_CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        )}

        <div>
          <label className="label">
            {type === "grocery" ? "Item / Description" : "Description"}
          </label>
          <input
            className="input"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder={
              type === "grocery"
                ? "e.g. Atta, Aloo, Mustard Oil"
                : "e.g. Monthly rent, Petrol full"
            }
          />
        </div>

        {type === "grocery" && (
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Quantity</label>
              <input
                type="number"
                step="0.01"
                className="input"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                placeholder="5"
              />
            </div>
            <div>
              <label className="label">Unit</label>
              <select
                className="input"
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
              >
                <option value="kg">kg</option>
                <option value="Liter">Liter</option>
                <option value="Packet">Packet</option>
                <option value="Piece">Piece</option>
                <option value="Dozen">Dozen</option>
                <option value="gram">gram</option>
              </select>
            </div>
          </div>
        )}

        <div>
          <label className="label">Amount (₹)</label>
          <input
            type="number"
            step="0.01"
            className="input"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            required
            placeholder="0"
          />
        </div>

        <div>
          <label className="label">Payment Mode</label>
          <select
            className="input"
            value={paymentMode}
            onChange={(e) => setPaymentMode(e.target.value)}
          >
            {PAYMENT_MODES.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="label">Notes (optional)</label>
          <input
            className="input"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Any extra note"
          />
        </div>

        {msg && (
          <p className={`text-sm ${msg.includes("Saved") ? "text-green-600" : "text-red-600"}`}>
            {msg}
          </p>
        )}

        <button type="submit" className="btn-primary w-full" disabled={loading}>
          {loading ? "Saving..." : "Save Expense"}
        </button>
      </form>
    </div>
  );
}