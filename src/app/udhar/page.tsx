"use client";

import { useEffect, useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { formatCurrency, UDHAR_TYPES } from "@/lib/utils";
import { ArrowLeft, Plus } from "lucide-react";
import type { UdharTransaction, UdharPerson } from "@/types/database";

export default function UdharPage() {
  const [userId, setUserId] = useState<string | null>(null);
  const [txns, setTxns] = useState<any[]>([]);
  const [persons, setPersons] = useState<UdharPerson[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [loading, setLoading] = useState(false);

  // form
  const [personName, setPersonName] = useState("");
  const [type, setType] = useState<(typeof UDHAR_TYPES)[number]>("Diya");
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [paymentMode, setPaymentMode] = useState("UPI");
  const [notes, setNotes] = useState("");

  const router = useRouter();
  const supabase = createClient();

  useEffect(() => {
    supabase.auth.getUser().then(async ({ data: { user } }) => {
      if (!user) {
        router.push("/login");
        return;
      }
      setUserId(user.id);
      await load(user.id);
    });
  }, []);

  const load = async (uid: string) => {
    const { data: p } = await supabase
      .from("udhar_persons")
      .select("*")
      .eq("user_id", uid);
    setPersons(p || []);

    const { data: t } = await supabase
      .from("udhar_transactions")
      .select("*, person:udhar_persons(name)")
      .eq("user_id", uid)
      .order("transaction_date", { ascending: false });
    setTxns(t || []);
  };

  // Summary by person
  const personSummary = new Map<
    string,
    { name: string; diya: number; mila: number; liya: number; diyaWapas: number }
  >();

  txns.forEach((t) => {
    const name = t.person?.name || "Unknown";
    const cur = personSummary.get(name) || {
      name,
      diya: 0,
      mila: 0,
      liya: 0,
      diyaWapas: 0,
    };
    if (t.type === "Diya") cur.diya += Number(t.amount);
    if (t.type === "Wapas Mila") cur.mila += Number(t.amount);
    if (t.type === "Liya") cur.liya += Number(t.amount);
    if (t.type === "Wapas Diya") cur.diyaWapas += Number(t.amount);
    personSummary.set(name, cur);
  });

  const summaries = Array.from(personSummary.values()).map((p) => ({
    ...p,
    net: p.diya - p.mila - (p.liya - p.diyaWapas),
  }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!userId || !personName || !amount) return;
    setLoading(true);

    // Find or create person
    let personId = persons.find(
      (p) => p.name.toLowerCase() === personName.trim().toLowerCase()
    )?.id;

    if (!personId) {
      const { data: newP, error } = await supabase
        .from("udhar_persons")
        .insert({ user_id: userId, name: personName.trim() })
        .select()
        .single();
      if (error) {
        alert(error.message);
        setLoading(false);
        return;
      }
      personId = newP.id;
    }

    const { error } = await supabase.from("udhar_transactions").insert({
      user_id: userId,
      person_id: personId,
      transaction_date: date,
      type,
      amount: parseFloat(amount),
      payment_mode: paymentMode,
      notes: notes || null,
    });

    setLoading(false);
    if (error) alert(error.message);
    else {
      setShowForm(false);
      setPersonName("");
      setAmount("");
      setNotes("");
      await load(userId);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-20">
      <header className="bg-primary-700 text-white px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Link href="/">
            <ArrowLeft size={22} />
          </Link>
          <h1 className="text-lg font-bold">Udhar / Len-Den</h1>
        </div>
        <button
          onClick={() => setShowForm(!showForm)}
          className="bg-white/20 p-2 rounded-lg"
        >
          <Plus size={20} />
        </button>
      </header>

      <main className="max-w-lg mx-auto p-4 space-y-4">
        {showForm && (
          <form onSubmit={handleSubmit} className="card space-y-3">
            <h2 className="font-semibold">New Transaction</h2>
            <div>
              <label className="label">Person Name</label>
              <input
                className="input"
                value={personName}
                onChange={(e) => setPersonName(e.target.value)}
                list="persons"
                required
                placeholder="Navneet, Rahul..."
              />
              <datalist id="persons">
                {persons.map((p) => (
                  <option key={p.id} value={p.name} />
                ))}
              </datalist>
            </div>
            <div>
              <label className="label">Type</label>
              <select
                className="input"
                value={type}
                onChange={(e) => setType(e.target.value as any)}
              >
                {UDHAR_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="label">Amount (₹)</label>
              <input
                type="number"
                className="input"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="label">Date</label>
              <input
                type="date"
                className="input"
                value={date}
                onChange={(e) => setDate(e.target.value)}
              />
            </div>
            <div>
              <label className="label">Notes</label>
              <input
                className="input"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
            <button type="submit" className="btn-primary w-full" disabled={loading}>
              {loading ? "Saving..." : "Save"}
            </button>
          </form>
        )}

        {/* Person Summary */}
        <div className="card">
          <h2 className="font-semibold mb-3">Pending Summary</h2>
          {summaries.length === 0 ? (
            <p className="text-slate-400 text-sm">No udhar entries yet.</p>
          ) : (
            <div className="space-y-3">
              {summaries.map((p) => (
                <div
                  key={p.name}
                  className="flex justify-between items-center border-b border-slate-100 pb-2"
                >
                  <div>
                    <div className="font-medium">{p.name}</div>
                    <div className="text-xs text-slate-400">
                      Diya {formatCurrency(p.diya)} · Mila {formatCurrency(p.mila)}
                    </div>
                  </div>
                  <div
                    className={`font-bold ${
                      p.net > 0 ? "text-green-600" : p.net < 0 ? "text-red-600" : "text-slate-500"
                    }`}
                  >
                    {p.net > 0
                      ? `Lena ${formatCurrency(p.net)}`
                      : p.net < 0
                      ? `Dena ${formatCurrency(Math.abs(p.net))}`
                      : "Settled"}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent txns */}
        <div className="card">
          <h2 className="font-semibold mb-3">Recent Transactions</h2>
          <div className="space-y-2">
            {txns.slice(0, 15).map((t) => (
              <div
                key={t.id}
                className="flex justify-between py-2 border-b border-slate-50 text-sm"
              >
                <div>
                  <div className="font-medium">{t.person?.name}</div>
                  <div className="text-xs text-slate-400">
                    {t.transaction_date} · {t.type}
                  </div>
                </div>
                <div className="font-semibold">{formatCurrency(Number(t.amount))}</div>
              </div>
            ))}
          </div>
        </div>
      </main>
    </div>
  );
}