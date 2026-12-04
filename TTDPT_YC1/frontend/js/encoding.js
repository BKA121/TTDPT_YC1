// TV1: nhập video, cấu hình kịch bản và theo dõi trạng thái.

const PRESET_SCENARIOS = [
  { gop_size: 12, b_frames: 2, mbd: 0, rate_control: "qscale", qscale: 2, bitrate_kbps: null },
  { gop_size: 12, b_frames: 2, mbd: 0, rate_control: "qscale", qscale: 8, bitrate_kbps: null },
  { gop_size: 12, b_frames: 2, mbd: 0, rate_control: "qscale", qscale: 20, bitrate_kbps: null },
  { gop_size: 1, b_frames: 0, mbd: 0, rate_control: "qscale", qscale: 8, bitrate_kbps: null },
  { gop_size: 12, b_frames: 2, mbd: 2, rate_control: "qscale", qscale: 8, bitrate_kbps: null },
  { gop_size: 12, b_frames: 2, mbd: 1, rate_control: "bitrate", qscale: null, bitrate_kbps: 500 },
  { gop_size: 12, b_frames: 2, mbd: 1, rate_control: "bitrate", qscale: null, bitrate_kbps: 1500 },
];

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const idx = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  const val = bytes / 1024 ** idx;
  return `${val.toFixed(idx === 0 ? 0 : 2)} ${units[idx]}`;
}

export function init(root, app) {
  const find = (selector) => root.querySelector(selector);
  const dropzone = find("#enc-dropzone");
  const fileInput = find("#enc-file");
  const sourceBox = find("#enc-source");
  const form = find("#enc-form");
  const runButton = find("#enc-run");
  const runAllButton = find("#enc-run-all");
  const presetsButton = find("#enc-load-presets");
  const clearButton = find("#enc-clear");
  const tbody = find("#enc-scenarios");
  const status = find("#enc-status");

  let videoId = null;
  const scenarios = [];

  function renderSourceInfo(info) {
    sourceBox.classList.remove("muted");
    const res = info.width && info.height ? `${info.width}×${info.height}` : "N/A";
    const fps = info.fps ? `${info.fps} fps` : "N/A";
    const dur = info.duration_sec ? `${info.duration_sec.toFixed(2)}s` : "N/A";
    const size = formatBytes(info.size_bytes);
    sourceBox.innerHTML =
      `<strong>${info.filename}</strong> (ID: <code>${info.video_id}</code>) — ` +
      `Độ phân giải: <strong>${res}</strong> | FPS: <strong>${fps}</strong> | ` +
      `Thời lượng: <strong>${dur}</strong> | Dung lượng nguồn: <strong>${size}</strong>`;
  }

  async function upload(file) {
    if (!file) return;
    videoId = null;
    sourceBox.classList.add("muted");
    sourceBox.textContent = `Đang tải lên: ${file.name}…`;
    const body = new FormData();
    body.append("file", file);
    try {
      app.showStatus(status, "Đang tải video lên…");
      const info = await app.request("/api/upload", { method: "POST", body });
      videoId = info.video_id;
      renderSourceInfo(info);
      app.showStatus(status, "Tải video thành công.");
      app.emit("video:uploaded", info);
    } catch (error) {
      sourceBox.textContent = "Tải video thất bại.";
      app.showError(status, error);
    }
  }

  function readConfig() {
    const data = new FormData(form);
    const rateControl = data.get("rate_control");
    return {
      gop_size: Number(data.get("gop_size")),
      b_frames: Number(data.get("b_frames")),
      mbd: Number(data.get("mbd")),
      rate_control: rateControl,
      qscale: rateControl === "qscale" ? Number(data.get("qscale")) : null,
      bitrate_kbps: rateControl === "bitrate" ? Number(data.get("bitrate_kbps")) : null,
    };
  }

  function reindexRows() {
    scenarios.forEach((item, index) => {
      item.indexCell.textContent = index + 1;
    });
  }

  function addScenario(params) {
    const row = tbody.insertRow();
    const rate =
      params.rate_control === "qscale"
        ? `qscale=${params.qscale}`
        : `bitrate=${params.bitrate_kbps} kbit/s`;

    const indexCell = row.insertCell();
    indexCell.textContent = scenarios.length + 1;

    row.insertCell().textContent = `GOP=${params.gop_size}, B=${params.b_frames}, mbd=${params.mbd}, ${rate}`;
    const sizeCell = row.insertCell();
    sizeCell.textContent = "—";
    const crCell = row.insertCell();
    crCell.textContent = "—";
    const timeCell = row.insertCell();
    timeCell.textContent = "—";
    const stateCell = row.insertCell();
    stateCell.textContent = "Chờ chạy";

    const actionCell = row.insertCell();
    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn-remove";
    delBtn.textContent = "×";
    delBtn.title = "Xóa kịch bản";
    actionCell.appendChild(delBtn);

    const entry = { params, indexCell, sizeCell, crCell, timeCell, stateCell, row };
    delBtn.addEventListener("click", () => {
      const idx = scenarios.indexOf(entry);
      if (idx !== -1) {
        scenarios.splice(idx, 1);
        row.remove();
        reindexRows();
      }
    });

    scenarios.push(entry);
  }

  function applyResultToRow(scenario, encResult) {
    scenario.sizeCell.textContent = `${formatBytes(encResult.raw_size_bytes)} → ${formatBytes(encResult.encoded_size_bytes)}`;
    scenario.crCell.textContent = `${encResult.compression_ratio.toFixed(2)}x`;
    scenario.timeCell.textContent = `${encResult.encode_time_sec.toFixed(3)}s`;
    scenario.stateCell.textContent = "Hoàn tất";
  }

  function setBusy(busy) {
    runButton.disabled = busy;
    runAllButton.disabled = busy;
    presetsButton.disabled = busy;
    clearButton.disabled = busy;
  }

  fileInput.addEventListener("change", () => upload(fileInput.files[0]));
  dropzone.addEventListener("dragover", (event) => {
    event.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    dropzone.classList.remove("dragover");
    upload(event.dataTransfer.files[0]);
  });

  form.elements.rate_control.addEventListener("change", (event) => {
    const useQscale = event.target.value === "qscale";
    form.elements.qscale.disabled = !useQscale;
    form.elements.bitrate_kbps.disabled = useQscale;
  });

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    addScenario(readConfig());
  });

  presetsButton.addEventListener("click", () => {
    PRESET_SCENARIOS.forEach((cfg) => addScenario({ ...cfg }));
    app.showStatus(status, `Đã nạp ${PRESET_SCENARIOS.length} kịch bản khảo sát mẫu.`);
  });

  clearButton.addEventListener("click", () => {
    scenarios.length = 0;
    tbody.innerHTML = "";
    app.showStatus(status, "Đã xóa danh sách kịch bản.");
  });

  runButton.addEventListener("click", async () => {
    if (!videoId) {
      app.showStatus(status, "Hãy tải video lên thành công trước.", "warning");
      return;
    }
    if (scenarios.length === 0) {
      addScenario(readConfig());
    }

    setBusy(true);
    app.showStatus(status, `Đang mã hóa ${scenarios.length} kịch bản…`);
    let failed = 0;

    for (const scenario of scenarios) {
      scenario.stateCell.textContent = "Đang chạy…";
      try {
        const result = await app.postJson("/api/encode", {
          video_id: videoId,
          params: scenario.params,
        });
        applyResultToRow(scenario, result);
        app.emit("encoding:done", result);
      } catch (error) {
        failed += 1;
        scenario.stateCell.textContent = error.message;
      }
    }

    setBusy(false);
    app.showStatus(
      status,
      failed ? `${failed}/${scenarios.length} kịch bản bị lỗi.` : "Đã mã hóa xong toàn bộ kịch bản.",
      failed ? "error" : "info",
    );
  });

  runAllButton.addEventListener("click", async () => {
    if (!videoId) {
      app.showStatus(status, "Hãy tải video lên thành công trước.", "warning");
      return;
    }
    if (scenarios.length === 0) {
      addScenario(readConfig());
    }

    setBusy(true);
    scenarios.forEach((s) => {
      s.stateCell.textContent = "Đang chạy M1→M3…";
    });
    app.showStatus(status, "Đang chạy quy trình đầy đủ M1 → M2 → M3…");

    try {
      const results = await app.postJson("/api/experiments/run", {
        video_id: videoId,
        scenarios: scenarios.map((s) => s.params),
      });
      results.forEach((exp, idx) => {
        if (scenarios[idx]) {
          applyResultToRow(scenarios[idx], exp.encoding);
          app.emit("encoding:done", exp.encoding);
        }
      });
      app.emit("experiments:done", results);
      app.showStatus(status, `Hoàn tất ${results.length} thực nghiệm (M1 → M3).`);
    } catch (error) {
      scenarios.forEach((s) => {
        s.stateCell.textContent = "Dừng";
      });
      app.showError(status, error);
    } finally {
      setBusy(false);
    }
  });
}