import assert from "node:assert/strict";
import { test } from "node:test";
import { titleCase } from "../src/titles.ts";

test("headings are in title case", () => {
  for (const [from, to] of [
    ["Understand any stock", "Understand any Stock"], ["Is it a good business?", "Is it a Good Business?"],
    ["the business", "The Business"], ["DCF: discounted cash flow", "DCF: Discounted Cash Flow"], ["Return on invested capital (ROIC)", "Return on Invested Capital (ROIC)"],
    ["Free cash flow in the model (USD)", "Free Cash Flow in the Model (USD)"], ["52-week range", "52-Week Range"], ["Fisher's fifteen points", "Fisher's Fifteen Points"],
    ["Largest fall in 5 years", "Largest Fall in 5 Years"], ["iShares and S&P 500", "iShares and S&P 500"], ["Mr. Market", "Mr. Market"], ["Second-level thinking", "Second-Level Thinking"], ["BTC-USD", "BTC-USD"], ["Return-on-equity model", "Return-on-Equity Model"], ["Base case (50%)", "Base Case (50%)"],
  ]) assert.equal(titleCase(from), to);
});
