// TV3: bảng số liệu, bộ lọc, biểu đồ, nhập kết quả và xuất CSV.
// Biểu đồ vẽ bằng SVG thuần để chạy offline, không cần thư viện ngoài.

const SVG_NS = "http://www.w3.org/2000/svg";
const W = 460, H = 280, PAD = { left: 56, right: 16, top: 12, bottom: 40 };

const controlValue = (item) => {
  const params = item.encoding.params;
  return params.rate_control === "qscale" ? params.qscale : params.bitrate_kbps;
};

const X_AXES = {
  control: { label: (group) => (group?.rate_control === "bitrate" ? "Bitrate mục tiêu (kbit/s)" : "Qscale"), value: controlValue },
  gop_size: { label: () => "GOP", value: (item) => item.encoding.params.gop_size },
  b_frames: { label: () => "Số B-frame", value: (item) => item.encoding.params.b_frames },
  mbd: { label: () => "MB decision", value: (item) => item.encoding.params.mbd },
};

const CHARTS = [
  { title: "Tham số – PSNR", y: (i) => i.evaluation.psnr_db, yLabel: "PSNR (dB)", digits: 2 },
  { title: "Tham số – SSIM", y: (i) => i.evaluation.ssim, yLabel: "SSIM", digits: 4 },
  { title: "Tham số – Tỷ số nén", y: (i) => i.encoding.compression_ratio, yLabel: "Tỷ số nén", digits: 2 },
  {
    title: "Đường cong Rate-Distortion",
    x: { label: () => "Bitrate thực (kbit/s)", value: (i) => i.actual_bitrate_kbps },
    y: (i) => i.evaluation.psnr_db,
    yLabel: "PSNR (dB)",
    digits: 2,
  },
];

function el(name, attrs = {}, text) {
  const node = document.createElementNS(SVG_NS, name);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function niceRange(values) {
  let min = Math.min(...values), max = Math.max(...values);
  if (min === max) { min -= 1; max += 1; }
  const pad = (max - min) * 0.08;
  return [min - pad, max + pad];
}

const formatTick = (value) => (Math.abs(value) >= 100 ? value.toFixed(0) : +value.toFixed(2));

function drawChart(points, { xLabel, yLabel, digits }, balancedId) {
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${yLabel} theo ${xLabel}` });
  const [x0, x1] = niceRange(points.map((p) => p.x));
  const [y0, y1] = niceRange(points.map((p) => p.y));
  const sx = (x) => PAD.left + ((x - x0) / (x1 - x0)) * (W - PAD.left - PAD.right);
  const sy = (y) => H - PAD.bottom - ((y - y0) / (y1 - y0)) * (H - PAD.top - PAD.bottom);

  for (let i = 0; i <= 4; i++) {
    const yv = y0 + ((y1 - y0) * i) / 4, xv = x0 + ((x1 - x0) * i) / 4;
    svg.append(
      el("line", { class: "grid", x1: PAD.left, x2: W - PAD.right, y1: sy(yv), y2: sy(yv) }),
      el("text", { class: "tick", x: PAD.left - 6, y: sy(yv) + 4, "text-anchor": "end" }, formatTick(yv)),
      el("text", { class: "tick", x: sx(xv), y: H - PAD.bottom + 16, "text-anchor": "middle" }, formatTick(xv)),
    );
  }
  svg.append(
    el("line", { class: "axis", x1: PAD.left, x2: W - PAD.right, y1: H - PAD.bottom, y2: H - PAD.bottom }),
    el("line", { class: "axis", x1: PAD.left, x2: PAD.left, y1: PAD.top, y2: H - PAD.bottom }),
    el("text", { class: "tick", x: (PAD.left + W - PAD.right) / 2, y: H - 6, "text-anchor": "middle" }, xLabel),
    el("text", { class: "tick", x: 12, y: H / 2, "text-anchor": "middle", transform: `rotate(-90 12 ${H / 2})` }, yLabel),
  );

  const sorted = [...points].sort((a, b) => a.x - b.x);
  svg.append(el("polyline", { class: "line", points: sorted.map((p) => `${sx(p.x)},${sy(p.y)}`).join(" ") }));
  for (const p of sorted) {
    const dot = el("circle", { class: p.id === balancedId ? "dot balanced" : "dot", cx: sx(p.x), cy: sy(p.y), r: 5 });
    dot.append(el("title", {}, `${p.id}\n${xLabel}: ${formatTick(p.x)}\n${yLabel}: ${p.y.toFixed(digits)}`));
    svg.append(dot);
  }
  return svg;
}

export function init(root, app) {
  const find = (selector) => root.querySelector(selector);
  const filter = find("#ana-filter");
  const rows = find("#ana-rows");
  const status = find("#ana-status");
  const groupSelect = find("#ana-group");
  const xAxisSelect = find("#ana-xaxis");
  const balancedNote = find("#ana-balanced");
  const charts = find("#ana-charts");
  let groups = [];

  function renderTable() {
    rows.replaceChildren();
    for (const group of groups) {
      const balancedId = group.balanced?.experiment_id;
      for (const item of group.experiments) {
        const params = item.encoding.params;
        const row = rows.insertRow();
        if (item.experiment_id === balancedId) row.className = "balanced";
        [
          item.experiment_id,
          item.encoding.video_id,
          params.rate_control,
          params.gop_size,
          params.b_frames,
          params.mbd,
          params.rate_control === "qscale" ? `q=${params.qscale}` : `${params.bitrate_kbps} kbit/s`,
          item.encoding.compression_ratio.toFixed(2),
          item.saving_percent.toFixed(2),
          item.actual_bitrate_kbps.toFixed(1),
          item.evaluation.psnr_db.toFixed(2),
          item.evaluation.ssim.toFixed(4),
        ].forEach((value) => { row.insertCell().textContent = value; });
      }
    }
  }

  function renderCharts() {
    charts.replaceChildren();
    const group = groups[Number(groupSelect.value)];
    if (!group) {
      balancedNote.textContent = "";
      const empty = document.createElement("div");
      empty.className = "chart-empty";
      empty.textContent = "Chưa có dữ liệu để vẽ biểu đồ.";
      charts.append(empty);
      return;
    }
    const balanced = group.balanced;
    balancedNote.textContent = balanced
      ? `Cấu hình cân bằng (PSNR ≥ 30 dB, tỷ số nén cao nhất): ${balanced.experiment_id} – ` +
        `tỷ số nén ${balanced.encoding.compression_ratio.toFixed(2)}, PSNR ${balanced.evaluation.psnr_db.toFixed(2)} dB, ` +
        `SSIM ${balanced.evaluation.ssim.toFixed(4)}.`
      : "Không có cấu hình nào đạt PSNR ≥ 30 dB trong nhóm này.";

    const xAxis = X_AXES[xAxisSelect.value];
    for (const chart of CHARTS) {
      const xDef = chart.x ?? xAxis;
      const points = group.experiments.map((item) => ({
        id: item.experiment_id, x: xDef.value(item), y: chart.y(item),
      }));
      const card = document.createElement("div");
      card.className = "chart-card";
      const title = document.createElement("h4");
      title.textContent = chart.title;
      card.append(title, drawChart(points, { xLabel: xDef.label(group), yLabel: chart.yLabel, digits: chart.digits }, balanced?.experiment_id));
      charts.append(card);
    }
  }

  function render() {
    renderTable();
    const previous = groupSelect.value;
    groupSelect.replaceChildren(
      ...groups.map((group, index) => new Option(
        `${group.video_id} – ${group.rate_control} (${group.experiments.length})`, index)),
    );
    if (previous && Number(previous) < groups.length) groupSelect.value = previous;
    renderCharts();
  }

  async function loadExperiments() {
    const query = new URLSearchParams(
      [...new FormData(filter)].filter(([, value]) => value !== ""),
    );
    try {
      app.showStatus(status, "Đang tải dữ liệu…");
      groups = await app.request(`/api/experiments/analysis?${query}`);
      render();
      const total = groups.reduce((sum, group) => sum + group.experiments.length, 0);
      app.showStatus(status, `${total} thực nghiệm, ${groups.length} nhóm so sánh.`);
    } catch (error) {
      app.showError(status, error);
    }
  }

  filter.addEventListener("submit", (event) => {
    event.preventDefault();
    loadExperiments();
  });
  // Đổi "Chế độ" thì tải lại ngay, không cần bấm "Tải dữ liệu".
  filter.querySelector("select").addEventListener("change", loadExperiments);
  groupSelect.addEventListener("change", renderCharts);
  xAxisSelect.addEventListener("change", renderCharts);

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

  // Làm mới khi người dùng chạy thêm thực nghiệm ở phần khác.
  app.on("experiments:done", loadExperiments);
  loadExperiments();
}
