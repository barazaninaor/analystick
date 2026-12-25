export type N = number | null;

export interface Check { label: string; value: N; kind: string; target: string; ok: boolean | null; learn: string }
export interface Pillar { key: string; name: string; learn: string; checks: Check[]; passed: number; rated: number; score: N }
export interface Method { name: string; value: number; upside: number; learn: string }

/** One fiscal year (or the trailing twelve months). Every number may be missing. */
export type Period = { period: string; label: string; source: string; capital_light?: boolean } & {
  [K in
    | "revenue" | "gross_profit" | "operating_income" | "net_income" | "eps" | "shares" | "ebitda" | "fcf" | "cfo" | "capex"
    | "sbc" | "dividends" | "buybacks" | "acquisitions" | "rnd" | "debt" | "liquid_funds" | "net_debt" | "equity" | "goodwill"
    | "invested_capital" | "nopat" | "gross_margin" | "operating_margin" | "net_margin" | "fcf_margin" | "nopat_margin"
    | "capital_turnover" | "roic" | "roic_ex_goodwill" | "roic_rnd_adjusted" | "roe" | "dso" | "dsi" | "dpo" | "ccc"
    | "current_ratio" | "interest_coverage" | "net_debt_to_ebitda" | "cash_conversion" | "revenue_growth" | "sbc_to_sales"
    | "rnd_to_sales" | "pe" | "ps" | "pb" | "ev_ebitda" | "p_ffo" | "price" | "ffo_per_share" | "bvps" | "fcf_per_share"
    | "total_assets" | "long_term_debt"]?: N;
};

export interface DcfRow { year: number; growth: number; revenue: number; margin: number; nopat: number; reinvestment: number; fcff: number; discount_rate: number; present_value: number; implied_roic: N }
export interface DcfResult {
  rows: DcfRow[]; pv_explicit: number; terminal_pv: number; terminal_share: N; terminal_ev_to_ebit: N; terminal_reinvestment_rate: number;
  enterprise_value: number; equity_value: number; value_per_share: number; revenue_cagr: number;
}
export type Assumptions = Record<
  "growth_1" | "growth_2" | "growth_limit" | "terminal_growth" | "margin_now" | "margin_target" | "wacc" | "wacc_mature" | "ronic"
  | "sales_to_capital" | "tax_target" | "cash" | "other_assets" | "debt" | "minority" | "shares", number>;
export interface Grid { columns: number[]; rows: number[]; values: N[][] }
export interface Scenario { probability: number; value_per_share: number; revenue_cagr?: number; margin_target?: number; roe?: number; justified_pb?: number }
export type Scenarios = Record<"bear" | "base" | "bull", Scenario>;
export interface Expected { value: number; upside: number; bull_return: number; bear_return: number; reward_to_risk: N; breakeven_probability: N }
export interface Dcf {
  assumptions: Assumptions; notes: string[]; result: DcfResult; scenarios: Scenarios; expected: Expected;
  sensitivity: { wacc_growth: Grid; margin_growth: Grid };
  reverse: { implied_growth: N; implied_margin: N; base_growth: number; base_margin: number };
}
export interface Bank {
  book_per_share: number; current_pb: number; roe: number; cost_of_equity: number; growth: number; implied_roe: number;
  scenarios: Scenarios; expected: Expected;
}
export interface Peer {
  symbol: string; name: string; market_cap: N; currency: string | null; pe: N; forward_pe: N; ev_ebitda: N; ev_sales: N; pb: N;
  revenue_growth: N; operating_margin: N; roe: N;
}
export interface Estimate {
  label: string; eps: N; eps_low: N; eps_high: N; eps_growth: N; analysts: N; revenue: N; revenue_growth: N; revision_90d: N; up_30d: N; down_30d: N;
}
export interface ReturnDrivers { from: string; years: number; price: number; sales: number; margin: number; shares: number; multiple: number; pe_start: number; pe_now: number }

export interface SwotPoint { text: string; learn: string; general?: boolean }
export interface Overview {
  opportunity: {
    answer: "yes" | "maybe" | "no" | "unknown"; title: string; business: "good" | "mixed" | "weak" | null; business_score: N;
    price: "low" | "fair" | "high" | null; value: N; upside: N; modelled: boolean; wanted_price: N; limits: string[];
  };
  points: { text: string; learn: string; tone: "good" | "bad" }[];
  swot: Record<"strengths" | "weaknesses" | "opportunities" | "threats", SwotPoint[]>;
}

export interface Report {
  /** Missing only while the server still runs an older version. */
  overview?: Overview;
  symbol: string; name: string; generated_at: string; currency: string; financial: boolean; property_trust: boolean; notes: string[];
  profile: { sector: string | null; industry: string | null; country: string | null; website: string | null; employees: N; exchange: string | null; summary: string | null; officers: { name: string; title: string }[] };
  quote: { price: number; change: N; market_cap: number; enterprise_value: N; shares: number; dividend_yield: N; buyback_yield: N; beta: N; average_volume: N; next_earnings: string | null };
  verdict: { label: string; value: N; upside: N; methods: Method[]; agree_up: number; confidence: string; doubts: string[] };
  scorecard: { overall: N; pillars: Pillar[] };
  flags: { title: string; detail: string; learn: string }[];
  prices: null | {
    dates: string[]; close: number[]; sma50: N[]; sma200: N[]; total_return: number[]; benchmark: N[];
    returns: { label: string; stock: N; benchmark: N }[]; volatility: N; max_drawdown_5y: number; high_52w: number; low_52w: number;
  };
  years: Period[]; ttm: Period;
  quarters: { period: string; revenue: number; yoy: N; gross_margin: N; operating_margin: N; net_income: N; eps: N }[];
  growth: { label: string; y1: N; y3: N; y5: N; y10: N }[]; expected_growth: N;
  life_cycle: null | { stage: string; cfo: number; cfi: number; cff: number }; lynch: { name: string; why: string };
  moat: null | {
    verdict: string; years_above_wacc: number; years_measured: number; capital_light_years: number; nopat_margin: N; capital_turnover: N; lean: string | null;
    gross_margin: N; industry_gross_margin: N; operating_margin: N; industry_operating_margin: N;
  };
  incremental: { roiic: N; reinvestment_rate: N }; operating_leverage: N;
  allocation: {
    years: number; from: string; to: string; cfo: N; capex: N; rnd: N; acquisitions: N; dividends: N; buybacks: N; issuance: N; sbc: N;
    debt_change: N; share_change: N; payout_of_fcf: N; buybacks_to_sbc: N;
  };
  one_dollar: null | { from: string; retained: number; value_created: number; ratio: N };
  return_drivers: ReturnDrivers[];
  cost_of_capital: {
    risk_free: number; risk_free_date: string; erp: number; erp_country: string; industry: string; unlevered_beta: number; beta: number; observed_beta: N;
    debt_to_equity: number; cost_of_equity: number; interest_coverage: N; rating: string; rating_assumed: boolean; credit_spread: number; cost_of_debt: number;
    tax: number; after_tax_cost_of_debt: number; weight_equity: number; weight_debt: number; wacc: number; mature_wacc: number; industry_wacc: N;
  };
  dcf: Dcf | null; bank: Bank | null;
  anchors: { graham_number: N; eps_three_year: N; book_per_share: N; steady_state_value: N; future_growth_share: N; steady_state_pe: number; peg: N; peg_growth: N };
  greenblatt: null | { earnings_yield: N; return_on_capital: N; tangible_capital: N };
  multiples: {
    company: Record<string, N>; peers: Peer[]; medians: Record<string, N>; own_history: Record<string, N>;
    implied: { key: string; name: string; peer_median: number; company: number; value: number; upside: number }[];
    primary: string; primary_name: string; primary_why: string; primary_vs_peers: N;
  };
  graham: Check[];
  analysts: {
    next_12m: N; next_year: N; eps_next_5y: N; estimates: Estimate[]; surprises: { quarter: string | null; actual: N; estimate: N; surprise: N }[];
    recommendations: null | Record<"strongBuy" | "buy" | "hold" | "sell" | "strongSell", N>;
    target: { mean: N; low: N; high: N; count: N; upside: N };
  };
  ownership: {
    insider_percent: N; institution_percent: N; short_float: N; short_ratio: N; bought_6m: number; sold_6m: number; buys_6m: number; sells_6m: number;
    transactions: { name: string; role: string | null; date: string; kind: string; shares: N; value: number }[];
    institutions: { name: string; percent: N; change: N }[];
  };
  news: { title: string; publisher: string | null; link: string; date: string | null }[];
  links: { name: string; url: string }[];
}

export interface Risk { cagr: number; volatility: number; worst_fall: number }
export interface PortfolioStats extends Risk {
  worst_year: N; sharpe: N; yield: number; average_correlation: N; with_market: N; risk_removed: N; income_growth: N; cagr_income_spent: number;
}
export interface Holding extends Risk { symbol: string; name: string; what: string; weight: number; stock: boolean; yield: number }
export interface Portfolio {
  id: string; group: string; kind: "funds" | "stocks"; name: string; idea: string; watch: string; from: string; to: string; years: number;
  stats: PortfolioStats; market: Risk & { worst_year: N; sharpe: N }; holdings: Holding[]; correlation: N[][];
  growth: { month: string; portfolio: number; market: number }[];
}
export interface PortfolioReport { month: string; groups: { id: string; title: string; intro: string }[]; portfolios: Portfolio[] }
export interface Comparison {
  symbols: string[]; basis: "monthly" | "daily"; from: string; to: string; count: number; window: number; correlation: N[][]; average: N;
  assets: (Risk & { symbol: string })[]; missing: string[];
  rolling: { a: string; b: string; points: { date: string; value: number }[] };
}
