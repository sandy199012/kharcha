import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { format, parseISO } from "date-fns";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatCurrency(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount || 0);
}

export function formatNumber(amount: number): string {
  return new Intl.NumberFormat("en-IN").format(amount || 0);
}

export function getMonthKey(date: Date | string): string {
  const d = typeof date === "string" ? parseISO(date) : date;
  return format(d, "MMM-yyyy"); // e.g. Dec-2026
}

export function getCurrentMonthKey(): string {
  return getMonthKey(new Date());
}

export const EXPENSE_CATEGORIES = [
  "Room Rent",
  "WiFi Bill",
  "Electricity Bill",
  "Petrol Bill",
  "Baby School Fees",
  "Tuition Fees",
  "Personal Kharcha",
  "Groceries & Food",
  "Mobile & Recharge",
  "Medical & Health",
  "Other Expenses",
  "Loan EMI",
  "Baby School Function",
  "Flat Mentainace",
  "Society Maintenance",
  "Laundry / Ironing",
];

export const PAYMENT_MODES = [
  "UPI",
  "Cash",
  "Credit Card",
  "Debit Card",
  "Bank Transfer",
  "Wallet",
];

export const UDHAR_TYPES = ["Diya", "Wapas Mila", "Liya", "Wapas Diya"] as const;