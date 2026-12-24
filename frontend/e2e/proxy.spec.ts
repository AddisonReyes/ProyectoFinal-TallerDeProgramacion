import { expect, test } from "@playwright/test";

test("el proxy conserva cabeceras de autenticación y evita caché", async ({ page }) => {
  test.skip(process.env.E2E_PROXY_MODE !== "1", "Requiere un proxy local aislado");
  const user = process.env.E2E_ADMIN_USER;
  const password = process.env.E2E_ADMIN_PASSWORD;
  if (process.env.E2E_ISOLATED !== "1" || !user || !password) throw new Error("Configure un entorno de prueba aislado");
  await page.goto("/login");
  const origin = new URL(page.url()).origin;
  const response = await page.request.post(origin + "/api/auth/login", {
    headers: { Origin: origin },
    data: { username: user, password },
  });
  expect(response.status()).toBe(200);
  const cookie = response.headers()["set-cookie"];
  expect(cookie.toLowerCase()).toContain("httponly");
  expect(cookie.toLowerCase()).toContain("secure");
  expect(cookie.toLowerCase()).toContain("samesite=lax");
  expect(response.headers()["cache-control"]).toContain("no-store");
  const csrf = (await response.json()).csrf_token;
  const requestHeaders = { Cookie: cookie.split(";")[0] };
  const me = await page.request.get(origin + "/api/auth/me", { headers: requestHeaders });
  expect(me.status()).toBe(200);
  expect(me.headers()["cache-control"]).toContain("no-store");
  const denied = await page.request.post(origin + "/api/auth/logout", { headers: { ...requestHeaders, Origin: origin } });
  expect(denied.status()).toBe(403);
  const deniedOrigin = await page.request.post(origin + "/api/auth/logout", { headers: { ...requestHeaders, Origin: "https://invalid.example", "X-CSRF-Token": csrf } });
  expect(deniedOrigin.status()).toBe(403);
  const logout = await page.request.post(origin + "/api/auth/logout", { headers: { ...requestHeaders, Origin: origin, "X-CSRF-Token": csrf } });
  expect(logout.status()).toBe(204);
  expect(logout.headers()["set-cookie"].toLowerCase()).toContain("secure");
  expect(logout.headers()["cache-control"]).toContain("no-store");
  expect((await page.request.get(origin + "/api/auth/me", { headers: requestHeaders })).status()).toBe(401);
});
