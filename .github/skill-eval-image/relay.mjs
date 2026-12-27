// Holds the model key outside the eval container. The evaluated agent gets a placeholder key and
// this address, so it can call the model during the run but can never read or print the real key.
import http from 'node:http';
import https from 'node:https';
import { pathToFileURL } from 'node:url';

const HOST = 'api.anthropic.com';
const PATHS = new Set(['/v1/messages', '/v1/messages/count_tokens']);
const FORWARDED = /^(accept|content-type|user-agent|anthropic-(version|beta))$/;

export const allowed = (method, url) => method === 'POST' && PATHS.has(url.split('?', 1)[0]);

export function upstreamHeaders(headers, key) {
  const kept = Object.entries(headers).filter(([name]) => FORWARDED.test(name.toLowerCase()));
  return { ...Object.fromEntries(kept), host: HOST, 'x-api-key': key };
}

export function relay(key, request = https.request) {
  return http.createServer((req, res) => {
    if (!allowed(req.method, req.url)) {
      res.writeHead(403).end();
      return;
    }
    const upstream = request({ host: HOST, path: req.url, method: 'POST',
      headers: upstreamHeaders(req.headers, key) }, (reply) => {
      res.writeHead(reply.statusCode, { 'content-type': reply.headers['content-type'] ?? 'application/json' });
      reply.pipe(res);
    });
    upstream.on('error', () => (res.headersSent ? res.destroy() : res.writeHead(502).end()));
    req.pipe(upstream);
  });
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const key = process.env.RELAY_KEY;
  if (!key) throw new Error('RELAY_KEY is required.');
  relay(key).listen(8080, process.env.RELAY_ADDRESS);
}
