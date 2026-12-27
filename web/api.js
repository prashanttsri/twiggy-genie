export function getToken() {
  return sessionStorage.getItem("twiggy") || "";
}

export function setToken(t) {
  if (t) sessionStorage.setItem("twiggy", t);
  else sessionStorage.removeItem("twiggy");
}

export async function api(path, method = "GET", data) {
  const token = getToken();
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch("/api/" + path, {
    method,
    headers,
    body: data !== undefined ? JSON.stringify(data) : undefined,
  });
  if (!response.ok) {
    let msg = "Request failed (" + response.status + ")";
    try {
      const body = await response.json();
      if (body && body.detail) msg = body.detail;
    } catch {}
    throw new Error(msg);
  }
  return response;
}

export function node(parent, tag, text = "", className = "") {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (className) el.className = className;
  if (parent) parent.append(el);
  return el;
}
