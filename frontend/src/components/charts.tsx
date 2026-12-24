import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { day } from "../format";
import type { N, Report } from "../types";
import { titleCase } from "../titles";

// Checked with a color-blindness validator against the card background. Fixed order.
export const SERIES = ["#00a3cc", "#e0713a", "#8b7cf0"];
const AXIS = { fontSize: 12, fill: "#8a8f98" };
const GRID = "rgba(255,255,255,.07)";

interface Entry { dataKey?: unknown; name?: unknown; value?: unknown; color?: string }
function Tip({ active, payload, label, format, title }: { active?: boolean; payload?: readonly Entry[]; label?: unknown; format: (v: number) => string; title?: (l: string) => string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="tip">
      <strong>{title ? title(String(label)) : String(label)}</strong>
      {payload.filter((p) => typeof p.value === "number").map((p) => (
        <div key={String(p.dataKey)}><i style={{ background: p.color ?? SERIES[0] }} />{titleCase(String(p.name))} <b>{format(p.value as number)}</b></div>
      ))}
    </div>
  );
}

const Legend = ({ names }: { names: string[] }) =>
  names.length < 2 ? null : <div className="legend">{names.map((n, i) => <span key={n}><i style={{ background: SERIES[i] }} />{titleCase(n)}</span>)}</div>;

export interface Series<T> { name: string; value: (row: T) => N | undefined }

export function YearBars<T extends { label: string }>({ title, rows, series, format }: { title: string; rows: T[]; series: Series<T>[]; format: (v: number) => string }) {
  const data = rows.map((row) => Object.fromEntries([["label", row.label], ...series.map((s, i) => [`s${i}`, s.value(row) ?? null])]));
  if (!data.some((d) => series.some((_, i) => typeof d[`s${i}`] === "number"))) return null;
  return (
    <figure className="chart">
      <figcaption>{titleCase(title)}</figcaption>
      <Legend names={series.map((s) => s.name)} />
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={data} margin={{ top: 8, right: 4, left: 0, bottom: 0 }} barGap={2}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={{ stroke: "#33363b" }} interval="preserveStartEnd" minTickGap={8} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={58} tickFormatter={format} />
          <Tooltip cursor={{ fill: "rgba(255,255,255,.05)" }} content={(p) => <Tip {...p} format={format} />} />
          <ReferenceLine y={0} stroke="#4b5058" />
          {series.map((s, i) => <Bar key={s.name} dataKey={`s${i}`} name={s.name} fill={SERIES[i]} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />)}
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}

export function YearLines<T extends { label: string }>({ title, rows, series, format, reference }: { title: string; rows: T[]; series: Series<T>[]; format: (v: number) => string; reference?: { value: number; label: string } }) {
  const data = rows.map((row) => Object.fromEntries([["label", row.label], ...series.map((s, i) => [`s${i}`, s.value(row) ?? null])]));
  const used = series.filter((_, i) => data.some((d) => typeof d[`s${i}`] === "number"));
  if (!used.length) return null;
  return (
    <figure className="chart">
      <figcaption>{titleCase(title)}</figcaption>
      <Legend names={series.map((s) => s.name)} />
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={{ stroke: "#33363b" }} interval="preserveStartEnd" minTickGap={8} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={58} tickFormatter={format} />
          <Tooltip cursor={{ stroke: "#5b6068" }} content={(p) => <Tip {...p} format={format} />} />
          {reference && <ReferenceLine y={reference.value} stroke="#b8bcc4" strokeDasharray="5 4" label={{ value: reference.label, fill: "#b8bcc4", fontSize: 11, position: "insideTopLeft" }} />}
          {series.map((s, i) => <Line key={s.name} dataKey={`s${i}`} name={s.name} stroke={SERIES[i]} strokeWidth={2} dot={{ r: 3, fill: SERIES[i], strokeWidth: 0 }} activeDot={{ r: 5 }} connectNulls isAnimationActive={false} />)}
        </LineChart>
      </ResponsiveContainer>
    </figure>
  );
}

const RANGES: [string, number][] = [["6M", 126], ["1Y", 252], ["3Y", 756], ["5Y", 1260], ["10Y", 9999]];

export function PriceChart({ prices, symbol, format }: { prices: NonNullable<Report["prices"]>; symbol: string; format: (v: number) => string }) {
  const [range, setRange] = useState("5Y");
  const [compare, setCompare] = useState(false);
  const data = useMemo(() => {
    const count = Math.min(RANGES.find(([name]) => name === range)![1], prices.dates.length);
    const start = prices.dates.length - count;
    const step = Math.max(1, Math.floor(count / 400));
    const base = prices.total_return[start];
    const market = prices.benchmark[start];
    const rows = [];
    // counted from the end, so the latest day is always included
    for (let i = prices.dates.length - 1; i >= start; i -= step) {
      const other = prices.benchmark[i];
      rows.push(compare
        ? { label: prices.dates[i], s0: (prices.total_return[i] / base) * 100, s1: market && other ? (other / market) * 100 : null }
        : { label: prices.dates[i], s0: prices.close[i], s1: prices.sma50[i], s2: prices.sma200[i] });
    }
    return rows.reverse();
  }, [prices, range, compare]);
  const names = compare ? [`${symbol} with dividends`, "S&P 500 with dividends"] : ["Price", "50-day average", "200-day average"];
  const show = compare ? (v: number) => v.toFixed(0) : format;
  return (
    <figure className="chart">
      <div className="chart-controls">
        <div className="toggle" role="group" aria-label="Period">
          {RANGES.map(([name]) => <button key={name} aria-pressed={name === range} onClick={() => setRange(name)}>{name}</button>)}
        </div>
        <div className="toggle" role="group" aria-label="View">
          <button aria-pressed={!compare} onClick={() => setCompare(false)}>Price</button>
          <button aria-pressed={compare} onClick={() => setCompare(true)}>Against S&amp;P 500</button>
        </div>
      </div>
      <figcaption>{titleCase(compare ? "Growth of 100 invested at the start" : "Daily closing price")}</figcaption>
      <Legend names={names} />
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={{ stroke: "#33363b" }} minTickGap={60} tickFormatter={(d: string) => new Date(d).toLocaleDateString("en-GB", { month: "short", year: "2-digit" })} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={64} domain={["auto", "auto"]} tickFormatter={show} />
          <Tooltip cursor={{ stroke: "#5b6068" }} content={(p) => <Tip {...p} format={show} title={day} />} />
          {names.map((name, i) => <Line key={name} dataKey={`s${i}`} name={name} stroke={SERIES[i]} strokeWidth={i ? 1.5 : 2} dot={false} isAnimationActive={false} />)}
        </LineChart>
      </ResponsiveContainer>
    </figure>
  );
}

const month = (iso: string) => new Date(`${iso.slice(0, 7)}-01T00:00:00`).toLocaleDateString("en-GB", { month: "short", year: "numeric" });

/** Lines over time. `keys` maps a field to its name in the legend. */
export function TimeLines({ title, rows, x, keys, format, domain }: { title: string; rows: object[]; x: string; keys: [string, string][]; format: (v: number) => string; domain?: [number, number] }) {
  // one mark for each year
  const dates = rows.map((row) => String((row as Record<string, unknown>)[x]));
  const ticks = dates.filter((d, i) => i > 0 && d.slice(0, 4) !== dates[i - 1].slice(0, 4));
  return (
    <figure className="chart">
      <figcaption>{titleCase(title)}</figcaption>
      <Legend names={keys.map(([, name]) => name)} />
      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey={x} tick={AXIS} tickLine={false} axisLine={{ stroke: "#33363b" }} ticks={ticks} minTickGap={16} tickFormatter={(d: string) => d.slice(0, 4)} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={52} domain={domain ?? ["auto", "auto"]} tickFormatter={format} />
          <Tooltip cursor={{ stroke: "#5b6068" }} content={(p) => <Tip {...p} format={format} title={month} />} />
          {domain && <ReferenceLine y={0} stroke="#6b7280" />}
          {keys.map(([key, name], i) => <Line key={key} dataKey={key} name={name} stroke={SERIES[i]} strokeWidth={2} dot={false} isAnimationActive={false} />)}
        </LineChart>
      </ResponsiveContainer>
    </figure>
  );
}

/** Horizontal bars for values that can be positive or negative. */
export function SignedBars({ title, items, format }: { title: string; items: { name: string; value: N }[]; format: (v: number) => string }) {
  const data = items.filter((i) => i.value !== null && i.value !== 0);
  if (!data.length) return null;
  return (
    <figure className="chart">
      <figcaption>{titleCase(title)}</figcaption>
      <ResponsiveContainer width="100%" height={data.length * 38 + 34}>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, left: 0, bottom: 0 }}>
          <CartesianGrid horizontal={false} stroke={GRID} />
          <XAxis type="number" tick={AXIS} tickLine={false} axisLine={false} tickFormatter={format} minTickGap={24} />
          <YAxis type="category" dataKey="name" tickFormatter={titleCase} tick={{ ...AXIS, fill: "#d0d6e0" }} tickLine={false} axisLine={false} width={128} />
          <Tooltip cursor={{ fill: "rgba(255,255,255,.05)" }} content={(p) => <Tip {...p} format={format} />} />
          <ReferenceLine x={0} stroke="#4b5058" />
          <Bar dataKey="value" name="Amount" radius={4} maxBarSize={20} isAnimationActive={false}>
            {data.map((d) => <Cell key={d.name} fill={(d.value ?? 0) >= 0 ? SERIES[0] : SERIES[1]} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}

/** Several value estimates on one price scale, with today's price as a line. */
export function ValueField({ rows, price, format }: { rows: { name: string; low: number; high: number; mid?: number }[]; price: number; format: (v: number) => string }) {
  const top = Math.max(price, ...rows.map((r) => r.high)) * 1.08;
  const at = (v: number) => `${(v / top) * 100}%`;
  return (
    <div className="field" role="list" aria-label="Value estimates against today's price">
      {rows.map((row) => (
        <div key={row.name} role="listitem" className="field-row">
          <span>{titleCase(row.name)}</span>
          <div className="field-track">
            {row.high > row.low
              ? <i className="range" style={{ left: at(row.low), width: `${((row.high - row.low) / top) * 100}%` }} />
              : null}
            {row.mid !== undefined && <i className="dot" style={{ left: at(row.mid) }} />}
            <i className="now" style={{ left: at(price) }} />
          </div>
          <b>{row.high > row.low ? `${format(row.low)} – ${format(row.high)}` : format(row.mid ?? row.low)}</b>
        </div>
      ))}
      <p className="field-key"><i className="now-key" /> Today's price {format(price)} <i className="dot-key" /> Central value</p>
    </div>
  );
}
