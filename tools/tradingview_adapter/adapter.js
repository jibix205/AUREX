/* eslint-disable no-console */
/*
 * AUREX research-only bridge for github.com/jibix205/TradingView-API.
 *
 * The bridge receives one JSON request on stdin and emits one JSON response
 * on stdout. It intentionally does not implement TradingView's socket
 * protocol: all market access is delegated to the supplied package.
 */

const TradingView = require('@mathieuc/tradingview');

const token = process.env.AUREX_TRADINGVIEW_SESSION_TOKEN || '';
const signature = process.env.AUREX_TRADINGVIEW_SESSION_SIGNATURE || '';

function makeClient() {
  const options = {};
  if (token) options.token = token;
  if (signature) options.signature = signature;
  return new TradingView.Client(options);
}

function cleanSymbol(value) {
  return String(value || '').trim().toUpperCase();
}

function asError(error) {
  const message = error && error.message ? error.message : String(error || 'TradingView request failed.');
  return message.replace(/sessionid(?:_sign)?/gi, 'session credential').slice(0, 240);
}

function search(query) {
  return TradingView.searchMarketV3(cleanSymbol(query)).then((items) => ({
    ok: true,
    symbols: (items || []).map((item) => ({
      id: item.id,
      symbol: item.symbol,
      exchange: item.exchange,
      full_exchange: item.fullExchange,
      description: item.description,
      type: item.type,
    })),
  }));
}

function loadPage(client, symbol, timeframe, to, pageSize, timeoutMs) {
  return new Promise((resolve, reject) => {
    let done = false;
    let settleTimer;
    const chart = new client.Session.Chart();
    const finish = (error) => {
      if (done) return;
      done = true;
      if (settleTimer) clearTimeout(settleTimer);
      try { chart.delete(); } catch (_) { /* best effort */ }
      if (error) reject(error);
      else resolve(chart.periods || []);
    };
    const timer = setTimeout(() => finish(new Error('TradingView history timeout.')), timeoutMs);
    chart.onError((...error) => {
      clearTimeout(timer);
      finish(new Error(error.map((item) => String(item)).join(' ')));
    });
    chart.onUpdate((changes) => {
      if (!Array.isArray(changes) || !changes.includes('$prices') || !chart.periods.length) return;
      // A timescale update can arrive in multiple websocket packets. Debounce
      // briefly so the package's period cache is complete before reading it.
      if (settleTimer) clearTimeout(settleTimer);
      settleTimer = setTimeout(() => {
        clearTimeout(timer);
        finish();
      }, 150);
    });
    chart.setMarket(symbol, { timeframe, range: pageSize, to });
  });
}

async function history(request) {
  const symbol = cleanSymbol(request.symbol);
  const timeframe = String(request.timeframe || '15');
  const start = Number(request.start);
  const end = Number(request.end);
  const pageSize = Math.max(1, Math.min(5000, Number(request.page_size || 5000)));
  const step = Math.max(1, Number(request.timeframe_seconds || 60));
  if (!symbol || !Number.isFinite(start) || !Number.isFinite(end) || end < start) {
    throw new Error('Invalid TradingView history range.');
  }
  const client = makeClient();
  const all = new Map();
  let cursor = end;
  let pages = 0;
  try {
    // Each request is bounded by pageSize. The package supports a reference
    // timestamp (to); walking that cursor backward provides date-range access
    // without assuming an unlimited server-side history window.
    while (cursor >= start && pages < 10000) {
      const periods = await loadPage(client, symbol, timeframe, cursor, pageSize, 40000);
      if (!periods.length) break;
      periods.forEach((period) => {
        if (period && Number.isFinite(Number(period.time)) && period.time >= start && period.time <= end) {
          all.set(Number(period.time), {
            time: Number(period.time),
            open: period.open,
            high: period.max,
            low: period.min,
            close: period.close,
            volume: period.volume,
          });
        }
      });
      const oldest = Math.min(...periods.map((period) => Number(period.time)).filter(Number.isFinite));
      if (!Number.isFinite(oldest) || periods.length < pageSize || oldest <= start) break;
      cursor = oldest - step;
      pages += 1;
    }
  } finally {
    await client.end();
  }
  return { ok: true, candles: [...all.values()].sort((a, b) => a.time - b.time), pages };
}

async function test(request) {
  const symbol = cleanSymbol(request.symbol || 'EURUSD');
  const client = makeClient();
  try {
    const periods = await loadPage(client, symbol, 'D', Math.floor(Date.now() / 1000), 1, 30000);
    if (!periods.length) throw new Error('TradingView returned no test candle.');
    return { ok: true, symbol, realtime: true, historical: true };
  } finally {
    await client.end();
  }
}

async function main() {
  let request;
  try {
    request = JSON.parse((await new Promise((resolve) => {
      let data = '';
      process.stdin.setEncoding('utf8');
      process.stdin.on('data', (chunk) => { data += chunk; });
      process.stdin.on('end', () => resolve(data));
    })) || '{}');
  } catch (_) {
    throw new Error('Invalid adapter request.');
  }
  if (request.operation === 'search') return search(request.query || '');
  if (request.operation === 'history') return history(request);
  if (request.operation === 'test') return test(request);
  throw new Error('Unsupported adapter operation.');
}

main().then((response) => {
  process.stdout.write(`${JSON.stringify(response)}\n`);
}).catch((error) => {
  process.stdout.write(`${JSON.stringify({ ok: false, error: asError(error) })}\n`);
  process.exitCode = 1;
});
