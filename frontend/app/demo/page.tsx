export default async function DemoPage() {
  const endpoint = process.env.DEMO_API_URL;
  let data: {ticker:string; synthetic:boolean; observations:number; annualized_volatility:number; max_drawdown:number; series:{date:string;value:number}[]} | null = null;
  if (endpoint) {
    try {
      const response = await fetch(new URL("/summary", endpoint), {cache:"no-store", signal:AbortSignal.timeout(8000)});
      if (response.ok) data = await response.json();
    } catch { /* show unavailable instead of invented numbers */ }
  }
  const values = data?.series ?? [];
  const max = Math.max(1,...values.map(x=>x.value));
  const min = Math.min(1,...values.map(x=>x.value));
  const points = values.map((x,i)=>`${10+580*i/Math.max(1,values.length-1)},${190-170*(x.value-min)/Math.max(0.0001,max-min)}`).join(" ");
  return <main className="mx-auto max-w-4xl space-y-6 p-6">
    <p className="text-sm font-semibold uppercase tracking-widest">QuantLab Apex · Restricted demo</p>
    <h1 className="text-3xl font-semibold">Quantitative research, transparently.</h1>
    <p>Read-only demonstration using synthetic data. Not actual market performance or investment advice. No uploads, accounts, or saved research.</p>
    {data?.synthetic === true ? <>
      <section className="grid gap-4 sm:grid-cols-3">
        <div className="rounded border p-4">Observations<p className="text-2xl">{data.observations}</p></div>
        <div className="rounded border p-4">Annualized volatility<p className="text-2xl">{(100*data.annualized_volatility).toFixed(2)}%</p></div>
        <div className="rounded border p-4">Maximum drawdown<p className="text-2xl">{(100*data.max_drawdown).toFixed(2)}%</p></div>
      </section>
      <section className="rounded border p-4"><h2>{data.ticker} · Synthetic normalized close (sampled every 21 observations)</h2><svg viewBox="0 0 600 200" role="img" aria-label="Synthetic normalized close time series"><polyline points={points} stroke="currentColor" fill="none" strokeWidth="2"/></svg></section>
    </> : <p role="status">Demo data is currently unavailable. No estimated values are displayed.</p>}
    <a className="underline" href="https://github.com/samikshetty3-cyber/quantlab-apex">Source repository</a>
  </main>;
}
