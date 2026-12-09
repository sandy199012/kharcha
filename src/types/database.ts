export type ExpenseType = "fixed" | "daily" | "grocery";

export type UdharType = "Diya" | "Wapas Mila" | "Liya" | "Wapas Diya";

export interface Profile {
  id: string;
  full_name: string | null;
  email: string | null;
  monthly_salary: number;
  default_budget_limit: number;
  currency: string;
}

export interface Expense {
  id: string;
  user_id: string;
  expense_date: string;
  month_key: string;
  type: ExpenseType;
  category: string;
  description: string | null;
  payment_mode: string | null;
  amount: number;
  grocery_item_id?: number | null;
  quantity?: number | null;
  unit?: string | null;
  rate_per_unit?: number | null;
  notes?: string | null;
  created_at?: string;
}

export interface UdharPerson {
  id: string;
  user_id: string;
  name: string;
}

export interface UdharTransaction {
  id: string;
  user_id: string;
  person_id: string;
  transaction_date: string;
  type: UdharType;
  amount: number;
  payment_mode: string | null;
  expected_return_date: string | null;
  notes: string | null;
  person?: UdharPerson;
}

export interface MonthlyBudget {
  id: string;
  user_id: string;
  month_key: string;
  salary: number;
  budget_limit: number;
}

export interface CategoryBudget {
  id: string;
  user_id: string;
  month_key: string;
  category: string;
  budget_limit: number;
}

export interface DashboardSummary {
  totalAllTime: number;
  selectedMonthTotal: number;
  totalGiven: number;
  totalReceived: number;
  netToReceive: number;
  netToPay: number;
  categoryBreakdown: { category: string; total: number; count: number }[];
  sourceSplit: { source: string; total: number; count: number }[];
  monthlySummary: { month_key: string; total: number; count: number }[];
}