// Calls to the local viewer server. Binary answers come as one container:
// "OTV1" | u32 header length | header JSON | 8-byte aligned arrays (listed in header.arrays).

// The server's token: the launcher opens the page with #t=... (a fragment: never sent to a server,
// so in no request log; ?t= of older launchers works too). It is kept for this origin (pop-out
// windows and reloads find it there) and taken out of the address bar.
const TOKEN = (() => {
  const u = new URL(location.href);
  const frag = new URLSearchParams(u.hash.slice(1));
  const t = frag.get("t") || u.searchParams.get("t");
  try {
    if (t) {
      localStorage.setItem("otv.token", t);
      frag.delete("t");
      u.searchParams.delete("t");
      const rest = frag.toString();
      history.replaceState(null, "", u.pathname + u.search + (rest ? "#" + rest : ""));
    }
    return t || localStorage.getItem("otv.token") || "";
  } catch (e) { return t || ""; }
})();
const HDR = { "X-OTV": TOKEN };

async function check(r) {
  if (r.ok) return r;
  let msg = `${r.status} ${r.statusText}`;
  try { msg = (await r.json()).error || msg; } catch (e) { /* not JSON */ }
  throw new Error(msg);
}

export async function get(route, params = {}) {
  const q = new URLSearchParams(params).toString();
  const r = await check(await fetch(`/api/${route}${q ? "?" + q : ""}`, { headers: HDR }));
  return r.json();
}

export async function post(route, body = {}) {
  const r = await check(await fetch(`/api/${route}`, {
    method: "POST", headers: { ...HDR, "Content-Type": "application/json" }, body: JSON.stringify(body),
  }));
  return r.json();
}

export async function bin(route, params = {}) {
  const q = new URLSearchParams(params).toString();
  const r = await check(await fetch(`/api/${route}${q ? "?" + q : ""}`, { headers: HDR }));
  return unpack(await r.arrayBuffer());
}

const TYPES = { f32: Float32Array, i32: Int32Array, u8: Uint8Array };

export function unpack(buf) {
  if (!buf || buf.byteLength < 8) throw new Error("bad binary answer");
  const dv = new DataView(buf);
  const magic = String.fromCharCode(dv.getUint8(0), dv.getUint8(1), dv.getUint8(2), dv.getUint8(3));
  if (magic !== "OTV1") throw new Error("bad binary answer");
  const n = dv.getUint32(4, true);
  if (8 + n > buf.byteLength) throw new Error("bad binary answer");
  const header = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, n)));
  const base = 8 + n;
  const arrays = {};
  for (const a of header.arrays || []) {
    const T = TYPES[a.dtype];
    if (!T || base + a.offset + a.length > buf.byteLength) throw new Error(`bad array ${a.name} in the answer`);
    arrays[a.name] = new T(buf, base + a.offset, a.length / T.BYTES_PER_ELEMENT);
    arrays[a.name].shape = a.shape;
  }
  delete header.arrays;
  return { header, arrays };
}
