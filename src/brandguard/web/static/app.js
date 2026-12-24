const form = document.querySelector("#scan-form");
const scanButton = document.querySelector("#scan-button");
const jobStatus = document.querySelector("#job-status");
const jobStage = document.querySelector("#job-stage");
const jobPhase = document.querySelector("#job-phase");
const jobProgress = document.querySelector("#job-progress");
const jobMessage = document.querySelector("#job-message");
const jobDetails = document.querySelector("#job-details");
const history = document.querySelector("#scan-history");
const reportView = document.querySelector("#report-view");
const emptyResults = document.querySelector("#empty-results");
let selectedScanId = null;
let activeJobId = null;

const stageLabels = {
  queued: "Đang chờ",
  preparing: "Chuẩn bị",
  reference: "Thu thập trang gốc",
  discovery: "Tạo danh sách biến thể",
  network: "Kiểm tra DNS / HTTP",
  crawl: "Thu thập nội dung",
  analysis: "So sánh đặc trưng",
  scoring: "Tính risk score",
  report: "Tạo báo cáo",
  completed: "Hoàn tất",
  failed: "Đã dừng do lỗi",
};
const requestStateLabels = {
  requesting: "đang gửi request",
  completed: "request hoàn tất",
  failed: "request thất bại",
  fallback: "đang chuyển fallback",
  skipped: "đã bỏ qua",
  processing: "đang xử lý cục bộ",
};

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
  return body;
}

function formatDate(value) {
  if (!value) return "—";
  return new Date(value).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
}

function showJob(message, isError = false) {
  jobStatus.hidden = false;
  jobStatus.classList.toggle("failed", isError);
  jobStage.textContent = isError ? "Đã dừng" : "Trạng thái";
  jobPhase.textContent = "";
  jobProgress.hidden = true;
  jobMessage.textContent = message;
  jobDetails.hidden = true;
  jobDetails.textContent = "";
}

function showProgress(progress, isError = false) {
  jobStatus.hidden = false;
  jobStatus.classList.toggle("failed", isError);
  const stage = progress?.stage || "queued";
  const phase = Number(progress?.phase);
  const totalPhases = Number(progress?.total_phases);
  const completed = Number(progress?.completed);
  const total = Number(progress?.total);
  jobStage.textContent = stageLabels[stage] || stage;
  jobPhase.textContent = Number.isFinite(phase) && totalPhases
    ? `Giai đoạn ${phase}/${totalPhases}`
    : "";
  jobProgress.hidden = !totalPhases;
  if (totalPhases) {
    jobProgress.max = totalPhases;
    const fraction = total > 0 ? Math.min(1, completed / total) : 0;
    jobProgress.value = stage === "completed"
      ? totalPhases
      : Math.min(totalPhases, Math.max(0, phase - 1 + fraction));
  }
  jobMessage.textContent = progress?.message || "Đang chờ cập nhật…";
  const details = [];
  if (progress?.candidate) details.push(`Candidate: ${progress.candidate}`);
  if (progress?.provider) details.push(`Nguồn: ${progress.provider}`);
  if (progress?.request_state) {
    details.push(
      requestStateLabels[progress.request_state] || progress.request_state,
    );
  }
  if (Number.isFinite(completed) && Number.isFinite(total) && total > 0) {
    details.push(`Đã xử lý ${completed}/${total}`);
  }
  if (progress?.error) details.push(progress.error);
  jobDetails.textContent = details.join(" · ");
  jobDetails.hidden = details.length === 0;
}

async function loadConfig() {
  const config = await api("/api/config");
  const target = config.crawler_mode === "cloud"
    ? (config.cloud_key_configured ? "Cloud API key đã cấu hình" : "Chưa có Cloud API key")
    : `Self-hosted: ${config.self_hosted_url}`;
  document.querySelector("#crawler-info").textContent = target;
  document.querySelector("#firecrawl-mode").value = config.crawler_mode;
}

async function loadHistory(selectId = selectedScanId) {
  const scans = await api("/api/scans");
  if (!scans.length) {
    history.innerHTML = '<p class="empty">Chưa có lần quét nào.</p>';
    return;
  }
  history.innerHTML = scans.map((scan) => `
    <button class="history-item ${scan.id === selectId ? "selected" : ""}" data-scan-id="${scan.id}" type="button">
      <div class="history-domain">${escapeHtml(scan.domain)}</div>
      <div class="history-meta"><span>#${scan.id} · ${escapeHtml(scan.status)}</span><span>${escapeHtml(formatDate(scan.created_at))}</span></div>
    </button>
  `).join("");
  history.querySelectorAll("[data-scan-id]").forEach((button) => {
    button.addEventListener("click", () => loadReport(Number(button.dataset.scanId)));
  });
  if (!selectId && scans.length) await loadReport(scans[0].id);
}

function score(value) {
  return value == null ? "—" : Number(value).toFixed(3);
}

function levelClass(level) {
  return String(level || "unknown").toLowerCase();
}

async function loadReport(scanId) {
  try {
    const report = await api(`/api/scans/${scanId}`);
    selectedScanId = scanId;
    emptyResults.hidden = true;
    reportView.hidden = false;
    document.querySelector("#report-title").textContent = `${report.scan.brand_domain} · #${report.scan.id}`;
    const status = document.querySelector("#report-status");
    status.textContent = report.scan.status;
    status.className = `status-badge ${report.scan.status === "failed" ? "failed" : ""}`;
    for (const format of ["json", "csv", "html"]) {
      document.querySelector(`#download-${format}`).href =
        `/api/scans/${report.scan.id}/downloads/${format}`;
    }
    const summary = report.summary;
    document.querySelector("#summary-cards").innerHTML = [
      ["Candidates", summary.candidate_count],
      ["Crawled", summary.crawled_count],
      ["High risk", summary.risk_levels.HIGH + summary.risk_levels.CRITICAL],
      ["Medium", summary.risk_levels.MEDIUM],
      ["Unknown", summary.risk_levels.UNKNOWN],
    ].map(([label, value]) => `<div class="summary-card"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`).join("");
    document.querySelector("#candidate-rows").innerHTML = report.candidates.length
      ? report.candidates.map((candidate) => `
        <tr>
          <td>${escapeHtml(candidate.domain)}</td>
          <td><span class="risk ${levelClass(candidate.risk_level)}">${escapeHtml(candidate.risk_level)}</span></td>
          <td>${score(candidate.risk_score)}</td>
          <td>${score(candidate.feature_coverage)}</td>
          <td>${escapeHtml(candidate.dns_status)} / ${escapeHtml(candidate.http_status)}</td>
          <td>${escapeHtml(candidate.crawl.status)}</td>
          <td><a class="evidence-toggle" href="/details?scan_id=${report.scan.id}&amp;domain=${encodeURIComponent(candidate.domain)}">Chi tiết đầy đủ</a></td>
        </tr>`).join("")
      : '<tr><td colspan="7" class="empty">Không có candidate trong lần quét này.</td></tr>';
    const errors = report.errors || [];
    document.querySelector("#report-errors").innerHTML = errors.length
      ? `<ul class="error-list">${errors.map((item) => `<li>${escapeHtml(item.domain)}: ${escapeHtml(item.network_error || item.crawl_error)}</li>`).join("")}</ul>`
      : "";
    await loadHistory(scanId);
  } catch (error) {
    showJob(error.message, true);
  }
}

async function monitorJob(jobId) {
  activeJobId = jobId;
  scanButton.disabled = true;
  while (activeJobId === jobId) {
    const job = await api(`/api/jobs/${jobId}`);
    showProgress(job.progress, job.status === "failed");
    if (job.status !== "running") {
      activeJobId = null;
      scanButton.disabled = false;
      if (job.status === "completed") {
        jobStage.textContent = "Hoàn tất";
        jobProgress.value = jobProgress.max;
        jobMessage.textContent = `Quét hoàn tất cho ${job.domain}. Đang tải kết quả…`;
        await loadHistory(null);
      } else {
        jobStage.textContent = "Đã dừng";
        jobMessage.textContent = `Quét thất bại (exit ${job.return_code ?? "n/a"}).`;
        jobDetails.textContent = job.progress?.message
          || job.error
          || job.output
          || "Xem log server để biết thêm.";
        jobDetails.hidden = false;
        await loadHistory(null);
      }
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (activeJobId) return;
  const payload = {
    domain: document.querySelector("#domain").value,
    max_candidates: Number(document.querySelector("#max-candidates").value),
    firecrawl_mode: document.querySelector("#firecrawl-mode").value,
    refresh: document.querySelector("#refresh").checked,
  };
  scanButton.disabled = true;
  showJob("Đang khởi tạo scan…");
  try {
    const job = await api("/api/scans", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    await monitorJob(job.id);
  } catch (error) {
    activeJobId = null;
    scanButton.disabled = false;
    showJob(error.message, true);
  }
});

document.querySelector("#refresh-history").addEventListener("click", () => loadHistory());
Promise.all([loadConfig(), loadHistory()])
  .then(() => { document.querySelector("#connection-status").textContent = "Local API connected"; })
  .catch((error) => {
    document.querySelector("#connection-status").textContent = "API unavailable";
    showJob(error.message, true);
  });
