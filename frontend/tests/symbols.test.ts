import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { rank, resolve, suggest, type Match, symbolList } from "../src/symbols.ts";

const rows: [string, string, string][] = JSON.parse(readFileSync(new URL("../public/symbols.json", import.meta.url), "utf8"));
const list: Match[] = rows.map(([symbol, name, exchange]) => ({ symbol, name, exchange }));
const symbols = (text: string) => suggest(list, text).map((m) => m.symbol);

test("every suggestion starts with the letters, in the symbol or in a word", () => {
  for (const text of "abcdefghijklmnopqrstuvwxyz".split("").concat("ap", "te", "mic", "coca", "bank of a")) {
    const found = suggest(list, text);
    assert.ok(found.length > 0, text);
    for (const m of found) assert.ok(` ${m.symbol} ${m.name}`.toLowerCase().replace(/[^a-z0-9]+/g, " ").includes(` ${text}`), `${text}: ${m.symbol} ${m.name}`);
  }
});

test("letters in the middle do not match", () => {
  assert.equal(rank({ symbol: "NVDA", name: "Nvidia Corp", exchange: null }, "a"), null);
  assert.equal(rank({ symbol: "TSLA", name: "Tesla, Inc.", exchange: null }, "la"), null);
  assert.equal(rank({ symbol: "KO", name: "Coca Cola Co", exchange: null }, "co")! > 0, true);
  assert.equal(rank({ symbol: "MSFT", name: "Microsoft Corp", exchange: null }, "co"), null);
});

test("large companies come first", () => {
  assert.ok(symbols("a").includes("AAPL"));
  assert.equal(symbols("micros")[0], "MSFT");
  assert.equal(symbols("coca-cola")[0], "KO");
  assert.equal(symbols("t")[0], "T");
  assert.equal(symbols("brk.b")[0], "BRK-B");
});

test("enter opens the company that was meant", () => {
  const open = (text: string) => resolve(suggest(list, text), text);
  assert.equal(open("apple"), "AAPL");
  assert.equal(open("coca cola"), "KO");
  assert.equal(open("aapl"), "AAPL");
  assert.equal(open("SPY"), "SPY");
  assert.equal(open("LUMI.TA"), "LUMI.TA");
});

test("a list of symbols can be separated by anything", () => {
  const expected = ["AAPL", "BRK.B", "TEVA.TA", "BTC-USD"];
  for (const text of ["aapl brk.b teva.ta btc-usd", "AAPL,BRK.B, TEVA.TA;BTC-USD", "AAPL\r\nBRK.B\r\nTEVA.TA\r\nBTC-USD\r\n", "AAPL\tBRK.B\tTEVA.TA\tBTC-USD", " \"AAPL\" | $BRK.B / TEVA.TA - BTC-USD aapl"])
    assert.deepEqual(symbolList(text), expected);
  assert.deepEqual(symbolList(" , "), []);
});
