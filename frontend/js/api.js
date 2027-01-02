/* Thin REST + fast client GET cache + cloud-ready WebSocket client */
const API = {
  _cache: new Map(),
  _cacheTtlMs: 15000,

  getToken() {
    return localStorage.getItem("pg_token") || "";
  },

  setToken(token) {
    if (token) {
      localStorage.setItem("pg_token", token);
    } else {
      this._cache.clear();
      localStorage.removeItem("pg_token");
      localStorage.removeItem("pg_user");
    }
  },

  getUser() {
    try {
      const raw = localStorage.getItem("pg_user");
      return raw ? JSON.parse(raw) : null;
    } catch (_) {
      return null;
    }
  },

  setUser(user) {
    if (user) localStorage.setItem("pg_user", JSON.stringify(user));
    else localStorage.removeItem("pg_user");
  },

  clearCache() {
    this._cache.clear();
  },

  async request(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const isCacheableGet = method === "GET" && !path.startsWith("/api/v1/auth/") && !path.startsWith("/api/v1/simulator/");

    if (isCacheableGet) {
      const hit = this._cache.get(path);
      if (hit && Date.now() < hit.expiresAt) {
        return hit.data;
      }
    } else if (method !== "GET" && !path.startsWith("/api/v1/auth/")) {
      // Any data write invalidates cached GET responses so UI stays accurate;
      // login/register keep pre-warmed read caches intact for instant dashboard entry!
      this._cache.clear();
    }

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 20000);
    const token = this.getToken();
    const headers = {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    };
    let res;
    try {
      res = await fetch(path, {
        ...options,
        headers,
        signal: controller.signal,
      });
    } catch (err) {
      if (err.name === "AbortError") {
        throw new Error("Server took too long to respond (database may be waking up). Please click Retry.");
      }
      throw new Error(`Cannot reach backend API (${path}). Make sure uvicorn is running.`);
    } finally {
      clearTimeout(timeoutId);
    }
    if (!res.ok) {
      let detail = `Request failed (${res.status})`;
      try {
        const body = await res.json();
        detail = body.detail || detail;
      } catch (_) {}
      const error = new Error(detail);
      error.status = res.status;
      throw error;
    }
    const data = await res.json();
    if (isCacheableGet) {
      this._cache.set(path, { data, expiresAt: Date.now() + this._cacheTtlMs });
    }
    return data;
  },

  get(path) {
    return this.request(path, { method: "GET" });
  },

  post(path, body) {
    return this.request(path, {
      method: "POST",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  },

  patch(path, body) {
    return this.request(path, {
      method: "PATCH",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  },

  del(path) {
    return this.request(path, { method: "DELETE" });
  },
};

class LiveStreamClient {
  constructor(onEvent, onStatus) {
    this.onEvent = onEvent;
    this.onStatus = onStatus;
    this.ws = null;
    this.retryDelay = 1000;
    this.maxDelay = 15000;
    this.closedByUser = false;
  }

  buildUrl() {
    // Automatically uses wss:// on HTTPS cloud deployments and ws:// on localhost
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${window.location.host}/ws/live`;
  }

  connect() {
    this.closedByUser = false;
    this.onStatus("connecting");
    try {
      this.ws = new WebSocket(this.buildUrl());
    } catch (_) {
      this.scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      this.retryDelay = 1000;
      this.onStatus("connected");
    };

    this.ws.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        this.onEvent(payload);
      } catch (_) {}
    };

    this.ws.onclose = () => {
      this.onStatus("disconnected");
      if (!this.closedByUser) {
        this.scheduleReconnect();
      }
    };

    this.ws.onerror = () => {
      if (this.ws) this.ws.close();
    };
  }

  scheduleReconnect() {
    setTimeout(() => {
      if (!this.closedByUser) this.connect();
    }, this.retryDelay);
    this.retryDelay = Math.min(this.retryDelay * 1.8, this.maxDelay);
  }
}
