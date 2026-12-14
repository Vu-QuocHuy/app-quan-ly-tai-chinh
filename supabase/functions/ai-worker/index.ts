// Worker bảo trì định kỳ (GitHub Actions gọi mỗi 5 phút).
//
// Đọc ảnh hóa đơn chạy hoàn toàn trên máy nên worker không còn xử lý job trích
// xuất. Worker chỉ giữ việc dọn dữ liệu theo thời hạn lưu trữ: metrics AI, metrics
// sync, chi phí AI, lỗi client và sự kiện AI client. `cleanupExpiredInputs` và
// `cleanupJobs` tạm giữ để xóa nốt input/job cũ còn tồn trong `ai-inputs` và
// `ai_extraction_jobs`; mỗi hàm nuốt lỗi nên sẽ không làm gì khi các RPC/bảng này
// bị xóa bởi migration dọn dẹp sau này.

type JsonObject = Record<string, unknown>;

type ExpiredInput = {
  id: string;
  input_path: string;
};

class WorkerError extends Error {
  constructor(readonly code: string, message: string) {
    super(message);
  }
}

Deno.serve(async (request) => {
  if (request.method !== "POST") {
    return json({code: "METHOD_NOT_ALLOWED"}, 405);
  }
  if (!workerAuthorized(request)) {
    return json({code: "WORKER_UNAUTHORIZED"}, 401);
  }
  if (!Deno.env.get("SUPABASE_URL")?.trim() || !Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")?.trim()) {
    return json({code: "BACKEND_NOT_CONFIGURED"}, 503);
  }
  const startedAt = Date.now();
  try {
    await cleanupExpiredInputs();
    await cleanupMetrics();
    await cleanupSyncMetrics();
    await cleanupCostUsage();
    await cleanupJobs();
    await cleanupClientErrors();
    await cleanupClientAiEvents();
    console.log("ai_worker_completed", JSON.stringify({durationMs: Date.now() - startedAt}));
    return json({ok: true});
  } catch (error) {
    const code = error instanceof WorkerError ? error.code : "WORKER_FAILED";
    console.error("ai_worker_failed", JSON.stringify({code, durationMs: Date.now() - startedAt}));
    return json({code: "WORKER_FAILED"}, 503);
  }
});

async function cleanupExpiredInputs(): Promise<void> {
  let rows: unknown;
  try {
    rows = await adminJson("/rest/v1/rpc/cleanup_ai_extraction_inputs", {method: "POST"});
  } catch {
    return;
  }
  if (!Array.isArray(rows)) return;
  for (const row of rows) {
    if (!isExpiredInput(row) || !isSafeInputPath(row.input_path)) continue;
    if (await deleteInput(row.input_path)) {
      try {
        await adminJson("/rest/v1/rpc/mark_ai_extraction_input_deleted", {
          method: "POST",
          body: JSON.stringify({
            p_job_id: row.id,
            p_input_path: row.input_path,
          }),
        });
      } catch {
      }
    }
  }
}

async function cleanupJobs(): Promise<void> {
  try {
    await adminJson("/rest/v1/rpc/cleanup_ai_extraction_jobs", {
      method: "POST",
      body: JSON.stringify({p_retention_days: 30}),
    });
  } catch {
  }
}

async function cleanupMetrics(): Promise<void> {
  try {
    await adminJson("/rest/v1/rpc/cleanup_ai_request_metrics", {
      method: "POST",
      body: JSON.stringify({p_retention_days: 30}),
    });
  } catch {
  }
}

async function cleanupSyncMetrics(): Promise<void> {
  try {
    await adminJson("/rest/v1/rpc/cleanup_sync_request_metrics", {
      method: "POST",
      body: JSON.stringify({p_retention_days: 30}),
    });
  } catch {
  }
}

async function cleanupCostUsage(): Promise<void> {
  try {
    await adminJson("/rest/v1/rpc/cleanup_ai_cost_usage", {
      method: "POST",
      body: JSON.stringify({p_retention_days: 400}),
    });
  } catch {
  }
}

async function cleanupClientErrors(): Promise<void> {
  try {
    await adminJson("/rest/v1/rpc/cleanup_client_error_events", {
      method: "POST",
      body: JSON.stringify({p_retention_days: 30}),
    });
  } catch {
  }
}

async function cleanupClientAiEvents(): Promise<void> {
  try {
    await adminJson("/rest/v1/rpc/cleanup_ai_client_events", {
      method: "POST",
      body: JSON.stringify({p_retention_days: 30}),
    });
  } catch {
  }
}

function isExpiredInput(value: unknown): value is ExpiredInput {
  return isObject(value) &&
    typeof value.id === "string" &&
    typeof value.input_path === "string";
}

async function deleteInput(path: string): Promise<boolean> {
  try {
    const response = await adminFetch("/storage/v1/object/ai-inputs/" + storageObjectPath(path), {
      method: "DELETE",
      signal: AbortSignal.timeout(5_000),
    });
    return response.ok || response.status === 404;
  } catch {
    return false;
  }
}

async function adminJson(path: string, init: RequestInit = {}): Promise<unknown> {
  const response = await adminFetch(path, init);
  if (!response.ok) throw new WorkerError("BACKEND_UNAVAILABLE", "Không truy cập được backend.");
  const body = await response.text();
  if (!body) return null;
  try {
    return JSON.parse(body);
  } catch {
    throw new WorkerError("INVALID_BACKEND_RESPONSE", "Backend trả dữ liệu không hợp lệ.");
  }
}

function storageObjectPath(path: string): string {
  return path.split("/").map((segment) => encodeURIComponent(segment)).join("/");
}

async function adminFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const url = Deno.env.get("SUPABASE_URL")?.trim();
  const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")?.trim();
  if (!url || !serviceKey) throw new WorkerError("BACKEND_NOT_CONFIGURED", "Worker chưa được cấu hình.");
  const headers = new Headers(init.headers);
  headers.set("apikey", serviceKey);
  headers.set("Authorization", "Bearer " + serviceKey);
  if (init.body != null) headers.set("Content-Type", "application/json");
  return fetch(url + path, {
    ...init,
    headers,
    signal: init.signal ?? AbortSignal.timeout(5_000),
  });
}

function workerAuthorized(request: Request): boolean {
  const expected = Deno.env.get("AI_WORKER_SECRET")?.trim();
  const actual = request.headers.get("X-Worker-Secret")?.trim();
  return expected != null && expected.length >= 32 && actual === expected;
}

function isSafeInputPath(path: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\/[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\.input$/i.test(path);
}

function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function json(body: JsonObject, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {"Content-Type": "application/json; charset=utf-8"},
  });
}
