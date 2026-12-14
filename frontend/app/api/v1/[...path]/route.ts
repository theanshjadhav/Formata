import { NextRequest } from "next/server";

async function proxy(request: NextRequest) {
  const origin = request.headers.get("origin");
  if (
    request.method !== "GET" &&
    origin &&
    new URL(origin).host !== request.headers.get("host")
  ) {
    return new Response("Cross-origin request denied", { status: 403 });
  }
  const url = new URL(
    request.nextUrl.pathname + request.nextUrl.search,
    process.env.FORMATA_BACKEND || "http://127.0.0.1:8000",
  );
  const headers = new Headers({ "x-formata": "workspace" });
  const token = request.cookies.get("formata_session");
  if (token) headers.set("cookie", "formata_session=" + token.value);
  const type = request.headers.get("content-type");
  if (type) headers.set("content-type", type);
  if (Number(request.headers.get("content-length")) > 25_100_000) {
    return Response.json(
      { detail: "Maximum file size is 25 MB" },
      { status: 413 },
    );
  }
  const result = await fetch(url, {
    method: request.method,
    headers,
    cache: "no-store",
    redirect: "error",
    body: request.method === "GET" ? undefined : await request.arrayBuffer(),
  });
  const outgoing = new Headers();
  for (const name of [
    "content-type",
    "set-cookie",
    "content-disposition",
    "cache-control",
  ]) {
    const value = result.headers.get(name);
    if (value) outgoing.set(name, value);
  }
  return new Response(result.body, {
    status: result.status,
    headers: outgoing,
  });
}
export { proxy as GET, proxy as POST, proxy as PATCH, proxy as DELETE };
