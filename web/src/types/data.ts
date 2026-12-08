// Shapes of the JSON written by scraper/build_site_data.py. Keep in sync with docs/data-schema.md.
// Any number may be null: many funds lack returns, net assets, NAV or portfolio data.

export type Num = number | null;

export interface Meta {
  updated_at: string | null;
  data_date: string | null;
  fund_count: number;
  funds_with_nav: number;
  source: string;
  source_url: string;
}

/** funds.json is columnar to keep it small: {columns, rows}. */
export interface FundsTable {
  columns: string[];
  rows: (string | number | boolean | null)[][];
}

export interface FundRow {
  fund_id: string;
  short_code: string | null;
  name_th: string | null;
  amc_name_en: string | null;
  aimc_category_name_th: string | null;
  aimc_broad_category_name_th: string | null;
  risk_level: Num;
  tax_type: string | null;
  dividend_policy: string | null;
  fee_front_end: Num;
  fee_back_end: Num;
  fee_management: Num;
  fee_total_expense: Num;
  return_1m: Num;
  return_3m: Num;
  return_6m: Num;
  return_1y: Num;
  return_3y: Num;
  return_5y: Num;
  return_10y: Num;
  std_1y: Num;
  std_3y: Num;
  std_5y: Num;
  sharpe_1y: Num;
  sharpe_3y: Num;
  max_drawdown_1y: Num;
  /** THB */
  net_assets: Num;
  nav_date: string | null;
  nav: Num;
  rsi14: Num;
  above_ema200_streak: Num;
  macd_hist_streak: Num;
  has_nav: boolean;
}

export interface Filters {
  broad_categories: string[];
  categories: string[];
  amcs: string[];
  risk_levels: number[];
  tax_types: string[];
}

export interface Section {
  date: string | null;
  /** [name, percent] */
  items: [string, number][];
}

export type Period = "1w" | "1m" | "3m" | "6m" | "1y" | "3y" | "5y" | "10y";

export interface FundDetail {
  fund_id: string;
  short_code: string | null;
  name_th: string | null;
  name_en: string | null;
  amc_name_en: string | null;
  aimc_category_id: string | null;
  aimc_category_name_th: string | null;
  aimc_category_name_en: string | null;
  aimc_broad_category_name_th: string | null;
  risk_level: Num;
  risk_spectrum: string | null;
  tax_type: string | null;
  tax_saving_fund: string | null;
  dividend_policy: string | null;
  minimum_initial: Num;
  minimum_subsequent: Num;
  fee_front_end: Num;
  fee_back_end: Num;
  fee_management: Num;
  fee_total_expense: Num;
  fee_switch_in: Num;
  fee_switch_out: Num;
  maximum_front_end_fee: Num;
  maximum_back_end_fee: Num;
  maximum_management_fee: Num;
  inception_date: string | null;
  fund_fact_sheet: string | null;
  investment_strategy: string | null;
  fund_short_desc: string | null;
  main_feeder_fund: string | null;
  net_assets: Num;
  nav_date: string | null;
  performance: Record<Period, { fund: Num; category_avg: Num }>;
  risk: Record<"1y" | "3y" | "5y" | "10y", { std: Num; sharpe: Num; max_drawdown: Num }>;
  returns_year: { year: number; fund: Num; category_avg: Num }[];
  portfolio: {
    asset: Section | null;
    sector: Section | null;
    region: Section | null;
    market: Section | null;
    top_holdings: Section | null;
  };
  has_nav: boolean;
  snapshot: {
    nav: Num;
    nav_last_date: string;
    rsi14: Num;
    above_ema200_streak: number;
    macd_hist_streak: number;
  } | null;
}

export const INDICATOR_KEYS = [
  "EMA20", "EMA50", "EMA90", "EMA200",
  "Bollinger_Upper", "Bollinger_Mid", "Bollinger_Lower",
  "MACD", "MACD_Signal", "MACD_Histogram",
  "RSI14", "RSI_Signal", "%K", "%D",
] as const;
export type IndicatorKey = (typeof INDICATOR_KEYS)[number];

/** nav/{fund_id}.json. Dates are delta-encoded: t0 + cumulative dt (days). */
export interface NavFile {
  fund_id: string;
  t0: string;
  dt: number[];
  v: Num[];
  /** index into v where the indicator arrays start */
  ind_from: number;
  ind: Record<IndicatorKey, Num[]>;
}
