// Thin client for the local RepoGuardian API. Every mutating request carries the required client header.
const BASE = "/api/v1";
const CLIENT_HEADER = { "X-RepoGuardian-Client": "1" };

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details || null;
  }
}

export const isAbort = (err) => err && (err.name === "AbortError" || err.code === "aborted");

async function parseError(res) {
  let code = "http_error";
  let message = `Request failed (${res.status}).`;
  let details = null;
  try {
    const body = await res.json();
    if (body && body.error) {
      code = body.error.code || code;
      message = body.error.message || message;
      details = body.error.details || null;
    }
  } catch {
    /* non-JSON error body: keep the generic message */
  }
  return new ApiError(res.status, code, message, details);
}

async function request(method, path, { json, signal, query, raw } = {}) {
  const url = new URL(BASE + path, window.location.origin);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v === undefined || v === null || v === "") continue;
      if (Array.isArray(v)) {
        if (v.length) url.searchParams.set(k, v.join(","));
      } else {
        url.searchParams.set(k, String(v));
      }
    }
  }
  const headers = {};
  const init = { method, headers, signal };
  if (method !== "GET") Object.assign(headers, CLIENT_HEADER);
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(json);
  }
  let res;
  try {
    res = await fetch(url, init);
  } catch (err) {
    if (isAbort(err)) throw err;
    throw new ApiError(0, "network_error", "Cannot reach the RepoGuardian backend. Is it running on this computer?");
  }
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return null;
  return raw ? res.text() : res.json();
}

export const api = {
  get: (path, opts) => request("GET", path, opts),
  text: (path, opts) => request("GET", path, { ...opts, raw: true }),
  post: (path, json, opts) => request("POST", path, { ...opts, json: json ?? {} }),
  patch: (path, json, opts) => request("PATCH", path, { ...opts, json }),
  del: (path, opts) => request("DELETE", path, opts),

  /** Multipart upload with progress. Uses XHR because fetch cannot report upload progress. */
  upload(path, formData, { onProgress, onUploaded, signal } = {}) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", BASE + path);
      for (const [k, v] of Object.entries(CLIENT_HEADER)) xhr.setRequestHeader(k, v);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(e.loaded, e.total);
      };
      xhr.upload.onload = () => onUploaded && onUploaded();
      xhr.onerror = () => reject(new ApiError(0, "network_error", "Cannot reach the RepoGuardian backend. Is it running on this computer?"));
      xhr.onabort = () => reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
      xhr.onload = () => {
        let body = null;
        try {
          body = JSON.parse(xhr.responseText);
        } catch {
          /* handled below */
        }
        if (xhr.status >= 200 && xhr.status < 300) return resolve(body);
        const e = body && body.error;
        reject(new ApiError(xhr.status, (e && e.code) || "http_error", (e && e.message) || `Upload failed (${xhr.status}).`, e && e.details));
      };
      if (signal) {
        if (signal.aborted) return xhr.abort();
        signal.addEventListener("abort", () => xhr.abort(), { once: true });
      }
      xhr.send(formData);
    });
  },
};

export const apiUrl = (path, query) => {
  const url = new URL(BASE + path, window.location.origin);
  for (const [k, v] of Object.entries(query || {})) url.searchParams.set(k, String(v));
  return url.pathname + url.search;
};
