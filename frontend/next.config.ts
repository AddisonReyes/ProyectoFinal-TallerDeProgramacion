import type { NextConfig } from "next";

const enabled = process.env.NEXT_PUBLIC_USE_API_PROXY === "true";
const target = process.env.API_PROXY_TARGET;
let backendOrigin: string | undefined;
if (enabled) {
  if (!target) throw new Error("API_PROXY_TARGET es obligatorio cuando el proxy está habilitado");
  const url = new URL(target);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
    throw new Error("API_PROXY_TARGET debe ser un origen HTTP(S) sin credenciales ni ruta");
  }
  if (process.env.VERCEL && url.protocol !== "https:") {
    throw new Error("API_PROXY_TARGET debe usar HTTPS en Vercel");
  }
  backendOrigin = url.origin;
}

const config: NextConfig = {
  async rewrites() {
    return backendOrigin ? [{ source: "/api/:path*", destination: `${backendOrigin}/api/:path*` }] : [];
  },
  async headers() {
    return backendOrigin ? [{ source: "/api/:path*", headers: [{ key: "Cache-Control", value: "private, no-store, max-age=0" }] }] : [];
  },
};

export default config;
