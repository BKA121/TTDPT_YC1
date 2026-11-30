// TV1: nhập video, cấu hình kịch bản và theo dõi trạng thái.

export function init(root, app) {
  const find = (selector) => root.querySelector(selector);
  const dropzone = find("#enc-dropzone");
  const fileInput = find("#enc-file");
  const form = find("#enc-form");
  const runButton = find("#enc-run");
  const status = find("#enc-status");

  let videoId = null;
  const scenarios = [];

  async function upload(file) {
    if (!file) return;
    videoId = null;
    find("#enc-source").textContent = `Đã chọn: ${file.name}`;
    const body = new FormData();
    body.append("file", file);
    try {
      app.showStatus(status, "Đang tải video lên…");
      const info = await app.request("/api/upload", { method: "POST", body });
      videoId = info.video_id;
      // TODO(TV1): hiển thị đầy đủ thông tin nguồn (độ phân giải, fps, thời lượng, dung lượng).
      find("#enc-source").textContent = `${info.filename} (mã video: ${info.video_id})`;
      app.showStatus(status, "Tải video thành công.");
    } catch (error) {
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

  function addScenario(params) {
    const row = find("#enc-scenarios").insertRow();
    const rate = params.rate_control === "qscale"
      ? `qscale=${params.qscale}`
      : `bitrate=${params.bitrate_kbps}k`;
    row.insertCell().textContent = scenarios.length + 1;
    row.insertCell().textContent =
      `GOP=${params.gop_size}, B=${params.b_frames}, mbd=${params.mbd}, ${rate}`;
    const stateCell = row.insertCell();
    stateCell.textContent = "Chờ chạy";
    scenarios.push({ params, stateCell });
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

  runButton.addEventListener("click", async () => {
    if (!videoId) {
      app.showStatus(status, "Hãy tải video lên thành công trước.", "warning");
      return;
    }
    if (scenarios.length === 0) {
      app.showStatus(status, "Hãy thêm ít nhất một kịch bản.", "warning");
      return;
    }
    runButton.disabled = true;
    app.showStatus(status, "Đang mã hóa…");
    let failed = 0;
    for (const scenario of scenarios) {
      scenario.stateCell.textContent = "Đang chạy";
      try {
        const result = await app.postJson("/api/encode", {
          video_id: videoId,
          params: scenario.params,
        });
        scenario.stateCell.textContent = `Xong (CR = ${result.compression_ratio.toFixed(2)})`;
        app.emit("encoding:done", result);
      } catch (error) {
        failed += 1;
        scenario.stateCell.textContent = error.message;
      }
    }
    runButton.disabled = false;
    app.showStatus(
      status,
      failed ? `${failed} kịch bản bị lỗi.` : "Đã chạy xong.",
      failed ? "error" : "info",
    );
  });
}
