const SESSION_KEY = "monitoring-session";

function authHeaders() {
  const headers = { "Content-Type": "application/json" };
  const raw = sessionStorage.getItem(SESSION_KEY);
  if (!raw) return headers;
  try {
    const saved = JSON.parse(raw);
    if (saved.token) headers.Authorization = `Bearer ${saved.token}`;
  } catch (error) {
    sessionStorage.removeItem(SESSION_KEY);
  }
  return headers;
}

async function gql(query, variables, extraHeaders) {
  const response = await fetch("/graphql", {
    method: "POST",
    headers: Object.assign(authHeaders(), extraHeaders || {}),
    body: JSON.stringify({ query, variables }),
  });
  const payload = await response.json();
  if (payload.errors && payload.errors.length) {
    const text = payload.errors.map((item) => item.message).join("\n");
    if (text.includes("Войдите снова")) {
      sessionStorage.removeItem(SESSION_KEY);
      if (!location.pathname.startsWith("/simulator")) location.href = "/";
    }
    throw new Error(text);
  }
  return payload.data;
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "\"": "&quot;",
    "'": "&#39;",
  }[char]));
}
