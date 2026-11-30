// TV3: bảng số liệu, bộ lọc, biểu đồ, nhập kết quả và xuất CSV.

export function init(root, app) {
  const find = (selector) => root.querySelector(selector);
  const filter = find("#ana-filter");
  const rows = find("#ana-rows");
  const status = find("#ana-status");

  function render(experiments) {
    rows.replaceChildren();
    for (const item of experiments) {
      const row = rows.insertRow();
      [
        item.experiment_id,
        item.encoding.video_id,
        item.encoding.params.rate_control,
        item.encoding.compression_ratio.toFixed(2),
        item.saving_percent.toFixed(2),
        item.actual_bitrate_kbps.toFixed(1),
        item.evaluation.psnr_db.toFixed(2),
        item.evaluation.ssim.toFixed(4),
      ].forEach((value) => { row.insertCell().textContent = value; });
    }
    // TODO(TV3): vẽ biểu đồ vào #ana-chart (Chart.js hoặc Plotly).
  }

  async function loadExperiments() {
    const query = new URLSearchParams(
      [...new FormData(filter)].filter(([, value]) => value !== ""),
    );
    try {
      app.showStatus(status, "Đang tải dữ liệu…");
      const experiments = await app.request(`/api/experiments?${query}`);
      render(experiments);
      app.showStatus(status, `${experiments.length} thực nghiệm.`);
    } catch (error) {
      app.showError(status, error);
    }
  }

  filter.addEventListener("submit", (event) => {
    event.preventDefault();
    loadExperiments();
  });

  find("#ana-export").addEventListener("click", async () => {
    try {
      await app.download("/api/export-csv", "final_report.csv");
      app.showStatus(status, "Đã xuất CSV.");
    } catch (error) {
      app.showError(status, error);
    }
  });

  find("#ana-import").addEventListener("click", async () => {
    let payload;
    try {
      payload = JSON.parse(find("#ana-import-text").value);
    } catch {
      app.showStatus(status, "Nội dung nhập không phải JSON hợp lệ.", "error");
      return;
    }
    try {
      await app.postJson("/api/experiments/import", payload);
      await loadExperiments();
    } catch (error) {
      app.showError(status, error);
    }
  });
}
