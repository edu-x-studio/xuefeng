// 极简静态服务器（Node 内置模块，零依赖），仅用于 E2E 托管 H5 产物。
// 比 npx http-server 稳：不受 npm registry 波动影响。
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "dist", "build", "h5");
const port = Number(process.env.E2E_PORT || 4179);
const MIME = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
  ".png": "image/png", ".svg": "image/svg+xml", ".ico": "image/x-icon",
};

const server = http.createServer((req, res) => {
  let rel = decodeURIComponent((req.url || "/").split("?")[0]);
  if (rel === "/") rel = "/index.html";
  // 防目录穿越
  const abs = path.resolve(root, "." + rel);
  if (!abs.startsWith(root)) { res.writeHead(403).end("forbidden"); return; }
  fs.readFile(abs, (err, buf) => {
    if (err) {
      // uni-app hash 路由：找不到的路径回退 index.html
      fs.readFile(path.join(root, "index.html"), (e2, html) => {
        if (e2) { res.writeHead(404).end("not found"); return; }
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" }).end(html);
      });
      return;
    }
    res.writeHead(200, { "Content-Type": MIME[path.extname(abs)] || "application/octet-stream" }).end(buf);
  });
});

server.listen(port, "127.0.0.1", () => console.log(`E2E static server: http://127.0.0.1:${port}`));
