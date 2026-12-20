import { execFile } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'

const script = fileURLToPath(new URL('../packages/dispatch/simulator.py', import.meta.url))
const allowed = new Set([
  'delay', 'fog', 'minor', 'breakdown', 'extra-family', 'stale', 'luggage',
  'driver-first', 'planner-first', 'duplicate',
])


const snapshotPath = new URL('../.env.arrivals.json', import.meta.url)

function isLocalRequest(req) {
  const local = ['127.0.0.1', '::1', '::ffff:127.0.0.1'].includes(req.socket.remoteAddress)
  const host = /^(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$/.test(req.headers.host ?? '')
  return local && host && !req.headers.origin && req.headers['sec-fetch-site'] !== 'cross-site'
}

export default defineConfig({
  plugins: [{
    name: 'local-dispatch-fixture',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use('/__arrival_snapshot', async (req, res) => {
        const send = (status, body) => {
          res.writeHead(status, {'Content-Type': 'application/json', 'Cache-Control': 'no-store'})
          res.end(body)
        }
        if (!isLocalRequest(req)) return send(403, '{}')
        if (req.method !== 'GET' || req.url !== '/') return send(400, '{}')
        try {
          // The HTTP path reads only the sanitized cache and cannot trigger network calls.
          return send(200, await readFile(snapshotPath, 'utf8'))
        } catch (error) {
          return send(error.code === 'ENOENT' ? 404 : 503, '{}')
        }
      })
      server.middlewares.use('/__workspace_arrival', (req, res) => {
        const local = ['127.0.0.1', '::1', '::ffff:127.0.0.1'].includes(req.socket.remoteAddress)
        const host = /^(localhost|127\.0\.0\.1)(:\d+)?$/.test(req.headers.host ?? '')
        if (!local || !host || req.method !== 'POST' || req.headers.origin !== 'http://' + req.headers.host) {
          res.writeHead(403).end()
          return
        }
        const query = new URL(req.url, 'http://localhost').searchParams
        const args = ['mode','service','date','hub'].map(key => query.get(key) ?? '')
        if (args.some(value => value.length > 12)) {res.writeHead(400).end();return}
        const lookup = fileURLToPath(new URL('./server/check-workspace-arrival.py',import.meta.url))
        execFile('python',[lookup,...args],{timeout:12000,maxBuffer:16384},(error,stdout)=>{
          res.writeHead(error ? 503 : 200,{'Content-Type':'application/json','Cache-Control':'no-store'})
          res.end(error ? '{"message":"Provider lookup unavailable."}' : stdout)
        })
      })
      let busy = false
      server.middlewares.use('/__dispatch_fixture', (req, res) => {
        const send = (status, body) => {
          res.writeHead(status, {'Content-Type': 'application/json', 'Cache-Control': 'no-store'})
          res.end(body)
        }
        if (!isLocalRequest(req)) {
          return send(403, '{"error":"Local simulator only"}')
        }
        const scenario = req.url?.slice(1)
        if (req.method !== 'GET' || !allowed.has(scenario)) {
          return send(400, '{"error":"Unknown fixture request"}')
        }
        if (busy) return send(429, '{"error":"Simulator is busy"}')
        busy = true
        // Accept only named fixtures and launch Python without a shell.
        execFile('python', [script, scenario], {timeout: 5000, maxBuffer: 64 * 1024}, (error, stdout) => {
          busy = false
          if (error) return send(503, '{"error":"Fixture replay failed"}')
          send(200, stdout)
        })
      })
    },
  }],
})
