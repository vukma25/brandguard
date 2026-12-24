const query = new URLSearchParams(window.location.search);
const scanId = Number(query.get("scan_id"));
const candidateDomain = query.get("domain");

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

function assetUrl(kind, domain) {
  const params = new URLSearchParams({ domain });
  return `/api/scans/${scanId}/assets/${kind}?${params}`;
}

function setImage(image, source) {
  const placeholder = image.nextElementSibling;
  image.hidden = true;
  if (placeholder) placeholder.hidden = false;
  if (!source) return;
  image.onload = () => {
    image.hidden = false;
    if (placeholder) placeholder.hidden = true;
  };
  image.onerror = () => {
    image.hidden = true;
    if (placeholder) placeholder.hidden = false;
  };
  image.src = source;
}

function safeExternalImageUrl(value) {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

function renderImageGallery(images) {
  const gallery = document.querySelector("#image-gallery");
  const validImages = images
    .map(safeExternalImageUrl)
    .filter(Boolean);
  if (!validImages.length) {
    gallery.innerHTML = '<p class="muted">Không có ảnh con được trích xuất.</p>';
    return;
  }
  gallery.innerHTML = validImages.map((url, index) => `
    <a class="extracted-image" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">
      <img src="${escapeHtml(url)}" alt="Ảnh trích xuất ${index + 1}" loading="lazy">
      <span>Ảnh ${index + 1}</span>
    </a>`).join("");
  gallery.querySelectorAll("img").forEach((image) => {
    image.addEventListener("error", () => { image.hidden = true; });
  });
}

function renderCrawlArtifacts(candidate) {
  const artifacts = document.querySelector("#crawl-artifacts");
  const links = document.querySelector("#crawl-artifact-links");
  const items = [
    ["Raw HTML", "html", candidate.crawl?.html_path],
    ["Cleaned HTML", "cleaned-html", candidate.crawl?.cleaned_html_path],
    ["Markdown", "markdown", candidate.crawl?.markdown_path],
  ].filter(([, , path]) => path);
  if (!items.length) return;

  artifacts.hidden = false;
  links.innerHTML = items.map(([label, kind]) => {
    const params = new URLSearchParams({ domain: candidate.domain });
    return `<a class="button secondary" href="/api/scans/${scanId}/assets/${kind}?${params}" download>${label}</a>`;
  }).join("");
}

function setDownloads(domain) {
  for (const format of ["json", "csv", "html"]) {
    document.querySelector(`#download-${format}`).href =
      `/api/scans/${scanId}/downloads/${format}`;
  }
  const narrativeParams = new URLSearchParams({ domain });
  document.querySelector("#download-narrative").href =
    `/api/scans/${scanId}/narrative?${narrativeParams}`;
}

async function showDetails() {
  if (!Number.isSafeInteger(scanId) || scanId < 1 || !candidateDomain) {
    throw new Error("Thiếu scan ID hoặc candidate domain trong URL.");
  }
  const domainParams = new URLSearchParams({ domain: candidateDomain });
  const [domainReport, narrativeResponse] = await Promise.all([
    api(`/api/scans/${scanId}/candidate?${domainParams}`),
    fetch(`/api/scans/${scanId}/narrative?${domainParams}`),
  ]);
  if (!narrativeResponse.ok) {
    throw new Error(`Không tải được báo cáo văn bản (HTTP ${narrativeResponse.status}).`);
  }
  const { candidate, scan } = domainReport;
  const originDomain = scan.brand_domain;

  document.title = `${candidate.domain} · BrandGuard`;
  document.querySelector("#detail-title").textContent = candidate.domain;
  document.querySelector("#detail-subtitle").textContent =
    `${originDomain} · Scan #${scan.id} · ${scan.status}`;
  document.querySelector("#detail-actions").hidden = false;
  const risk = document.querySelector("#detail-risk");
  risk.textContent = `${candidate.risk_level} · ${candidate.risk_score == null ? "—" : Number(candidate.risk_score).toFixed(3)}`;
  risk.className = `status-badge ${["HIGH", "CRITICAL"].includes(candidate.risk_level) ? "failed" : ""}`;
  document.querySelector("#origin-url").textContent =
    originDomain;
  document.querySelector("#candidate-url").textContent =
    candidate.http_url || candidate.crawl?.url || candidate.domain;
  if (candidate.redirected_to_origin) {
    const redirectNote = document.querySelector("#redirect-note");
    redirectNote.textContent =
      `Candidate chuyển hướng về domain gốc: ${candidate.redirect_url}. Điểm similarity được bỏ qua.`;
    redirectNote.hidden = false;
  }

  setImage(
    document.querySelector("#origin-screenshot"),
    assetUrl("screenshot", originDomain),
  );
  setImage(
    document.querySelector("#candidate-screenshot"),
    candidate.redirected_to_origin ? null : assetUrl("screenshot", candidate.domain),
  );
  setImage(document.querySelector("#origin-logo"), assetUrl("logo", originDomain));
  setImage(document.querySelector("#candidate-logo"), assetUrl("logo", candidate.domain));

  if (
    candidate.crawl?.firecrawl_screenshot_path
    || candidate.crawl?.firecrawl_screenshot_url
  ) {
    const panel = document.querySelector("#firecrawl-image-panel");
    panel.hidden = false;
    setImage(
      document.querySelector("#firecrawl-screenshot"),
      assetUrl("firecrawl-screenshot", candidate.domain),
    );
  }
  renderImageGallery(candidate.crawl?.images || []);
  renderCrawlArtifacts(candidate);
  document.querySelector("#narrative-report").textContent =
    await narrativeResponse.text();
  document.querySelector("#full-report-data").textContent =
    JSON.stringify({
      scan: {
        id: scan.id,
        brand_domain: scan.brand_domain,
        status: scan.status,
      },
      candidate,
    }, null, 2);
  document.querySelector("#confirmation-status").textContent =
    candidate.confirmation_label === "malicious"
      ? "Đã xác nhận phishing thủ công."
      : "Chưa có nhãn xác nhận thủ công.";
  const confirmButton = document.querySelector("#confirm-phishing");
  if (candidate.confirmation_label === "malicious") {
    confirmButton.textContent = "Đã xác nhận phishing";
    confirmButton.disabled = true;
  } else {
    confirmButton.addEventListener("click", async () => {
      confirmButton.disabled = true;
      try {
        await api(`/api/scans/${scanId}/confirm-phishing`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ domain: candidate.domain }),
        });
        document.querySelector("#confirmation-status").textContent =
          "Đã lưu nhãn malicious — xác nhận phishing.";
        confirmButton.textContent = "Đã xác nhận phishing";
      } catch (error) {
        document.querySelector("#confirmation-status").textContent = error.message;
        confirmButton.disabled = false;
      }
    });
  }
  setDownloads(candidate.domain);
}

showDetails().catch((error) => {
  document.querySelector("#detail-title").textContent = "Không tải được chi tiết";
  const errorPanel = document.querySelector("#detail-error");
  errorPanel.textContent = error.message;
  errorPanel.hidden = false;
});
