// TV2: đánh giá và so sánh video.

// Đồng bộ phát, dừng, tua và tốc độ giữa hai video (thao tác trên video nào cũng được).
function syncVideos(first, second) {
  for (const [source, target] of [[first, second], [second, first]]) {
    const alignTime = () => {
      if (Math.abs(target.currentTime - source.currentTime) > 0.05) {
        target.currentTime = source.currentTime;
      }
    };
    source.addEventListener("play", () => {
      if (target.paused && !target.ended) target.play().catch(() => {});
    });
    source.addEventListener("pause", () => {
      if (!target.paused) target.pause();
      if (!source.ended) alignTime();
    });
    source.addEventListener("seeking", alignTime);
    source.addEventListener("ratechange", () => {
      if (target.playbackRate !== source.playbackRate) target.playbackRate = source.playbackRate;
    });
  }
  // Chỉnh lại nếu hai video trôi lệch trong lúc phát.
  first.addEventListener("timeupdate", () => {
    if (!first.paused && Math.abs(second.currentTime - first.currentTime) > 0.15) {
      second.currentTime = first.currentTime;
    }
  });
}

export function init(root, app) {
  const find = (selector) => root.querySelector(selector);
  const select = find("#eval-experiment");
  const runButton = find("#eval-run");
  const refreshButton = find("#eval-refresh");
  const status = find("#eval-status");
  const referenceVideo = find("#eval-reference");
  const decodedVideo = find("#eval-decoded");

  // experiment_id -> EncodingResult (vừa mã hóa) hoặc null (cặp có sẵn trong data/).
  const experiments = new Map();
  let busy = false;

  function renderOptions(selected = select.value) {
    select.replaceChildren();
    for (const id of experiments.keys()) {
      select.add(new Option(id, id));
    }
    if (experiments.size === 0) {
      select.add(new Option("Chưa có cặp video nào", ""));
    } else if (experiments.has(selected)) {
      select.value = selected;
    }
    runButton.disabled = busy || experiments.size === 0;
  }

  function clearResult() {
    find("#eval-psnr").textContent = "–";
    find("#eval-ssim").textContent = "–";
    for (const video of [referenceVideo, decodedVideo]) {
      video.removeAttribute("src");
      video.load();
    }
  }

  async function loadPairs() {
    try {
      const pairs = await app.request("/api/evaluate/pairs");
      const existing = new Set(pairs.map((pair) => pair.experiment_id));
      for (const [id, encodingResult] of experiments) {
        if (!encodingResult && !existing.has(id)) experiments.delete(id);
      }
      for (const id of existing) {
        if (!experiments.has(id)) experiments.set(id, null);
      }
      renderOptions();
    } catch (error) {
      app.showError(status, error);
    }
  }

  app.on("encoding:done", (result) => {
    experiments.set(result.experiment_id, result);
    renderOptions(busy ? select.value : result.experiment_id);
  });

  select.addEventListener("change", () => {
    clearResult();
    app.showStatus(status, "");
  });
  refreshButton.addEventListener("click", loadPairs);

  runButton.addEventListener("click", async () => {
    const id = select.value;
    if (!experiments.has(id)) return;
    const encodingResult = experiments.get(id);
    busy = true;
    runButton.disabled = true;
    select.disabled = true;
    clearResult();
    try {
      app.showStatus(status, "Đang giải mã và tính PSNR, SSIM… video dài sẽ mất nhiều phút.");
      const result = encodingResult
        ? await app.postJson("/api/evaluate", encodingResult)
        : await app.postJson("/api/evaluate/pair", { experiment_id: id });
      // Thêm tham số thời gian để trình duyệt không dùng lại preview cũ trong bộ nhớ đệm.
      const version = Date.now();
      referenceVideo.src = `${result.reference_preview_path}?v=${version}`;
      decodedVideo.src = `${result.preview_path}?v=${version}`;
      find("#eval-psnr").textContent = result.psnr_db.toFixed(2);
      find("#eval-ssim").textContent = result.ssim.toFixed(4);
      app.showStatus(status, "Đánh giá xong.");
      app.emit("evaluation:done", result);
    } catch (error) {
      app.showError(status, error);
    } finally {
      busy = false;
      select.disabled = false;
      runButton.disabled = false;
    }
  });

  syncVideos(referenceVideo, decodedVideo);
  loadPairs();
}
